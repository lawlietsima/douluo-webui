from __future__ import annotations

import json
import re
import uuid
from typing import Any

from .schemas import InventoryItem, MessageSegment, SceneHeader, StatePatch

PATCH_START = "<<<STATE_PATCH>>>"
PATCH_END = "<<<END_STATE_PATCH>>>"
UI_START = "<<<UI_BLOCK>>>"
UI_END = "<<<END_UI_BLOCK>>>"
SCENE_HEADER_START = "<<<SCENE_HEADER>>>"
SCENE_HEADER_END = "<<<END_SCENE_HEADER>>>"
DIALOGUE_START = "<<<DIALOGUE>>>"
DIALOGUE_END = "<<<END_DIALOGUE>>>"

_OUTER_QUOTES = "「」『』“”\"'‘’"


def _coerce_scene_header_dict(data: dict[str, Any]) -> SceneHeader | None:
    time_raw = (
        data.get("time")
        or data.get("time_label")
        or data.get("时间")
        or data.get("时辰")
        or data.get("日期")
        or ""
    )
    clock_raw = (
        data.get("clock")
        or data.get("hour")
        or data.get("period")
        or data.get("时刻")
        or data.get("时间段")
        or ""
    )
    region_raw = (
        data.get("region")
        or data.get("province")
        or data.get("行省")
        or data.get("区域")
        or data.get("所属")
        or ""
    )
    location_raw = (
        data.get("location")
        or data.get("place")
        or data.get("地点")
        or data.get("场景")
        or data.get("位置")
        or ""
    )
    ambient_raw = (
        data.get("ambient")
        or data.get("atmosphere")
        or data.get("weather")
        or data.get("环境")
        or data.get("氛围")
        or data.get("天气")
        or data.get("气象")
        or ""
    )

    time_s = str(time_raw).strip()
    clock_s = str(clock_raw).strip()
    region_s = str(region_raw).strip()
    location_s = str(location_raw).strip()
    ambient_s = str(ambient_raw).strip()

    # Split "巳时（09:00–11:00）" -> time="巳时", clock="09:00–11:00"
    if time_s and not clock_s:
        m_tc = re.match(r"^([^（(]+?)\s*[（(]([^）)]+)[）)]\s*$", time_s)
        if m_tc:
            time_s = m_tc.group(1).strip()
            clock_s = m_tc.group(2).strip()

    # Split "法斯诺行省，诺丁城外三里官道" -> region="法斯诺行省", location="诺丁城外三里官道"
    if location_s and not region_s:
        for sep in ("，", ",", "·"):
            if sep in location_s:
                parts = [p.strip() for p in location_s.split(sep, 1)]
                if len(parts) == 2 and parts[0] and parts[1] and len(parts[0]) <= 12:
                    region_s, location_s = parts[0], parts[1]
                    break

    if not time_s and not location_s and not region_s:
        return None
    return SceneHeader(
        time=time_s,
        clock=clock_s,
        region=region_s,
        location=location_s,
        ambient=ambient_s,
    )


def parse_scene_header(raw_header: str) -> SceneHeader | None:
    """Tolerant JSON parser for `<<<SCENE_HEADER>>>...<<<END_SCENE_HEADER>>>`."""
    if not raw_header or not raw_header.strip():
        return None
    cleaned = raw_header.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    m_obj = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if m_obj:
        cleaned = m_obj.group(0)
    cleaned = re.sub(r",\s*([}\]])", r"\1", cleaned)
    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            return _coerce_scene_header_dict(data)
    except Exception:
        pass
    return None


def extract_leading_scene_header(narrative: str) -> tuple[SceneHeader | None, str]:
    """
    Fallback extractor for legacy plain-text scene headers on the very first non-empty line, e.g.:
    - `巳时（09:00–11:00）·法斯诺行省，诺丁城外三里官道`
    - `◇ 斗罗第一年 · 巳时 · 诺丁城外官道 ◇`
    Returns `(scene_header_or_none, remaining_narrative)`.
    """
    if not narrative or not narrative.strip():
        return None, narrative

    lines = narrative.splitlines()
    first_idx = next((i for i, ln in enumerate(lines) if ln.strip()), -1)
    if first_idx == -1:
        return None, narrative

    first = lines[first_idx].strip()
    if len(first) > 68 or DIALOGUE_START in first or SCENE_HEADER_START in first:
        return None, narrative

    # Style 1: ◇ ... · ... ◇
    m_diamond = re.match(r"^◇\s*(.+?)\s*◇$", first)
    if m_diamond and "·" in m_diamond.group(1):
        parts = [p.strip() for p in m_diamond.group(1).split("·") if p.strip()]
        if len(parts) >= 2:
            sh = _coerce_scene_header_dict(
                {
                    "time": " · ".join(parts[:-1]) if len(parts) >= 2 else parts[0],
                    "location": parts[-1],
                }
            )
            if sh:
                rest = "\n".join(lines[first_idx + 1 :]).lstrip("\n")
                return sh, rest

    # Style 2: 巳时（09:00–11:00）·法斯诺行省，诺丁城外三里官道
    m_shichen = re.match(
        r"^([^。！？·|｜]{0,16}[子丑寅卯辰巳午未申酉戌亥]时(?:\s*[（(][^）)]{1,20}[）)])?)\s*[·|｜]\s*(.+)$",
        first,
    )
    if m_shichen:
        sh = _coerce_scene_header_dict(
            {"time": m_shichen.group(1).strip(), "location": m_shichen.group(2).strip()}
        )
        if sh:
            rest = "\n".join(lines[first_idx + 1 :]).lstrip("\n")
            return sh, rest

    # Style 3: 第一年 · 某月 · 某地
    m_day = re.match(
        r"^(第[^·。\n]{1,12}(?:年|日)[^·。\n]{0,12})\s*[·|｜]\s*(.+)$",
        first,
    )
    if m_day:
        sh = _coerce_scene_header_dict(
            {"time": m_day.group(1).strip(), "location": m_day.group(2).strip()}
        )
        if sh:
            rest = "\n".join(lines[first_idx + 1 :]).lstrip("\n")
            return sh, rest

    return None, narrative


def _clean_dialogue_text(text: str) -> str:
    s = text.strip()
    while len(s) >= 2 and (
        (s[0] == "「" and s[-1] == "」")
        or (s[0] == "『" and s[-1] == "』")
        or (s[0] == "“" and s[-1] == "”")
        or (s[0] == '"' and s[-1] == '"')
        or (s[0] == "'" and s[-1] == "'")
        or (s[0] == "‘" and s[-1] == "’")
    ):
        s = s[1:-1].strip()
    return s


def _coerce_dialogue_entry(item: Any) -> MessageSegment | None:
    if not isinstance(item, dict):
        return None
    speaker_raw = (
        item.get("speaker")
        or item.get("人名")
        or item.get("人物")
        or item.get("角色")
        or item.get("说话人")
        or item.get("name")
        or item.get("character")
        or ""
    )
    text_raw = (
        item.get("text")
        or item.get("对话内容")
        or item.get("对白")
        or item.get("台词")
        or item.get("内容")
        or item.get("content")
        or item.get("dialogue")
        or item.get("line")
        or ""
    )
    emotion_raw = (
        item.get("emotion")
        or item.get("语境中的情绪")
        or item.get("情绪")
        or item.get("语气")
        or item.get("神态")
        or item.get("mood")
        or item.get("tone")
        or ""
    )
    speaker = str(speaker_raw).strip()
    text = _clean_dialogue_text(str(text_raw))
    emotion = str(emotion_raw).strip() or None
    if not text:
        return None
    return MessageSegment(
        type="dialogue",
        speaker=speaker or "未知人物",
        text=text,
        emotion=emotion,
    )


def parse_dialogue_block(raw_dialogue: str) -> list[MessageSegment]:
    """
    Tolerant JSON parser for a `<<<DIALOGUE>>>...<<<END_DIALOGUE>>>` block.
    Supports both a single JSON object `{speaker, text, emotion}` and a JSON array `[...]`,
    as well as Chinese key aliases (`人名`, `对话内容`, `语境中的情绪`).
    """
    if not raw_dialogue or not raw_dialogue.strip():
        return []

    cleaned = raw_dialogue.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    # Extract outermost JSON object or array if extra whitespace/prose leaked around it
    m_arr = re.search(r"\[.*\]", cleaned, flags=re.DOTALL)
    m_obj = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if m_arr and (not m_obj or m_arr.start() < m_obj.start()):
        cleaned = m_arr.group(0)
    elif m_obj:
        cleaned = m_obj.group(0)

    cleaned = re.sub(r",\s*([}\]])", r"\1", cleaned)

    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            seg = _coerce_dialogue_entry(data)
            return [seg] if seg else []
        if isinstance(data, list):
            segs: list[MessageSegment] = []
            for entry in data:
                seg = _coerce_dialogue_entry(entry)
                if seg:
                    segs.append(seg)
            return segs
    except Exception:
        pass

    # Lightweight regex salvage if JSON had unescaped inner quotes
    m_sp = re.search(r'"(?:speaker|人名|人物|角色|说话人|name)"\s*:\s*"([^"]+)"', cleaned)
    m_tx = re.search(r'"(?:text|对话内容|对白|台词|内容|content)"\s*:\s*"([^"]+)"', cleaned)
    m_em = re.search(r'"(?:emotion|语境中的情绪|情绪|语气|mood)"\s*:\s*"([^"]+)"', cleaned)
    if m_tx:
        seg = _coerce_dialogue_entry(
            {
                "speaker": m_sp.group(1) if m_sp else "",
                "text": m_tx.group(1),
                "emotion": m_em.group(1) if m_em else "",
            }
        )
        return [seg] if seg else []

    return []


def format_dialogue_line(seg: MessageSegment, *, markdown: bool = False) -> str:
    speaker = (seg.speaker or "未知人物").strip()
    if markdown:
        return f"**{speaker}**：「{seg.text}」"
    return f"{speaker}：「{seg.text}」"


def render_segments_as_text(segments: list[MessageSegment]) -> str:
    """Render structured narration + dialogue segments into clean readable plain text."""
    blocks: list[str] = []
    for seg in segments:
        if seg.type == "dialogue":
            blocks.append(format_dialogue_line(seg, markdown=False))
        elif seg.text.strip():
            blocks.append(seg.text.strip())
    return "\n\n".join(blocks).strip()


class StreamPatchInterceptor:
    """
    Incrementally filters streaming LLM text so:
    - `<<<SCENE_HEADER>>>...<<<END_SCENE_HEADER>>>` is captured silently into `SceneHeader`
      and exposed immediately via `pop_scene_header()` so the UI banner appears before prose completes;
    - `<<<DIALOGUE>>>...<<<END_DIALOGUE>>>` blocks are buffered cleanly and emitted as readable
      streaming previews without exposing raw JSON/tags, while keeping the raw markers in
      `full_narrative` for exact JSON segment parsing;
    - `<<<UI_BLOCK>>>...<<<END_UI_BLOCK>>>` and `<<<STATE_PATCH>>>...<<<END_STATE_PATCH>>>`
      are never emitted to the player chat stream, while buffering both raw JSON payloads cleanly.
    """

    def __init__(self) -> None:
        self._mode: str = "narrative"  # narrative | scene_header | dialogue | hidden
        self._pending = ""
        self._scene_buf = ""
        self._dialogue_buf = ""
        self._scene_header: SceneHeader | None = None
        self._pending_scene_header: SceneHeader | None = None
        self._narrative_chunks: list[str] = []
        self._patch_chunks: list[str] = []

    def pop_scene_header(self) -> SceneHeader | None:
        sh = self._pending_scene_header
        self._pending_scene_header = None
        return sh

    def get_scene_header(self) -> SceneHeader | None:
        return self._scene_header

    def _finalize_scene_header(self, raw_header: str) -> None:
        parsed = parse_scene_header(raw_header)
        if parsed:
            self._scene_header = parsed
            self._pending_scene_header = parsed

    def _emit_dialogue_preview(self, raw_dlg: str) -> str:
        segs = parse_dialogue_block(raw_dlg)
        if not segs:
            return ""
        lines = [format_dialogue_line(s, markdown=True) for s in segs]
        return "\n\n" + "\n\n".join(lines) + "\n\n"

    def feed(self, chunk: str) -> str:
        if not chunk:
            return ""
        if self._mode == "hidden":
            self._append_hidden(chunk)
            return ""

        out_parts: list[str] = []
        buf = chunk

        while buf:
            if self._mode == "hidden":
                self._append_hidden(buf)
                break

            if self._mode == "scene_header":
                self._scene_buf += buf
                buf = ""
                end_idx = self._scene_buf.find(SCENE_HEADER_END)
                if end_idx != -1:
                    raw_sh = self._scene_buf[:end_idx]
                    rest = self._scene_buf[end_idx + len(SCENE_HEADER_END):].lstrip("\r\n")
                    self._scene_buf = ""
                    self._finalize_scene_header(raw_sh)
                    self._mode = "narrative"
                    buf = rest
                    continue

                # Safety valve if model forgot <<<END_SCENE_HEADER>>>
                for marker, next_mode in (
                    (DIALOGUE_START, "dialogue"),
                    (UI_START, "hidden"),
                    (PATCH_START, "hidden"),
                ):
                    m_idx = self._scene_buf.find(marker)
                    if m_idx != -1:
                        raw_sh = self._scene_buf[:m_idx]
                        rest = self._scene_buf[m_idx:]
                        self._scene_buf = ""
                        self._finalize_scene_header(raw_sh)
                        self._mode = "narrative"
                        buf = rest
                        break
                break

            if self._mode == "dialogue":
                self._dialogue_buf += buf
                buf = ""
                end_idx = self._dialogue_buf.find(DIALOGUE_END)
                if end_idx != -1:
                    raw_dlg = self._dialogue_buf[:end_idx]
                    rest = self._dialogue_buf[end_idx + len(DIALOGUE_END):]
                    self._dialogue_buf = ""
                    self._narrative_chunks.append(f"{DIALOGUE_START}{raw_dlg}{DIALOGUE_END}")
                    preview = self._emit_dialogue_preview(raw_dlg)
                    if preview:
                        out_parts.append(preview)
                    self._mode = "narrative"
                    buf = rest
                    continue

                # Safety valve: model forgot <<<END_DIALOGUE>>> before UI_BLOCK or STATE_PATCH
                ui_idx = self._dialogue_buf.find(UI_START)
                patch_idx = self._dialogue_buf.find(PATCH_START)
                stop_idx = -1
                if ui_idx != -1 and (patch_idx == -1 or ui_idx < patch_idx):
                    stop_idx = ui_idx
                elif patch_idx != -1:
                    stop_idx = patch_idx
                if stop_idx != -1:
                    raw_dlg = self._dialogue_buf[:stop_idx]
                    hidden_rest = self._dialogue_buf[stop_idx:]
                    self._dialogue_buf = ""
                    self._narrative_chunks.append(f"{DIALOGUE_START}{raw_dlg}{DIALOGUE_END}")
                    preview = self._emit_dialogue_preview(raw_dlg)
                    if preview:
                        out_parts.append(preview)
                    self._mode = "hidden"
                    self._append_hidden(hidden_rest)
                break

            # _mode == "narrative"
            combined = self._pending + buf
            buf = ""

            sh_idx = combined.find(SCENE_HEADER_START)
            dlg_idx = combined.find(DIALOGUE_START)
            ui_idx = combined.find(UI_START)
            patch_idx = combined.find(PATCH_START)

            candidates: list[tuple[int, str]] = []
            if sh_idx != -1:
                candidates.append((sh_idx, "scene_header"))
            if dlg_idx != -1:
                candidates.append((dlg_idx, "dialogue"))
            if ui_idx != -1:
                candidates.append((ui_idx, "ui"))
            if patch_idx != -1:
                candidates.append((patch_idx, "patch"))

            if candidates:
                hit_idx, hit_kind = min(candidates, key=lambda x: x[0])
                visible = combined[:hit_idx]
                self._pending = ""
                if visible:
                    self._narrative_chunks.append(visible)
                    out_parts.append(visible)
                if hit_kind == "scene_header":
                    self._mode = "scene_header"
                    buf = combined[hit_idx + len(SCENE_HEADER_START):]
                    continue
                elif hit_kind == "dialogue":
                    self._mode = "dialogue"
                    buf = combined[hit_idx + len(DIALOGUE_START):]
                    continue
                else:
                    self._mode = "hidden"
                    self._append_hidden(combined[hit_idx:])
                    break

            keep = max(len(PATCH_START), len(UI_START), len(DIALOGUE_START), len(SCENE_HEADER_START)) - 1
            if len(combined) > keep:
                emit = combined[:-keep]
                self._pending = combined[-keep:]
                self._narrative_chunks.append(emit)
                out_parts.append(emit)
            else:
                self._pending = combined
            break

        return "".join(out_parts)

    def _append_hidden(self, text: str) -> None:
        self._patch_chunks.append(text)

    def flush(self) -> tuple[str, str, str]:
        """Backward-compatible 3-tuple: (final_visible_tail, full_narrative, raw_patch_json)."""
        tail, narrative, raw_patch, _raw_ui = self.flush_all()
        return tail, narrative, raw_patch

    def flush_all(self) -> tuple[str, str, str, str]:
        """Returns (final_visible_tail, full_narrative, raw_patch_json, raw_ui_json)."""
        tail = ""
        if self._mode == "narrative" and self._pending:
            tail = self._pending
            self._narrative_chunks.append(tail)
            self._pending = ""
        elif self._mode == "scene_header" and self._scene_buf:
            self._finalize_scene_header(self._scene_buf)
            self._scene_buf = ""
        elif self._mode == "dialogue" and self._dialogue_buf:
            raw_dlg = self._dialogue_buf
            self._dialogue_buf = ""
            self._narrative_chunks.append(f"{DIALOGUE_START}{raw_dlg}{DIALOGUE_END}")
            tail = self._emit_dialogue_preview(raw_dlg)

        narrative = "".join(self._narrative_chunks).rstrip()
        hidden = "".join(self._patch_chunks)

        raw_ui = ""
        u_s = hidden.find(UI_START)
        if u_s != -1:
            u_body = hidden[u_s + len(UI_START):]
            u_e = u_body.find(UI_END)
            raw_ui = (u_body[:u_e] if u_e != -1 else u_body).strip()

        raw_patch = ""
        p_s = hidden.find(PATCH_START)
        if p_s != -1:
            p_body = hidden[p_s + len(PATCH_START):]
            p_e = p_body.find(PATCH_END)
            raw_patch = (p_body[:p_e] if p_e != -1 else p_body).strip()

        return tail, narrative, raw_patch, raw_ui


CATEGORY_ALIASES: dict[str, str] = {
    "equipment": "equipment",
    "装备": "equipment",
    "武器": "equipment",
    "防具": "equipment",
    "consumable": "consumable",
    "消耗": "consumable",
    "消耗品": "consumable",
    "药水": "consumable",
    "丹药": "consumable",
    "key_item": "key_item",
    "关键": "key_item",
    "关键道具": "key_item",
    "道具": "key_item",
    "物品": "key_item",
    "clue": "clue",
    "线索": "clue",
    "笔记": "clue",
    "信件": "clue",
}


def _coerce_patch_dict(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize common LLM quirks (null lists/dicts, Chinese categories, string entries) before validation."""
    data = dict(raw)

    if data.get("turn_advance") is None:
        data["turn_advance"] = 0
    if data.get("suggest_handoff") is None:
        data["suggest_handoff"] = False

    for list_field in ("present_add", "present_remove", "items_added", "items_removed", "items_updated", "quest_updates"):
        val = data.get(list_field)
        if val is None:
            data[list_field] = []
        elif isinstance(val, str):
            data[list_field] = [val] if val.strip() else []
        elif not isinstance(val, list):
            data[list_field] = []

    for dict_field in ("pc_updates", "equip_changes", "outfit_changes"):
        val = data.get(dict_field)
        if not isinstance(val, dict):
            data[dict_field] = {}

    # Sanitize outfit_changes to str->str
    data["outfit_changes"] = {
        str(k): str(v) for k, v in data["outfit_changes"].items() if v is not None
    }
    # Sanitize equip_changes to str->bool
    data["equip_changes"] = {
        str(k): bool(v) for k, v in data["equip_changes"].items() if v is not None
    }

    # Sanitize items_added
    norm_added: list[dict[str, Any]] = []
    for item in data["items_added"]:
        if isinstance(item, str) and item.strip():
            norm_added.append({"name": item.strip(), "category": "key_item", "quantity": 1})
        elif isinstance(item, dict) and item.get("name"):
            cat = str(item.get("category") or "key_item").strip().lower()
            item_copy = dict(item)
            item_copy["category"] = CATEGORY_ALIASES.get(cat, "key_item")
            if item_copy.get("quantity") is None:
                item_copy["quantity"] = 1
            norm_added.append(item_copy)
    data["items_added"] = norm_added

    # Sanitize items_removed
    norm_removed: list[dict[str, Any] | str] = []
    for item in data["items_removed"]:
        if isinstance(item, str) and item.strip():
            norm_removed.append(item.strip())
        elif isinstance(item, dict) and item.get("name"):
            name = str(item["name"]).strip()
            if not name:
                continue
            raw_qty = item.get("quantity")
            if raw_qty is None:
                qty = 1
            elif isinstance(raw_qty, str) and raw_qty.strip().lower() in ("all", "全部", "所有"):
                qty = 999999
            else:
                try:
                    qty = max(1, int(raw_qty))
                except (TypeError, ValueError):
                    qty = 1
            norm_removed.append({"name": name, "quantity": qty})
    data["items_removed"] = norm_removed

    # Sanitize quest_updates
    norm_quests: list[dict[str, Any]] = []
    for q in data["quest_updates"]:
        if isinstance(q, str) and q.strip():
            norm_quests.append({"name": q.strip(), "status": "进行中", "note": ""})
        elif isinstance(q, dict) and q.get("name"):
            norm_quests.append(
                {
                    "name": str(q["name"]),
                    "status": str(q.get("status") or "进行中"),
                    "note": str(q.get("note") or ""),
                }
            )
    data["quest_updates"] = norm_quests

    # Sanitize media_intent
    mi = data.get("media_intent")
    if not isinstance(mi, dict):
        data["media_intent"] = None

    return data


def parse_state_patch(raw_patch: str) -> tuple[StatePatch | None, str | None]:
    """Tolerant JSON parser for STATE_PATCH with regex/code-fence cleanup and field coercion."""
    if not raw_patch or not raw_patch.strip():
        return None, "本轮模型未输出状态补丁，正文已保留，可手动微调或重试结算。"

    cleaned = raw_patch.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    # Extract outermost JSON object if extra prose leaked around it
    m = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if m:
        cleaned = m.group(0)

    # Remove trailing commas before } or ]
    cleaned = re.sub(r",\s*([}\]])", r"\1", cleaned)

    try:
        data = json.loads(cleaned)
        if not isinstance(data, dict):
            return None, "本轮状态补丁格式非对象，正文已保留，可手动微调。"
        coerced = _coerce_patch_dict(data)
        patch = StatePatch.model_validate(coerced)
        return patch, None
    except Exception as exc:
        return None, f"本轮状态补丁解析失败（{exc.__class__.__name__}），正文已保留，可手动微调。"


def _append_narration_lines(segments: list[MessageSegment], text: str) -> None:
    for para in text.splitlines():
        line = para.strip()
        if line:
            segments.append(MessageSegment(type="narration", text=line))


def split_narrative_segments(narrative: str) -> list[MessageSegment]:
    """
    Split narrative text into narration and dialogue segments.
    - Primary path: directly parses structured `<<<DIALOGUE>>>{...}<<<END_DIALOGUE>>>` JSON blocks
      (speaker, text, emotion) in exact narrative order without fragile regex guessing.
    - Fallback path (for legacy messages or manual plain-text edits without `<<<DIALOGUE>>>`):
      supports `角色名（情绪）：「对白」`, `角色名：「对白」`, and inline named-speaker attribution.
    """
    segments: list[MessageSegment] = []
    if not narrative or not narrative.strip():
        return segments

    if DIALOGUE_START in narrative:
        pattern = re.compile(
            re.escape(DIALOGUE_START) + r"(.*?)" + re.escape(DIALOGUE_END),
            flags=re.DOTALL,
        )
        pos = 0
        for m in pattern.finditer(narrative):
            _append_narration_lines(segments, narrative[pos : m.start()])
            segments.extend(parse_dialogue_block(m.group(1)))
            pos = m.end()

        tail = narrative[pos:]
        if DIALOGUE_START in tail:
            d_idx = tail.find(DIALOGUE_START)
            _append_narration_lines(segments, tail[:d_idx])
            segments.extend(parse_dialogue_block(tail[d_idx + len(DIALOGUE_START) :]))
        else:
            _append_narration_lines(segments, tail)
        return segments

    # Fallback path for legacy messages or manual plain-text edits:
    # Matches `角色名（情绪）：「对白」` or `**角色名**（情绪）：“对白”`
    explicit_with_emotion = re.compile(
        r"^\s*\*{0,2}([^：:\s“”「」\"'，。！？（(]{1,10})\*{0,2}\s*[（(]([^）)]{1,24})[）)]\s*[：:]\s*[“「\"](.+?)[”」\"]\s*$"
    )
    # Matches inline speaker attribution right before quote on the same line: `唐三低声道：「对白」`
    inline_speaker = re.compile(
        r"^([^，。！？「」“”：:\s]{1,10}?)(?:压低声音|低声|轻声|冷声|沉声|笑着|微笑|开口|答|回|喊|哼|说|道|问)[道着：:，\s]*[“「\"]([^”」\"]+)[”」\"]\s*$"
    )
    # Matches explicit `角色名：「对白」` or `**角色名**：“对白”`
    explicit_speaker = re.compile(
        r"^\s*\*{0,2}([^：:\s“”「」\"'，。！？]{1,8})\*{0,2}\s*[：:]\s*[“「\"](.+?)[”」\"]\s*$"
    )

    for para in narrative.splitlines():
        line = para.strip()
        if not line:
            continue
        m_em = explicit_with_emotion.match(line)
        if m_em:
            segments.append(
                MessageSegment(
                    type="dialogue",
                    speaker=m_em.group(1).strip(),
                    emotion=m_em.group(2).strip(),
                    text=_clean_dialogue_text(m_em.group(3)),
                )
            )
            continue
        m_in = inline_speaker.match(line)
        if m_in:
            lead = m_in.group(1).strip()
            speaker_name = lead[:6] if len(lead) <= 6 else lead[:4]
            segments.append(
                MessageSegment(type="dialogue", speaker=speaker_name, text=_clean_dialogue_text(m_in.group(2)))
            )
            continue
        m_sp = explicit_speaker.match(line)
        if m_sp:
            segments.append(
                MessageSegment(type="dialogue", speaker=m_sp.group(1), text=_clean_dialogue_text(m_sp.group(2)))
            )
            continue
        segments.append(MessageSegment(type="narration", text=line))

    return segments


def strip_inline_status_and_extract(
    narrative: str,
    *,
    has_ui_actions: bool = False,
) -> tuple[str, dict[str, str], str | None]:
    """
    Remove redundant in-chat `◇ 状态卡 ... ◇` blocks and `指令：面板 | ...` lines from narrative,
    returning `(cleaned_narrative, extracted_pc_fields, extracted_location)`.
    Also strips trailing duplicate numbered options when `has_ui_actions` is True.
    """
    if not narrative:
        return "", {}, None

    lines = narrative.splitlines()
    out_lines: list[str] = []
    pc_fields: dict[str, str] = {}
    extracted_loc: str | None = None

    in_status_card = False
    in_dialogue_block = False
    status_start_re = re.compile(r"^[◇◆【\[]\s*状态卡.*$")
    kv_re = re.compile(r"^\*{0,2}([^：:|]{1,12})\*{0,2}\s*[：:]\s*(.+)$")
    cmd_line_re = re.compile(r"^指令\s*[：:]\s*面板.*$")
    opt_line_re = re.compile(r"^[一二三四五六七八九十\d]+[、.．]\s*.+$")

    known_panel_keys = {
        "姓名", "魂力", "称号", "归属", "师承", "武魂", "魂环", "阶位",
        "金魂币", "气血", "精神力", "属性", "所在地", "主线提示", "情缘", "状态",
    }

    for line in lines:
        if in_dialogue_block:
            out_lines.append(line)
            if DIALOGUE_END in line:
                in_dialogue_block = False
            continue

        if DIALOGUE_START in line:
            in_status_card = False
            out_lines.append(line)
            if DIALOGUE_END not in line:
                in_dialogue_block = True
            continue

        s = line.strip()
        if status_start_re.match(s):
            in_status_card = True
            continue
        if cmd_line_re.match(s):
            in_status_card = False
            continue
        if in_status_card:
            if not s or re.match(r"^[─\-=_]{4,}$", s):
                continue
            m_kv = kv_re.match(s)
            if m_kv and m_kv.group(1).strip() in known_panel_keys:
                k = m_kv.group(1).strip()
                v = m_kv.group(2).strip()
                if k == "所在地":
                    extracted_loc = v
                elif k not in ("主线提示", "情缘"):
                    pc_fields[k] = v
                continue
            # End of status card when hitting numbered options or non-KV prose
            in_status_card = False

        out_lines.append(line)

    # If UI card already renders clickable actions, trim trailing duplicate numbered option lines
    if has_ui_actions:
        while out_lines and (not out_lines[-1].strip() or opt_line_re.match(out_lines[-1].strip())):
            if out_lines[-1].strip() and not opt_line_re.match(out_lines[-1].strip()):
                break
            out_lines.pop()

    cleaned = "\n".join(out_lines).strip()
    return cleaned, pc_fields, extracted_loc


def apply_inventory_patch(
    inventory: list[InventoryItem],
    patch: StatePatch,
) -> tuple[list[InventoryItem], list[str]]:
    """Apply items_added / items_removed / items_updated / equip_changes to inventory list."""
    items = [item.model_copy(deep=True) for item in inventory]
    notes: list[str] = []

    for add in patch.items_added:
        existing = next((it for it in items if it.name == add.name), None)
        if existing:
            existing.quantity += max(1, add.quantity)
            if add.summary:
                existing.summary = add.summary
            if add.effect_hint:
                existing.effect_hint = add.effect_hint
        else:
            items.append(
                InventoryItem(
                    id=f"item_{uuid.uuid4().hex[:8]}",
                    name=add.name,
                    category=add.category,
                    quantity=max(1, add.quantity),
                    equipped=add.equipped,
                    usable=add.usable,
                    summary=add.summary,
                    effect_hint=add.effect_hint,
                )
            )
        notes.append(f"+{add.name} x{max(1, add.quantity)}")

    for rem in patch.items_removed:
        if isinstance(rem, str):
            r_name, r_qty = rem, 1
        else:
            r_name, r_qty = rem.name, max(1, rem.quantity)
        existing = next((it for it in items if it.name == r_name), None)
        if existing:
            removed_qty = min(existing.quantity, r_qty)
            existing.quantity -= r_qty
            if existing.quantity <= 0:
                items = [it for it in items if it.id != existing.id]
            notes.append(f"-{r_name} x{removed_qty}")

    for upd in patch.items_updated:
        name = upd.get("name")
        existing = next((it for it in items if it.name == name), None)
        if existing:
            for field in ("quantity", "equipped", "usable", "summary", "effect_hint", "category"):
                if field in upd and upd[field] is not None:
                    setattr(existing, field, upd[field])

    for name, eq in patch.equip_changes.items():
        existing = next((it for it in items if it.name == name), None)
        if existing:
            existing.equipped = bool(eq)
            notes.append(f"{'装备' if eq else '卸下'} {name}")

    return items, notes


def _coerce_ui_actions(raw_actions: Any) -> list[dict[str, str]]:
    if not isinstance(raw_actions, list):
        return []
    result: list[dict[str, str]] = []
    for item in raw_actions:
        if isinstance(item, str) and item.strip():
            parts = re.split(r"[：:]", item.strip(), maxsplit=1)
            label = parts[0].strip()
            detail = parts[1].strip() if len(parts) > 1 else ""
            if label:
                result.append({"label": label, "detail": detail})
        elif isinstance(item, dict):
            label = str(
                item.get("label")
                or item.get("title")
                or item.get("text")
                or item.get("name")
                or item.get("选项")
                or ""
            ).strip()
            detail = str(
                item.get("detail")
                or item.get("description")
                or item.get("desc")
                or item.get("说明")
                or ""
            ).strip()
            if label:
                result.append({"label": label, "detail": detail})
    return result


def _coerce_ui_inputs(raw_inputs: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_inputs, list):
        return []
    used_keys: set[str] = set()
    result: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_inputs, start=1):
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or item.get("title") or "").strip()
        base_key = str(item.get("key") or item.get("id") or label or f"input_{idx}").strip()
        key = base_key
        suffix = 2
        while key in used_keys:
            key = f"{base_key}_{suffix}"
            suffix += 1
        used_keys.add(key)
        entry: dict[str, Any] = {
            "key": key,
            "label": label or key,
            "placeholder": str(item.get("placeholder") or "").strip(),
        }
        if item.get("default_value") is not None:
            entry["default_value"] = str(item.get("default_value"))
        result.append(entry)
    return result


def _coerce_ui_choice_groups(raw_groups: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_groups, list):
        return []
    used_keys: set[str] = set()
    result: list[dict[str, Any]] = []
    for g_idx, grp in enumerate(raw_groups, start=1):
        if not isinstance(grp, dict):
            continue
        title = str(grp.get("title") or grp.get("label") or f"选项组 {g_idx}").strip()
        raw_key = str(grp.get("key") or grp.get("id") or "").strip()
        if not raw_key:
            # Derive clean key from title, e.g. "一、出身" -> "出身"
            derived = re.sub(r"^[一二三四五六七八九十\d]+[、.．:：\s]+", "", title).strip()
            raw_key = derived or f"group_{g_idx}"
        key = raw_key
        suffix = 2
        while key in used_keys:
            key = f"{raw_key}_{suffix}"
            suffix += 1
        used_keys.add(key)

        raw_opts = grp.get("options") if isinstance(grp.get("options"), list) else []
        options: list[dict[str, str]] = []
        for o_idx, opt in enumerate(raw_opts, start=1):
            if isinstance(opt, str):
                label = opt.strip()
                if label:
                    options.append({"id": f"opt_{o_idx}", "label": label, "detail": ""})
            elif isinstance(opt, dict):
                label = str(opt.get("label") or opt.get("title") or opt.get("text") or "").strip()
                if not label:
                    continue
                opt_id = str(opt.get("id") or opt.get("key") or f"opt_{o_idx}").strip()
                detail = str(opt.get("detail") or opt.get("desc") or opt.get("description") or "").strip()
                options.append({"id": opt_id, "label": label, "detail": detail})
        if not options:
            continue
        result.append(
            {
                "key": key,
                "title": title,
                "description": str(grp.get("description") or grp.get("desc") or "").strip(),
                "options": options,
            }
        )
    return result


_REDUNDANT_FORM_SUBMIT_ACTION_RE = re.compile(
    r"^(?:[一二三四五六七八九十\d]+[、.．]\s*)?(?:确认设定|确认选择|确认开局|确认并开始|开始第一幕|进入第一幕)"
)


def parse_ui_block(raw_ui: str) -> dict[str, Any] | None:
    """Parse explicit `<<<UI_BLOCK>>>` JSON emitted by the LLM (tolerant of minor key/string quirks)."""
    if not raw_ui or not raw_ui.strip():
        return None
    cleaned = raw_ui.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    m = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if m:
        cleaned = m.group(0)
    cleaned = re.sub(r",\s*([}\]])", r"\1", cleaned)
    try:
        data = json.loads(cleaned)
        if not isinstance(data, dict):
            return None
        raw_actions = (
            data.get("actions")
            or data.get("options")
            or data.get("choices")
            or data.get("选项")
            or []
        )
        inputs = _coerce_ui_inputs(data.get("inputs"))
        choice_groups = _coerce_ui_choice_groups(data.get("choice_groups"))
        actions = _coerce_ui_actions(raw_actions)
        if inputs or choice_groups:
            actions = [
                a for a in actions if not _REDUNDANT_FORM_SUBMIT_ACTION_RE.match((a.get("label") or "").strip())
            ]
        return {
            "title": data.get("title") or None,
            "subtitle": data.get("subtitle") or None,
            "notice": data.get("notice") or None,
            "stats": data.get("stats") if isinstance(data.get("stats"), list) else [],
            "inputs": inputs,
            "choice_groups": choice_groups,
            "actions": actions,
        }
    except Exception:
        return None


def extract_fallback_ui_block(narrative: str) -> dict[str, Any] | None:
    """
    Heuristic parser for plain-text structured GM turns (such as `创角第一屏` or numbered choices)
    so even turns without `<<<UI_BLOCK>>>` render as clean interactive iOS cards.
    """
    if not narrative or len(narrative) < 20:
        return None

    lines = [ln.strip() for ln in narrative.splitlines() if ln.strip()]
    title: str | None = None
    notice: str | None = None
    stats: list[dict[str, str]] = []
    inputs: list[dict[str, str]] = []
    choice_groups: list[dict[str, Any]] = []
    actions: list[dict[str, str]] = []

    current_group: dict[str, Any] | None = None
    cn_opt_re = re.compile(r"^([一二三四五六七八九十\d]+)[、.．]\s*(.+)$")
    section_pipe_re = re.compile(r"^([^│|]{1,10})\s*[│|]\s*(.+)$")

    for line in lines:
        if re.match(r"^[─\-=_]{4,}$", line):
            continue
        if (line.startswith("◇") or line.startswith("◆")) and not title:
            title = line.strip("◇◆ ")
            continue
        if line.startswith("※") and not notice:
            notice = line.lstrip("※ ").strip()
            continue

        m_opt = cn_opt_re.match(line)
        if m_opt:
            opt_id = m_opt.group(1)
            body = m_opt.group(2).strip()
            # Split concise label vs detail on first Chinese period / colon
            parts = re.split(r"[。：:]", body, maxsplit=1)
            label = parts[0].strip()
            detail = parts[1].strip() if len(parts) > 1 else ""
            opt_obj = {"id": opt_id, "label": label, "detail": detail}
            if current_group is not None:
                current_group["options"].append(opt_obj)
            else:
                actions.append({"label": label, "detail": detail})
            continue

        m_sec = section_pipe_re.match(line)
        if m_sec:
            key = m_sec.group(1).strip()
            val = m_sec.group(2).strip()
            if key == "已定":
                for pair in re.split(r"[｜|│]", val):
                    p = pair.strip()
                    if " " in p:
                        k2, v2 = p.split(" ", 1)
                        stats.append({"label": k2.strip(), "value": v2.strip()})
                continue
            if key == "姓名":
                m_preset = re.search(r"[「“]([^」”]{1,12})[」”]", val)
                inputs.append(
                    {
                        "key": "姓名",
                        "label": "主角姓名",
                        "placeholder": val[:40],
                        "default_value": m_preset.group(1) if m_preset else "",
                    }
                )
                current_group = None
                continue
            if key in ("出身", "属性偏向", "落点", "武魂", "路线", "开局"):
                current_group = {
                    "key": key,
                    "title": key,
                    "description": val,
                    "options": [],
                }
                choice_groups.append(current_group)
                continue

        # Reset current group on narrative transition paragraph
        if current_group and current_group["options"] and len(line) > 25 and not m_opt:
            current_group = None

    # Keep only groups that actually parsed options
    valid_groups = [g for g in choice_groups if g["options"]]
    if not valid_groups and not actions and not inputs:
        return None

    return {
        "title": title,
        "subtitle": None,
        "notice": notice,
        "stats": stats[:6],
        "inputs": inputs,
        "choice_groups": valid_groups,
        "actions": actions,
    }
