from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .file_guard import FileGuard
from .schemas import InventoryItem, StatePatch

PC_KEY_ALIASES: dict[str, str] = {
    "name": "姓名",
    "pc_name": "姓名",
    "character_name": "姓名",
    "gender": "性别",
    "sex": "性别",
    "age": "年龄",
    "origin": "出身",
    "background": "出身",
    "martial_soul": "武魂",
    "wuhun": "武魂",
    "soul_power": "魂力",
    "soul_rank": "魂力",
    "rank": "魂力",
    "level": "魂力",
    "soul_ring": "魂环",
    "soul_rings": "魂环",
    "title": "称号",
    "bias": "属性偏向",
    "focus": "属性偏向",
    "tendency": "属性偏向",
    "money": "金钱",
    "gold": "金魂币",
    "coins": "金魂币",
    "hp": "气血",
    "health": "气血",
    "mental": "精神力",
    "spirit_power": "精神力",
    "status": "状态",
    "state": "状态",
    "faction": "归属",
    "master": "师承",
}

PC_ATTR_ORDER: tuple[str, ...] = (
    "武魂",
    "魂力",
    "魂环",
    "阶位",
    "境界",
    "修为",
    "称号",
    "属性偏向",
    "偏向",
    "属性",
    "气血",
    "体力",
    "精神力",
    "金钱",
    "金魂币",
    "出身",
    "年龄",
    "性别",
    "归属",
    "师承",
)

_PC_ATTR_RANK = {k: i for i, k in enumerate(PC_ATTR_ORDER)}


def normalize_pc_key(key: str) -> str:
    raw = key.strip(" *`")
    if not raw:
        return ""
    return PC_KEY_ALIASES.get(raw.lower(), raw)


def sort_pc_attributes(attrs: dict[str, str]) -> dict[str, str]:
    items = list(attrs.items())
    indexed = sorted(
        enumerate(items),
        key=lambda pair: (_PC_ATTR_RANK.get(pair[1][0], 1000), pair[0]),
    )
    return {k: v for _idx, (k, v) in indexed}


def _split_markdown_sections(text: str) -> list[tuple[str, int, str]]:
    """Split markdown into (heading_title, level, body) blocks."""
    sections: list[tuple[str, int, str]] = []
    current_title = "__ROOT__"
    current_level = 0
    buf: list[str] = []

    for line in text.splitlines():
        m = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if m:
            if buf or current_title != "__ROOT__":
                sections.append((current_title, current_level, "\n".join(buf).strip()))
            current_level = len(m.group(1))
            current_title = m.group(2).strip()
            buf = []
        else:
            buf.append(line)

    if buf or current_title != "__ROOT__":
        sections.append((current_title, current_level, "\n".join(buf).strip()))
    return sections


def _extract_kv_pairs(text: str) -> dict[str, str]:
    """Extract key: value pairs from bullet lines or plain lines."""
    result: dict[str, str] = {}
    for line in text.splitlines():
        cleaned = re.sub(r"^[\s\-*•>]+", "", line).strip()
        if not cleaned or cleaned.startswith("|") or cleaned.startswith("#"):
            continue
        m = re.match(r"^\*{0,2}([^：:|]{1,20})\*{0,2}\s*[：:]\s*(.+?)\s*$", cleaned)
        if m:
            key = m.group(1).strip(" *`")
            val = m.group(2).strip()
            if key and val:
                result[key] = val
    return result


def _parse_markdown_table(text: str) -> list[dict[str, str]]:
    """Parse first or all markdown tables in a section into row dicts."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("|")]
    if len(lines) < 2:
        return []
    headers = [c.strip(" *`") for c in lines[0].strip("|").split("|")]
    rows: list[dict[str, str]] = []
    for ln in lines[2:]:
        if re.match(r"^\|?[\s:\-|]+\|?$", ln):
            continue
        cols = [c.strip() for c in ln.strip("|").split("|")]
        if len(cols) < len(headers):
            cols.extend([""] * (len(headers) - len(cols)))
        rows.append({headers[i]: cols[i] for i in range(len(headers)) if headers[i]})
    return rows


class ArchiveParser:
    """Resilient parser and writeback utility for 斗罗世界 archive markdown files."""

    def __init__(self, guard: FileGuard) -> None:
        self.guard = guard

    def parse_save_file(self) -> dict[str, Any]:
        raw = self.guard.read_text("跑团存档.md", allow_missing=True)
        if not raw.strip():
            return {
                "exists": False,
                "turn": 0,
                "location": "未加载存档",
                "time_label": "",
                "pc": {"name": "主角", "attributes": {}, "status": []},
                "present_characters": [],
                "relationships": [],
                "situation": "",
                "scale_info": "",
                "has_inventory_section": False,
                "raw": "",
            }

        sections = _split_markdown_sections(raw)
        all_kv = _extract_kv_pairs(raw)

        # Turn detection
        turn = 0
        for key in ("当前回合", "回合", "总回合", "回合数"):
            if key in all_kv:
                m = re.search(r"(\d+)", all_kv[key])
                if m:
                    turn = int(m.group(1))
                    break
        if turn == 0:
            m_turn = re.search(r"(?:第\s*(\d+)\s*回合|T(\d+))", raw)
            if m_turn:
                turn = int(m_turn.group(1) or m_turn.group(2))

        location = (
            all_kv.get("当前地点")
            or all_kv.get("地点")
            or all_kv.get("位置")
            or all_kv.get("城点")
            or "未知地点"
        )
        time_label = (
            all_kv.get("当前时间")
            or all_kv.get("时间")
            or all_kv.get("时辰")
            or all_kv.get("日期")
            or ""
        )

        pc_name = all_kv.get("姓名") or all_kv.get("主角") or all_kv.get("主控") or all_kv.get("name") or "主角"
        pc_attrs: dict[str, str] = {}
        pc_status: list[str] = []
        present_chars: list[str] = []
        relationships: list[dict[str, str]] = []
        situation_parts: list[str] = []
        scale_parts: list[str] = []
        has_inventory_section = False

        for title, _lvl, body in sections:
            t_low = title.lower()
            if any(k in title for k in ("主角", "主控", "面板", "属性")):
                kvs = _extract_kv_pairs(body)
                for k, v in kvs.items():
                    nk = normalize_pc_key(k)
                    if not nk:
                        continue
                    if nk in ("姓名", "主角", "主控"):
                        if v and v not in ("未命名", "主角"):
                            pc_name = v
                        elif pc_name in ("", "主角"):
                            pc_name = v
                    elif nk in ("状态", "当前状态", "异常状态"):
                        for st in re.split(r"[,，、;/；]", v):
                            st_c = st.strip()
                            if st_c and st_c not in pc_status:
                                pc_status.append(st_c)
                    else:
                        pc_attrs[nk] = v
                for row in _parse_markdown_table(body):
                    if len(row) >= 2:
                        vals = list(row.values())
                        nk = normalize_pc_key(vals[0])
                        if nk and nk not in ("姓名", "主角", "主控", "状态"):
                            pc_attrs[nk] = vals[1]

            if any(k in title for k in ("在场", "同行", "当前人物", "在场角色")):
                for line in body.splitlines():
                    cleaned = re.sub(r"^[\s\-*•]+", "", line).strip()
                    if not cleaned or cleaned.startswith("|"):
                        continue
                    name = re.split(r"[：:（(—\-\s]", cleaned)[0].strip(" *`")
                    if name and name not in present_chars:
                        present_chars.append(name)
                for row in _parse_markdown_table(body):
                    first_val = next(iter(row.values()), "").strip(" *`")
                    if first_val and first_val not in present_chars:
                        present_chars.append(first_val)

            if any(k in title for k in ("情缘", "关系", "好感")):
                tbl = _parse_markdown_table(body)
                if tbl:
                    relationships.extend(tbl)
                else:
                    for k, v in _extract_kv_pairs(body).items():
                        relationships.append({"角色": k, "关系": v})

            if any(k in title for k in ("局势", "当前状态", "剧情", "摘要", "进度")):
                if body:
                    situation_parts.append(f"### {title}\n{body}")

            if any(k in title for k in ("尺度", "边界", "安全词")):
                if body:
                    scale_parts.append(body)

            if any(k in title for k in ("背包", "物品", "道具", "随身")):
                has_inventory_section = True

        # Also check inline kv for present characters
        if not present_chars:
            for k in ("在场人物", "在场角色", "同行人物", "在场"):
                if k in all_kv:
                    present_chars = [
                        c.strip(" *`")
                        for c in re.split(r"[,，、;/；]", all_kv[k])
                        if c.strip() and c.strip() not in ("无", "暂无", "空")
                    ]
                    break

        if not pc_attrs:
            for k in ("武魂", "魂力", "等级", "体力", "金钱", "金魂币", "境界", "修为"):
                if k in all_kv:
                    pc_attrs[k] = all_kv[k]

        # Clear stale `待创建` placeholder status once character creation has progressed
        if (turn > 0 or pc_attrs or pc_name not in ("", "主角", "未命名")) and pc_status:
            pc_status = [st for st in pc_status if st != "待创建"]

        pc_attrs = sort_pc_attributes(pc_attrs)

        return {
            "exists": True,
            "turn": turn,
            "location": location,
            "time_label": time_label,
            "pc": {
                "name": pc_name,
                "attributes": pc_attrs,
                "status": pc_status,
            },
            "present_characters": present_chars,
            "relationships": relationships,
            "situation": "\n\n".join(situation_parts) if situation_parts else raw[:1200],
            "scale_info": "\n".join(scale_parts),
            "has_inventory_section": has_inventory_section,
            "raw": raw,
        }

    def parse_quests(self) -> list[dict[str, str]]:
        raw = self.guard.read_text("支线台账.md", allow_missing=True)
        if not raw.strip():
            return []

        quests: list[dict[str, str]] = []
        sections = _split_markdown_sections(raw)
        for title, _lvl, body in sections:
            default_status = "进行中"
            if any(k in title for k in ("已完成", "完结", "结束")):
                default_status = "已完成"
            elif any(k in title for k in ("失败", "放弃", "失效")):
                default_status = "已失败"

            tbl = _parse_markdown_table(body)
            if tbl:
                for row in tbl:
                    name = (
                        row.get("支线")
                        or row.get("名称")
                        or row.get("任务")
                        or next(iter(row.values()), "")
                    )
                    status = row.get("状态") or row.get("进度") or default_status
                    note = row.get("备注") or row.get("说明") or row.get("详情") or ""
                    if name:
                        quests.append({"name": name, "status": status, "note": note})
                continue

            for line in body.splitlines():
                m = re.match(r"^\s*[-*]\s*(?:\[(x|X|\s)\]\s*)?(.+)$", line)
                if not m:
                    continue
                check = m.group(1)
                text = m.group(2).strip()
                status = "已完成" if check and check.lower() == "x" else default_status
                # Try `name (status): note` or `name：note`
                m_detail = re.match(r"^\*{0,2}([^：:（(]+)\*{0,2}(?:[（(]([^）)]+)[）)])?\s*[：:—\-]?\s*(.*)$", text)
                if m_detail:
                    q_name = m_detail.group(1).strip()
                    q_status = m_detail.group(2).strip() if m_detail.group(2) else status
                    q_note = m_detail.group(3).strip()
                    if q_name:
                        quests.append({"name": q_name, "status": q_status, "note": q_note})
        return quests

    def parse_portraits(self) -> dict[str, str]:
        """Parse `影像/_角色图总目.md` and scan `影像/角色图/` to map character -> relative path."""
        mapping: dict[str, str] = {}
        raw = self.guard.read_text("影像/_角色图总目.md", allow_missing=True)
        if raw:
            for line in raw.splitlines():
                m = re.search(
                    r"(?:^|\|\s*|\-\s*)\*{0,2}([^|：:\s]{1,16})\*{0,2}[^|\n]*?(影像[\\/][^|\s）)\"`]+\.(?:png|jpg|jpeg|webp))",
                    line,
                    re.IGNORECASE,
                )
                if m:
                    char = m.group(1).strip(" *`")
                    rel = m.group(2).replace("\\", "/")
                    mapping[char] = rel

        # Fallback scan of 影像/角色图/{角色}/ first image
        char_root = self.guard.root / "影像" / "角色图"
        if char_root.exists() and char_root.is_dir():
            for child in sorted(char_root.iterdir()):
                if child.is_dir() and child.name not in mapping:
                    for img in sorted(child.iterdir()):
                        if img.is_file() and img.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                            mapping[child.name] = f"影像/角色图/{child.name}/{img.name}"
                            break
                elif child.is_file() and child.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                    stem = child.stem
                    if stem not in mapping:
                        mapping[stem] = f"影像/角色图/{child.name}"
        return mapping

    def parse_wardrobe(self) -> dict[str, Any]:
        wardrobe_md = self.guard.read_text("影像/衣装卡/_衣柜.md", allow_missing=True)
        menu_md = self.guard.read_text("影像/换装菜单.md", allow_missing=True)
        options: list[dict[str, str]] = []
        for line in menu_md.splitlines():
            m = re.match(r"^\s*[-*0-9.]+\s*\*{0,2}([^：:\n]{1,30})\*{0,2}\s*(?:[：:]\s*(.+))?$", line)
            if m:
                label = m.group(1).strip()
                desc = (m.group(2) or "").strip()
                if label and not label.startswith("#"):
                    options.append({"label": label, "description": desc})
        return {
            "wardrobe_markdown": wardrobe_md,
            "menu_markdown": menu_md,
            "options": options[:60],
        }

    def parse_command_card(self) -> str:
        return self.guard.read_text("_玩家指令卡.md", allow_missing=True)

    def apply_patch_to_archive_files(
        self,
        patch: StatePatch,
        new_turn: int,
        inventory: list[InventoryItem],
    ) -> dict[str, str]:
        """Update `跑团存档.md` and `支线台账.md` cleanly and atomically."""
        hashes: dict[str, str] = {}
        save_raw = self.guard.read_text("跑团存档.md", allow_missing=True)
        if not save_raw.strip():
            # Initialize minimal valid save markdown if missing
            save_raw = (
                "# 跑团存档\n\n"
                f"- 当前回合：{new_turn}\n"
                f"- 当前地点：{patch.location or '未知地点'}\n"
                f"- 当前时间：{patch.time_label or ''}\n"
                "- 在场人物：\n"
            )

        updated_save = self._update_save_markdown(save_raw, patch, new_turn, inventory)
        hashes["跑团存档.md"] = self.guard.write_text_atomic("跑团存档.md", updated_save)

        if patch.quest_updates:
            quest_raw = self.guard.read_text("支线台账.md", allow_missing=True)
            updated_quest = self._update_quest_markdown(quest_raw, patch)
            hashes["支线台账.md"] = self.guard.write_text_atomic("支线台账.md", updated_quest)
        else:
            existing_q = self.guard.compute_file_hash("支线台账.md")
            if existing_q:
                hashes["支线台账.md"] = existing_q

        return hashes

    def _replace_kv_line(self, text: str, keys: tuple[str, ...], new_value: str) -> tuple[str, bool]:
        for key in keys:
            pattern = re.compile(
                rf"^([\s\-*]*\**{re.escape(key)}\**\s*[：:]\s*)(.+)$",
                re.MULTILINE,
            )
            if pattern.search(text):
                return pattern.sub(rf"\g<1>{new_value}", text, count=1), True
        return text, False

    def _upsert_pc_field(self, text: str, key: str, val_str: str) -> str:
        norm_key = normalize_pc_key(key)
        if not norm_key:
            return text
        if norm_key == "姓名":
            # Drop any stray English `- name：...` line so it never duplicates `- 姓名：...`
            text = re.sub(
                r"^[\s\-*]*\**(?:name|pc_name|character_name)\**\s*[：:]\s*.*(?:\r?\n)?",
                "",
                text,
                flags=re.MULTILINE | re.IGNORECASE,
            )
        updated, replaced = self._replace_kv_line(text, (norm_key,), val_str)
        if replaced:
            return updated
        # Append at the end of `## 主角面板` section (preserving logical order instead of reversing)
        m_sec = re.search(r"^(#{2,4}\s*(?:主角|主控|面板|属性).*?)$", text, re.MULTILINE)
        new_line = f"- {norm_key}：{val_str}"
        if m_sec:
            sec_start = m_sec.end()
            next_heading = re.search(r"^#{1,4}\s+", text[sec_start:], re.MULTILINE)
            if next_heading:
                sec_end = sec_start + next_heading.start()
                before = text[:sec_end].rstrip("\r\n")
                after = text[sec_end:].lstrip("\r\n")
                return f"{before}\n{new_line}\n\n{after}"
            return text.rstrip("\r\n") + f"\n{new_line}\n"
        return text.rstrip() + f"\n\n## 主角面板\n{new_line}\n"

    def _update_save_markdown(
        self,
        raw: str,
        patch: StatePatch,
        new_turn: int,
        inventory: list[InventoryItem],
    ) -> str:
        text, _ = self._replace_kv_line(raw, ("当前回合", "回合", "总回合", "回合数"), str(new_turn))
        if patch.location:
            text, replaced = self._replace_kv_line(text, ("当前地点", "地点", "位置", "城点"), patch.location)
            if not replaced:
                text = text.rstrip() + f"\n- 当前地点：{patch.location}\n"
        if patch.time_label:
            text, replaced = self._replace_kv_line(text, ("当前时间", "时间", "时辰"), patch.time_label)
            if not replaced:
                text = text.rstrip() + f"\n- 当前时间：{patch.time_label}\n"

        for k, v in patch.pc_updates.items():
            if v is None or str(v).strip() == "":
                continue
            val_str = "、".join(str(x) for x in v) if isinstance(v, list) else str(v)
            text = self._upsert_pc_field(text, k, val_str)

        # Auto-replace initial `状态：待创建` with `正常` once turn advances or PC fields are populated
        has_explicit_status = any(
            normalize_pc_key(k) in ("状态", "当前状态", "异常状态") for k in patch.pc_updates
        )
        if not has_explicit_status and (new_turn > 0 or patch.pc_updates):
            text = re.sub(
                r"^([\s\-*]*\**状态\**\s*[：:]\s*)待创建\s*$",
                r"\g<1>正常",
                text,
                count=1,
                flags=re.MULTILINE,
            )

        if patch.present_add or patch.present_remove:
            parsed = self.parse_save_file()
            chars = [
                c for c in parsed.get("present_characters", [])
                if c and c not in ("无", "暂无", "空")
            ]
            for c in patch.present_add:
                if c and c not in ("无", "暂无") and c not in chars:
                    chars.append(c)
            for c in patch.present_remove:
                if c in chars:
                    chars.remove(c)
            text, replaced = self._replace_kv_line(
                text,
                ("在场人物", "在场角色", "同行人物", "在场"),
                "、".join(chars) if chars else "无",
            )
            if not replaced:
                text = text.rstrip() + f"\n- 在场人物：{'、'.join(chars) if chars else '无'}\n"

        # If `跑团存档.md` has an explicit inventory section, synchronize it
        inv_heading = re.search(r"^(#{2,4}\s*(?:背包|物品|道具|随身物品).*?)$", text, re.MULTILINE)
        if inv_heading:
            start = inv_heading.end()
            next_heading = re.search(r"^#{1,4}\s+", text[start:], re.MULTILINE)
            end = start + next_heading.start() if next_heading else len(text)
            lines = []
            for item in inventory:
                eq = " [已装备]" if item.equipped else ""
                lines.append(f"- {item.name} x{item.quantity}{eq}：{item.summary or item.category}")
            inv_body = "\n" + ("\n".join(lines) if lines else "- （空）") + "\n\n"
            text = text[:start] + inv_body + text[end:].lstrip("\n")

        return text

    def _update_quest_markdown(self, raw: str, patch: StatePatch) -> str:
        text = raw.strip() or "# 支线台账\n\n## 进行中\n"
        lines = text.splitlines()
        for q in patch.quest_updates:
            matched = False
            for idx, line in enumerate(lines):
                if q.name in line and (line.strip().startswith("-") or line.strip().startswith("|")):
                    if line.strip().startswith("|"):
                        parts = [p.strip() for p in line.strip().strip("|").split("|")]
                        if len(parts) >= 3:
                            parts[1] = q.status
                            parts[2] = q.note or parts[2]
                            lines[idx] = "| " + " | ".join(parts) + " |"
                            matched = True
                            break
                    else:
                        mark = "[x] " if "完成" in q.status else ""
                        lines[idx] = f"- {mark}**{q.name}**（{q.status}）：{q.note}"
                        matched = True
                        break
            if not matched:
                mark = "[x] " if "完成" in q.status else ""
                lines.append(f"- {mark}**{q.name}**（{q.status}）：{q.note}")
        return "\n".join(lines) + "\n"
