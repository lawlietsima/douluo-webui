from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..file_guard import secret_log_filter
from ..patch_processor import (
    DIALOGUE_START,
    StreamPatchInterceptor,
    apply_inventory_patch,
    extract_fallback_ui_block,
    extract_leading_scene_header,
    parse_state_patch,
    parse_ui_block,
    render_segments_as_text,
    split_narrative_segments,
    strip_inline_status_and_extract,
)
from ..runtime import runtime
from ..schemas import (
    ChatMessage,
    ChatStreamRequest,
    EditMessageRequest,
    MediaRequest,
    TokenUsage,
)

router = APIRouter(prefix="/api", tags=["chat"])


def _sse(event: str, payload: dict[str, Any]) -> str:
    body = json.dumps(payload, ensure_ascii=False)
    body = secret_log_filter.redact(body)
    return f"event: {event}\ndata: {body}\n\n"


@router.get("/sessions/{session_id}")
async def get_session(session_id: str, branch_id: str | None = None):
    runtime.ensure_current()
    active = runtime.slots.get_active()
    bid = branch_id or active.branch_id
    msgs = runtime.slots.read_session_messages(bid, session_id)
    volumes = runtime.slots.get_volumes(bid)
    ep_num = int(session_id.split("_")[1]) if "_" in session_id and session_id.split("_")[1].isdigit() else 1
    vol_info = next((v.model_dump() for v in volumes if v.episode == ep_num), None)
    return {
        "branch_id": bid,
        "session_id": session_id,
        "episode": ep_num,
        "volume": vol_info,
        "messages": [m.model_dump() for m in msgs],
    }


@router.post("/chat/stream")
async def chat_stream(req: ChatStreamRequest, request: Request):
    runtime.ensure_current()
    if not runtime.archive_exists():
        raise HTTPException(status_code=400, detail="档案根目录不存在，请在设置中配置正确的 archive_root")

    s = runtime.config.settings
    active = runtime.slots.get_active()

    # Check external modification conflicts before proceeding
    if s.detect_external_changes:
        conflicts = runtime.guard.check_external_conflicts(active.archive_hashes)
        if conflicts:
            raise HTTPException(
                status_code=409,
                detail={"message": "检测到外部编辑器修改了主档文件", "changed_files": conflicts},
            )

    if not s.llm.base_url or not s.llm.model:
        raise HTTPException(status_code=400, detail="请先在设置页配置 GM 大脑（LLM）的 Base URL 与 Model")

    async def event_generator():
        branch_id = active.branch_id
        session_id = active.session_id
        next_turn = active.total_turn + (1 if req.channel == "ic" else 0)
        user_msg_id = f"msg_{uuid.uuid4().hex[:8]}"
        asst_msg_id = f"msg_{uuid.uuid4().hex[:8]}"

        # Save undo snapshot prior to applying this turn's mutation
        runtime.slots.save_undo_snapshot(branch_id, user_msg_id)

        user_msg = ChatMessage(
            msg_id=user_msg_id,
            turn=next_turn,
            episode=active.episode,
            role="user",
            channel=req.channel,
            ephemeral=req.ephemeral if req.channel == "ooc" else False,
            content=req.content,
        )

        # Slice index based on present characters and current input
        save_data = runtime.parser.parse_save_file()
        present_chars = save_data.get("present_characters", [])
        ep_messages = runtime.slots.read_session_messages(branch_id, session_id)

        pc_name = (save_data.get("pc") or {}).get("name", "")
        is_opening = (
            (active.episode == 1 and active.total_turn == 0 and len(ep_messages) == 0)
            or (active.episode == 1 and active.total_turn == 0 and pc_name in ("", "主角", "未命名"))
        )

        refs, slice_blocks = runtime.slicer.select_slices(
            present_characters=present_chars,
            user_input=req.content,
            current_turn=next_turn,
        )
        if is_opening or any(kw in req.content for kw in ("开局", "开始游戏", "起名", "创建角色")):
            open_refs, open_blocks = runtime.slicer.select_opening_slices()
            existing_labels = {b["label"] for b in slice_blocks}
            for r, b in zip(open_refs, open_blocks):
                if b["label"] not in existing_labels:
                    refs.insert(0, r)
                    slice_blocks.insert(0, b)
                    existing_labels.add(b["label"])

        slice_hits = [r.label for r in refs]

        volumes = runtime.slots.get_volumes(branch_id)
        ep_summary, tail_msgs = runtime.slots.get_handoff(branch_id)
        inventory = runtime.slots.get_inventory(branch_id)

        llm_user_content = req.content
        if is_opening and req.content.strip() in ("开始游戏", "开局", "新开局", "重新开局"):
            llm_user_content = (
                "先读本目录的 _开工_跑团_文字版.md 和 _跑团规则.md，然后新开局："
                "按 01 的「十六、开局流程」从创角第一屏开始，不读旧档；"
                "存档和支线台账等我说存档时再新建。"
            )

        prompt_messages, token_est = runtime.context.build_messages(
            slice_blocks=slice_blocks,
            volumes=volumes,
            handoff_summary=ep_summary,
            tail_messages=tail_msgs,
            episode_messages=ep_messages,
            inventory=inventory,
            user_content=llm_user_content,
            user_channel=req.channel,
            recalled_snippets=req.recalled_snippets,
            is_opening=is_opening,
        )

        # Append user message unless ephemeral OOC
        if not user_msg.ephemeral:
            runtime.slots.append_session_message(branch_id, session_id, user_msg)

        yield _sse(
            "meta",
            {
                "user_msg_id": user_msg_id,
                "msg_id": asst_msg_id,
                "turn": next_turn,
                "episode": active.episode,
                "slice_hits": slice_hits,
                "token_estimate": token_est,
            },
        )

        interceptor = StreamPatchInterceptor()
        raw_chunks: list[str] = []
        usage = TokenUsage(
            prompt_tokens=token_est["total_estimated_tokens"],
            completion_tokens=0,
            cached_tokens=0,
        )
        interrupted = False
        llm = runtime.get_llm()

        try:
            async for delta, final_usage in llm.stream_chat(prompt_messages, use_compaction=False):
                if await request.is_disconnected():
                    interrupted = True
                    break
                if final_usage is not None:
                    usage = final_usage
                if delta:
                    raw_chunks.append(delta)
                    visible = interceptor.feed(delta)
                    sh_live = interceptor.pop_scene_header()
                    if sh_live:
                        yield _sse("scene_header", {"msg_id": asst_msg_id, "scene_header": sh_live.model_dump()})
                    if visible:
                        yield _sse("delta", {"text": visible})
        except asyncio.CancelledError:
            interrupted = True
        except Exception as exc:
            err_text = secret_log_filter.redact(str(exc))
            yield _sse("error", {"code": "LLM_STREAM_ERROR", "message": err_text})
            return

        tail_visible, narrative, raw_patch, raw_ui = interceptor.flush_all()
        full_raw_response = secret_log_filter.redact("".join(raw_chunks))
        sh_flushed = interceptor.pop_scene_header()
        if sh_flushed:
            yield _sse("scene_header", {"msg_id": asst_msg_id, "scene_header": sh_flushed.model_dump()})
        if tail_visible:
            yield _sse("delta", {"text": tail_visible})

        scene_header = interceptor.get_scene_header()

        if interrupted:
            if scene_header is None:
                fb_sh, narrative_wo_sh = extract_leading_scene_header(narrative)
                if fb_sh:
                    scene_header = fb_sh
                    narrative = narrative_wo_sh
            partial_segments = split_narrative_segments(narrative)
            readable_partial = (
                render_segments_as_text(partial_segments)
                if DIALOGUE_START in narrative
                else narrative
            )
            partial_msg = ChatMessage(
                msg_id=asst_msg_id,
                turn=next_turn,
                episode=active.episode,
                role="assistant",
                channel=req.channel,
                ephemeral=user_msg.ephemeral,
                content=(readable_partial + "\n\n[已中断]").strip(),
                raw_response=full_raw_response,
                scene_header=scene_header,
                segments=partial_segments,
                slice_hits=slice_hits,
                token_usage=usage,
                interrupted=True,
            )
            if not partial_msg.ephemeral:
                runtime.slots.append_session_message(branch_id, session_id, partial_msg)
            yield _sse("system_notice", {"level": "warning", "message": "生成已中断，已保留半截正文且未推进状态补丁。"})
            yield _sse("done", {"token_usage": usage.model_dump(), "interrupted": True, "raw_response": full_raw_response})
            return

        ui_block = parse_ui_block(raw_ui) or extract_fallback_ui_block(narrative)
        has_ui_actions = bool(ui_block and (ui_block.get("actions") or ui_block.get("choice_groups")))
        is_opening_form = bool(
            is_opening
            and ui_block
            and (ui_block.get("inputs") or ui_block.get("choice_groups"))
        )

        if is_opening_form:
            # First-turn character creation: keep only the structured UI card in chat,
            # while preserving full_raw_response for Debug mode inspection.
            narrative = ""
            scene_header = None
            inline_pc_fields = {}
            inline_loc = None
            segments = []
        else:
            cleaned_narrative, inline_pc_fields, inline_loc = strip_inline_status_and_extract(
                narrative, has_ui_actions=has_ui_actions
            )
            if cleaned_narrative:
                narrative = cleaned_narrative
            if scene_header is None:
                fb_sh, narrative_wo_sh = extract_leading_scene_header(narrative)
                if fb_sh:
                    scene_header = fb_sh
                    narrative = narrative_wo_sh
            segments = split_narrative_segments(narrative)
            if DIALOGUE_START in narrative:
                narrative = render_segments_as_text(segments)

        if scene_header:
            yield _sse("scene_header", {"msg_id": asst_msg_id, "scene_header": scene_header.model_dump()})

        yield _sse(
            "segments",
            {
                "msg_id": asst_msg_id,
                "content": narrative,
                "segments": [seg.model_dump() for seg in segments],
            },
        )

        if ui_block:
            yield _sse("ui_block", {"msg_id": asst_msg_id, "ui_block": ui_block})

        patch_obj = None
        patch_dict: dict[str, Any] | None = None
        media_attachments: list[dict[str, Any]] = []
        episode_hint = "none"

        if req.channel == "ic":
            patch_obj, patch_warn = parse_state_patch(raw_patch)
            if patch_warn:
                yield _sse("system_notice", {"level": "warning", "message": patch_warn})
            if patch_obj:
                # Merge any inline status-card fields into pc_updates so LeftPanel always stays synced
                for k, v in inline_pc_fields.items():
                    patch_obj.pc_updates.setdefault(k, v)
                if inline_loc and not patch_obj.location:
                    patch_obj.location = inline_loc
                if scene_header:
                    if not patch_obj.location and scene_header.location:
                        patch_obj.location = scene_header.location
                    if not patch_obj.time_label and scene_header.time:
                        patch_obj.time_label = (
                            f"{scene_header.time}（{scene_header.clock}）"
                            if scene_header.clock
                            else scene_header.time
                        )
                # Also extract `同行` / `在场` characters from ui_block stats if present_add is empty
                if not patch_obj.present_add and ui_block:
                    for st in ui_block.get("stats") or []:
                        if isinstance(st, dict) and st.get("label") in ("同行", "在场", "同行人物"):
                            cname = str(st.get("value") or "").split("（")[0].split("(")[0].strip()
                            if cname and cname not in ("无", "暂无"):
                                patch_obj.present_add.append(cname)

                new_inv, inv_notes = apply_inventory_patch(inventory, patch_obj)
                runtime.slots.save_inventory(branch_id, new_inv)
                turn_inc = max(0, patch_obj.turn_advance)
                final_turn = active.total_turn + turn_inc
                new_hashes = runtime.parser.apply_patch_to_archive_files(patch_obj, final_turn, new_inv)
                idx_ok, idx_msg = runtime.slicer.rebuild_index()
                if not idx_ok:
                    yield _sse("system_notice", {"level": "warning", "message": idx_msg})

                active.total_turn = final_turn
                if turn_inc > 0:
                    active.episode_turn += 1
                active.last_msg_id = asst_msg_id
                active.archive_hashes.update(new_hashes)
                runtime.slots.save_active(active)
                runtime.slots.sync_branch_workspace(branch_id)

                patch_dict = patch_obj.model_dump()
                patch_dict["inventory_notes"] = inv_notes
                yield _sse("state_patch", patch_dict)

                # Optional background media intent
                if patch_obj.media_intent:
                    m_req = MediaRequest(
                        kind=str(patch_obj.media_intent.get("kind", "scene")),
                        characters=list(patch_obj.media_intent.get("characters", present_chars)),
                        scene_summary=str(patch_obj.media_intent.get("scene_summary", narrative[:160])),
                        prompt_hint=str(patch_obj.media_intent.get("prompt_hint", "")),
                        extra={
                            "branch_id": branch_id,
                            "rel_dir": f"影像/剧情图/{branch_id}",
                            "file_prefix": f"ep_{active.episode:02d}_{asst_msg_id}",
                        },
                    )
                    m_res = await runtime.get_media_provider().generate_image(m_req)
                    media_attachments.append(m_res.model_dump())
                    yield _sse("media_event", m_res.model_dump())

                episode_hint = runtime.episodes.check_turn_hint(
                    active.episode_turn, s.episode, suggest_handoff=patch_obj.suggest_handoff
                )
            else:
                # Advance turn counter mildly even if patch missing so UI stays consistent
                active.total_turn = next_turn
                active.episode_turn += 1
                active.last_msg_id = asst_msg_id
                runtime.slots.save_active(active)
                episode_hint = runtime.episodes.check_turn_hint(active.episode_turn, s.episode)

        asst_msg = ChatMessage(
            msg_id=asst_msg_id,
            turn=active.total_turn,
            episode=active.episode,
            role="assistant",
            channel=req.channel,
            ephemeral=user_msg.ephemeral,
            content=narrative,
            raw_response=full_raw_response,
            scene_header=scene_header,
            segments=segments,
            ui_block=ui_block,
            state_patch=patch_dict,
            media_attachments=media_attachments,
            slice_hits=slice_hits,
            token_usage=usage,
        )
        if not asst_msg.ephemeral:
            runtime.slots.append_session_message(branch_id, session_id, asst_msg)

        yield _sse(
            "episode_hint",
            {
                "hint": episode_hint,
                "episode": active.episode,
                "episode_turn": active.episode_turn,
                "soft_turn_limit": s.episode.soft_turn_limit,
                "hard_turn_limit": s.episode.hard_turn_limit,
            },
        )
        yield _sse("done", {"msg_id": asst_msg_id, "token_usage": usage.model_dump(), "raw_response": full_raw_response})

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/message/{msg_id}/edit")
async def edit_message(msg_id: str, req: EditMessageRequest):
    runtime.ensure_current()
    active = runtime.slots.get_active()
    msgs = runtime.slots.read_session_messages(active.branch_id, active.session_id)
    idx = next((i for i, m in enumerate(msgs) if m.msg_id == msg_id), -1)
    if idx == -1:
        raise HTTPException(status_code=404, detail="仅支持编辑当前活跃卷中的消息")

    target = msgs[idx]
    if target.role == "user":
        runtime.slots.restore_undo_snapshot(active.branch_id, target.msg_id)
        removed = msgs[idx:]
        kept = msgs[:idx]
        runtime.slots.write_session_messages(active.branch_id, active.session_id, kept)
        runtime.slots.delete_messages_media_files(removed)
        active = runtime.slots.get_active()
        active.episode_turn = sum(1 for m in kept if m.role == "user" and m.channel == "ic")
        active.last_msg_id = kept[-1].msg_id if kept else ""
        if kept:
            active.total_turn = kept[-1].turn
        runtime.slots.save_active(active)
        return {
            "ok": True,
            "msg_id": msg_id,
            "regenerate": True,
            "prompt_content": req.content,
            "channel": target.channel,
            "active": active.model_dump(),
        }

    edited_segments: list[dict[str, Any]] | None = None
    edited_content = req.content
    if target.role == "assistant":
        parsed_segs = split_narrative_segments(req.content)
        target.segments = parsed_segs
        edited_content = (
            render_segments_as_text(parsed_segs)
            if DIALOGUE_START in req.content
            else req.content
        )
        edited_segments = [s.model_dump() for s in parsed_segs]
    target.content = edited_content
    runtime.slots.write_session_messages(active.branch_id, active.session_id, msgs)
    return {
        "ok": True,
        "msg_id": msg_id,
        "regenerate": False,
        "content": edited_content,
        "segments": edited_segments,
    }


@router.post("/message/{msg_id}/rollback")
async def rollback_message(msg_id: str):
    """Rollback within the current active episode, restoring archive + inventory snapshot."""
    runtime.ensure_current()
    active = runtime.slots.get_active()
    msgs = runtime.slots.read_session_messages(active.branch_id, active.session_id)
    idx = next((i for i, m in enumerate(msgs) if m.msg_id == msg_id), -1)
    if idx == -1:
        raise HTTPException(
            status_code=400,
            detail="该消息不属于当前活跃卷，请通过「读档」选择历史槽位并分叉继续。",
        )

    # Restore undo snapshot of the first removed message if available
    removed = msgs[idx + 1:]
    restored = False
    for rm in removed:
        if runtime.slots.restore_undo_snapshot(active.branch_id, rm.msg_id):
            restored = True
            break

    kept = msgs[: idx + 1]
    runtime.slots.write_session_messages(active.branch_id, active.session_id, kept)
    runtime.slots.delete_messages_media_files(removed)
    active = runtime.slots.get_active()
    active.episode_turn = sum(1 for m in kept if m.role == "user" and m.channel == "ic")
    active.last_msg_id = kept[-1].msg_id if kept else ""
    if kept:
        active.total_turn = kept[-1].turn
    runtime.slots.save_active(active)
    return {"ok": True, "kept_count": len(kept), "snapshot_restored": restored, "active": active.model_dump()}


@router.post("/message/{msg_id}/regen")
async def prepare_regen(msg_id: str):
    """Prepare regeneration by rolling back the assistant reply and returning the preceding user prompt."""
    runtime.ensure_current()
    active = runtime.slots.get_active()
    msgs = runtime.slots.read_session_messages(active.branch_id, active.session_id)
    idx = next((i for i, m in enumerate(msgs) if m.msg_id == msg_id), -1)
    if idx == -1:
        raise HTTPException(status_code=400, detail="仅支持重生成当前活跃卷内的消息")

    # Find corresponding user message
    user_idx = idx - 1 if msgs[idx].role == "assistant" and idx > 0 else idx
    user_msg = msgs[user_idx]
    runtime.slots.restore_undo_snapshot(active.branch_id, user_msg.msg_id)

    removed = msgs[user_idx:]
    kept = msgs[:user_idx]
    runtime.slots.write_session_messages(active.branch_id, active.session_id, kept)
    runtime.slots.delete_messages_media_files(removed)
    active = runtime.slots.get_active()
    active.episode_turn = sum(1 for m in kept if m.role == "user" and m.channel == "ic")
    active.last_msg_id = kept[-1].msg_id if kept else ""
    if kept:
        active.total_turn = kept[-1].turn
    runtime.slots.save_active(active)

    return {
        "ok": True,
        "prompt_content": user_msg.content,
        "channel": user_msg.channel,
        "active": active.model_dump(),
    }
