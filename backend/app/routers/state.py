from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from ..file_guard import ForbiddenPathError
from ..patch_processor import (
    extract_fallback_ui_block,
    split_narrative_segments,
    strip_inline_status_and_extract,
)
from ..runtime import runtime
from ..schemas import ReloadArchiveRequest, ServiceStatus

router = APIRouter(prefix="/api", tags=["state"])


@router.get("/state")
async def get_state():
    runtime.ensure_current()
    exists = runtime.archive_exists()
    s = runtime.config.settings

    is_local_llm = any(
        h in (s.llm.base_url or "")
        for h in ("127.0.0.1", "localhost", "192.168.", "10.", "172.")
    )
    llm_ready = bool(s.llm.base_url and s.llm.model and (s.llm.api_key or is_local_llm))
    llm_status = ServiceStatus(
        name="llm",
        status="online" if llm_ready else "offline",
        message=s.llm.model if llm_ready else "未配置服务地址或 API Key",
    )
    media_status, tts_status = await asyncio.gather(
        runtime.get_media_provider().health_check(),
        runtime.get_tts_provider().health_check(),
    )

    if not exists:
        return {
            "archive_exists": False,
            "archive_root": s.archive_root,
            "active": None,
            "save": None,
            "quests": [],
            "inventory": [],
            "portraits": {},
            "wardrobe": {"wardrobe_markdown": "", "menu_markdown": "", "options": []},
            "volumes": [],
            "handoff_summary": None,
            "tail_messages": [],
            "messages": [],
            "branches": [],
            "slots": [],
            "conflicts": [],
            "token_estimate": {"total_estimated_tokens": 0, "stable_prefix_tokens": 0, "dynamic_tail_tokens": 0},
            "services": {
                "llm": llm_status.model_dump(),
                "media": media_status.model_dump(),
                "tts": tts_status.model_dump(),
            },
            "episode_settings": s.episode.model_dump(),
            "debug_mode": bool(s.debug_mode),
            "show_clear_history": bool(s.show_clear_history),
        }

    active = runtime.slots.get_active()
    conflicts = (
        runtime.guard.check_external_conflicts(active.archive_hashes)
        if s.detect_external_changes
        else []
    )

    save_data = runtime.parser.parse_save_file()
    # Never send huge raw secret or anything sensitive; save_data only reads 跑团存档.md
    quests = runtime.parser.parse_quests()
    inventory = runtime.slots.get_inventory(active.branch_id)
    portraits = runtime.parser.parse_portraits()
    wardrobe = runtime.parser.parse_wardrobe()
    volumes = runtime.slots.get_volumes(active.branch_id)
    ep_summary, tail_msgs = runtime.slots.get_handoff(active.branch_id)
    messages = runtime.slots.read_session_messages(active.branch_id, active.session_id)
    for m in messages:
        if m.role == "assistant" and m.content:
            if not m.ui_block:
                m.ui_block = extract_fallback_ui_block(m.content)
            has_acts = bool(m.ui_block and (m.ui_block.get("actions") or m.ui_block.get("choice_groups")))
            cleaned, inline_pc, inline_loc = strip_inline_status_and_extract(
                m.content, has_ui_actions=has_acts
            )
            if cleaned and cleaned != m.content:
                m.content = cleaned
                m.segments = split_narrative_segments(cleaned)
            elif m.segments and any(s.speaker == "角色" for s in m.segments):
                m.segments = split_narrative_segments(m.content)
            # Backfill LeftPanel display if save_data still lacks attributes from earlier turns
            if inline_pc:
                pc_obj = save_data.setdefault("pc", {"name": "主角", "attributes": {}, "status": []})
                if "姓名" in inline_pc and pc_obj.get("name") in ("主角", "未命名", ""):
                    pc_obj["name"] = inline_pc["姓名"]
                for k, v in inline_pc.items():
                    if k != "姓名":
                        pc_obj["attributes"].setdefault(k, v)
            if inline_loc and save_data.get("location") in ("", "未加载存档", "待开局选定", "未知地点"):
                save_data["location"] = inline_loc
            if m.ui_block and not save_data.get("present_characters"):
                for st in m.ui_block.get("stats") or []:
                    if isinstance(st, dict) and st.get("label") in ("同行", "在场", "同行人物"):
                        cname = str(st.get("value") or "").split("（")[0].split("(")[0].strip()
                        if cname and cname not in ("无", "暂无") and cname not in save_data["present_characters"]:
                            save_data["present_characters"].append(cname)
    branches = runtime.slots.list_branches()
    slots = runtime.slots.list_slots(active.branch_id)

    _, token_est = runtime.context.build_messages(
        slice_blocks=[],
        volumes=volumes,
        handoff_summary=ep_summary,
        tail_messages=tail_msgs,
        episode_messages=messages,
        inventory=inventory,
        user_content="",
    )

    return {
        "archive_exists": True,
        "archive_root": s.archive_root,
        "active": active.model_dump(),
        "save": save_data,
        "quests": quests,
        "inventory": [i.model_dump() for i in inventory],
        "portraits": portraits,
        "wardrobe": wardrobe,
        "volumes": [v.model_dump() for v in volumes],
        "handoff_summary": ep_summary.model_dump() if ep_summary else None,
        "tail_messages": [m.model_dump() for m in tail_msgs],
        "messages": [m.model_dump() for m in messages],
        "branches": [b.model_dump() for b in branches],
        "slots": [sl.model_dump() for sl in slots],
        "conflicts": conflicts,
        "token_estimate": token_est,
        "services": {
            "llm": llm_status.model_dump(),
            "media": media_status.model_dump(),
            "tts": tts_status.model_dump(),
        },
        "episode_settings": s.episode.model_dump(),
        "debug_mode": bool(s.debug_mode),
        "show_clear_history": bool(s.show_clear_history),
    }


@router.post("/archive/reload")
async def reload_archive(req: ReloadArchiveRequest):
    runtime.ensure_current()
    if not runtime.archive_exists():
        raise HTTPException(status_code=400, detail="档案根目录不存在")
    active = runtime.slots.get_active()
    if req.strategy == "reload":
        active.archive_hashes = runtime.guard.snapshot_archive_hashes()
        parsed = runtime.parser.parse_save_file()
        if parsed.get("turn", 0) > 0:
            active.total_turn = parsed["turn"]
        runtime.slots.save_active(active)
        runtime.slicer.parse_index()
        return {"ok": True, "strategy": "reload", "active": active.model_dump()}

    # strategy == 'overwrite': re-snapshot hashes after keeping current WebUI state
    active.archive_hashes = runtime.guard.snapshot_archive_hashes()
    runtime.slots.save_active(active)
    return {"ok": True, "strategy": "overwrite", "active": active.model_dump()}


@router.get("/commands/{cmd}")
async def run_local_command(cmd: str, target: str = Query(default="")):
    """0-Token local command direct output (Section 5.4)."""
    runtime.ensure_current()
    if not runtime.archive_exists():
        raise HTTPException(status_code=400, detail="档案根目录不存在")

    save_data = runtime.parser.parse_save_file()
    cmd_clean = cmd.strip()

    if cmd_clean in ("面板", "panel"):
        pc = save_data.get("pc", {})
        attrs = "\n".join(f"- **{k}**：{v}" for k, v in pc.get("attributes", {}).items())
        status = "、".join(pc.get("status", [])) or "正常"
        md = f"### 主角面板 · {pc.get('name', '主角')}\n- **当前位置**：{save_data.get('location')}\n- **当前状态**：{status}\n{attrs}"
        return {"command": "面板", "token_cost": 0, "markdown": md}

    if cmd_clean in ("局势", "situation"):
        quests = runtime.parser.parse_quests()
        q_lines = "\n".join(f"- **{q['name']}**（{q['status']}）：{q['note']}" for q in quests if "完成" not in q["status"])
        md = (
            f"### 当前局势\n"
            f"- **回合**：T{save_data.get('turn', 0)} · **时间**：{save_data.get('time_label', '')} · **地点**：{save_data.get('location', '')}\n"
            f"- **在场人物**：{'、'.join(save_data.get('present_characters', [])) or '无'}\n\n"
            f"{save_data.get('situation', '')}\n\n"
            f"#### 进行中支线\n{q_lines or '- 暂无'}"
        )
        return {"command": "局势", "token_cost": 0, "markdown": md}

    if cmd_clean in ("情缘", "relationships"):
        rels = save_data.get("relationships", [])
        if rels:
            lines = ["| " + " | ".join(rels[0].keys()) + " |", "| " + " | ".join("---" for _ in rels[0]) + " |"]
            for r in rels:
                lines.append("| " + " | ".join(r.values()) + " |")
            md = "### 情缘与关系\n" + "\n".join(lines)
        else:
            md = "### 情缘与关系\n当前存档中未检测到独立情缘条目。"
        return {"command": "情缘", "token_cost": 0, "markdown": md}

    if cmd_clean in ("查看", "inspect"):
        if not target.strip():
            chars = save_data.get("present_characters", [])
            md = "### 可查看角色\n" + ("、".join(chars) if chars else "当前无在场角色，请指定角色名。")
        else:
            md = runtime.slicer.lookup_character_profile(target.strip())
        return {"command": f"查看 {target}".strip(), "token_cost": 0, "markdown": md}

    if cmd_clean in ("尺度", "scale"):
        scale = save_data.get("scale_info") or "当前存档未单独记录尺度条款，默认遵循 `_跑团规则.md` 与 `04_尺度与情缘档.txt`。"
        return {"command": "尺度", "token_cost": 0, "markdown": f"### 尺度与边界\n{scale}"}

    if cmd_clean in ("查衣柜", "wardrobe"):
        w = runtime.parser.parse_wardrobe()
        md = w.get("wardrobe_markdown") or w.get("menu_markdown") or "未找到 `影像/衣装卡/_衣柜.md`。"
        return {"command": "查衣柜", "token_cost": 0, "markdown": md}

    if cmd_clean in ("帮助", "help"):
        card = runtime.parser.parse_command_card()
        if not card:
            card = (
                "### 快捷指令说明\n"
                "- **0 Token 直出**：`面板`、`局势`、`情缘`、`查看 {角色}`、`尺度`、`查衣柜`、`帮助`\n"
                "- **存档管理**：`存档`、`读档`（支持分叉新分支与自动备份）\n"
                "- **剧情交互**：`换衣`、`出图`、`出片` 及任意自然语言行动\n"
                "- **快捷键**：`Ctrl+Enter` 发送，`Ctrl+S` 快速手动存档"
            )
        return {"command": "帮助", "token_cost": 0, "markdown": card}

    raise HTTPException(status_code=404, detail=f"未知的本地直出指令: {cmd_clean}")


@router.get("/search")
async def search_history(q: str = Query(default=""), branch_id: str | None = Query(default=None)):
    runtime.ensure_current()
    if not runtime.archive_exists():
        return {"hits": []}
    active = runtime.slots.get_active()
    bid = branch_id or active.branch_id
    hits = runtime.search.search_sessions(bid, q)
    return {"branch_id": bid, "query": q, "hits": hits}


@router.get("/assets/file")
async def proxy_media_asset(ref: str = Query(..., min_length=1)):
    """Read-only controlled static media proxy (only 影像/角色图 and 影像/剧情图)."""
    runtime.ensure_current()
    try:
        path = runtime.guard.resolve_media_asset(ref)
    except ForbiddenPathError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path)
