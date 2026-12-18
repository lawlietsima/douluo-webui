from __future__ import annotations

import json
import re
from typing import Any

from .file_guard import FileGuard
from .schemas import ChatMessage, EpisodeSummary, InventoryItem, VolumeEntry

STATE_PATCH_PROTOCOL = """
[系统输出协议 - 严格遵守]
1. 禁止替玩家决定关键行动与内心独白，保持分步停等节奏，给玩家留出回应空间。
2. 正文叙事保持纯净沉浸：**严禁在正文中打印「◇ 状态卡 ◇ / 角色面板 / 指令：面板 | 局势...」等大段属性列表**（左侧原生面板与快捷栏会自动展示）；如需更新主角姓名、魂力、武魂、气血、精神力、属性、金魂币或在场人物，一律写入末尾 `<<<STATE_PATCH>>>` 的 `pc_updates` 与 `present_add`（`pc_updates` 的键名一律使用简洁中文，如 `姓名`、`武魂`、`魂力`、`魂环`、`出身`、`属性偏向`、`金钱`、`状态`，严禁使用 `name`、`age` 等英文键）。
3. **场景时间地点强制 JSON 协议（严禁纯文本手写首行）**：
   - 每个剧情回合最开头（首轮创角表单除外），必须先单独输出一行 `<<<SCENE_HEADER>>>...<<<END_SCENE_HEADER>>>` 包裹严格 JSON 对象，**禁止再在正文首行纯文本写「巳时（09:00–11:00）·法斯诺行省，诺丁城外三里官道」或 `◇ 时间 · 地点 ◇`**：
<<<SCENE_HEADER>>>{"time": "巳时", "clock": "09:00–11:00", "region": "法斯诺行省", "location": "诺丁城外三里官道", "ambient": "烈日燥热 · 狼嚎渐近"}<<<END_SCENE_HEADER>>>
   - 字段说明：`time`（时辰或时段）、`clock`（具体时刻范围，可为空）、`region`（行省或大区域，可为空）、`location`（具体地点，必填）、`ambient`（4-12字天气/氛围短注，可为空）。
4. **人物对白强制 JSON 协议（严禁与旁白引号混写）**：
   - 正文旁白段落只写环境、动作、神态与心理描写，**严禁在普通旁白段落中夹杂人物直接开口说话的引号对白**（不要写成 `“……”某人说，“……”`）。
   - 凡有人物开口说话（含伴生器灵/魂兽的心声传音），必须单独成段并用 `<<<DIALOGUE>>>...<<<END_DIALOGUE>>>` 包裹严格 JSON 对象输出，包含人名、对话内容与语境中的情绪：
<<<DIALOGUE>>>{"speaker": "人物姓名", "text": "完整对话内容（不含外层引号）", "emotion": "语境中的情绪与语气（2-8字，如：平静沉稳、冷漠敷衍、理直气壮带挑衅、装委屈拖长音）"}<<<END_DIALOGUE>>>
   - 字段硬要求：
     - `speaker`：已知姓名写标准姓名（如 `"唐三"`、`"小舞"`、`"青木"`）；尚未揭示姓名或龙套写简明称谓（如 `"红裙小姑娘"`、`"差役"`、`"摊主"`），**严禁写 `"他"`、`"她"`、`"角色"` 等代词**。
     - `text`：该次开口的完整连续台词，不要在外层再套 `「」` 或 `“”`；若说话中间穿插动作神态，请将动作写在前后旁白段中，或拆成前后两条 `<<<DIALOGUE>>>` 块。
     - `emotion`：必填，精准概括该句在当前语境中的情绪与说话语气。
   - 多人交替或连续开口时，按出场顺序逐条输出多个 `<<<DIALOGUE>>>...<<<END_DIALOGUE>>>` 块。
5. **每轮必出选项卡片协议（IC 回合严禁省略 `<<<UI_BLOCK>>>`）**：
   - 无论本轮是战斗、探索、日常对话还是过渡场景，**每一轮 IC 回复在正文结束后都必须追加 `<<<UI_BLOCK>>>...<<<END_UI_BLOCK>>>` 固定 JSON 块**，前端会将其渲染为原生交互选项卡片（不要在正文末尾重复罗列同样的编号选项）：
<<<UI_BLOCK>>>
{
  "title": "场景或阶段标题（如：诺丁城外官道 · 第一幕，可为null）",
  "subtitle": "一句话局势副标题（可为null）",
  "notice": "简短局势提示或时限提醒（可为null）",
  "stats": [],
  "inputs": [],
  "choice_groups": [],
  "actions": [
    {"label": "一、具体行动或话头标题", "detail": "12-24字简明说明"},
    {"label": "二、具体行动或话头标题", "detail": "12-24字简明说明"},
    {"label": "三、具体行动或话头标题", "detail": "12-24字简明说明"}
  ]
}
<<<END_UI_BLOCK>>>
   - **硬性约定（必须全部满足）**：
     - ① 仅首轮创角表单可使用 `stats` 展示预设不可改信息、`inputs`/`choice_groups` 收集创角项（每组 `choice_groups` 必须带**唯一非空 `key`**，如 `"出身"`、`"属性偏向"`、`"落点"`，且此时 `actions` 必须留空 `[]`）；**日常剧情回合的 `stats`、`inputs`、`choice_groups` 必须留空 `[]`，严禁重复输出姓名/武魂/出身/魂力**。
     - ② **日常剧情回合的 `actions` 必须固定输出 3 条具体行动或对话选项**（分别以 `一、`、`二、`、`三、` 开头，贴合当前场面的动作、追问、试探或转场，绝不允许省略 `<<<UI_BLOCK>>>` 或让 `actions` 为空 `[]`）。
     - ③ **不要输出「四、自由」**，前端已固定内置第 4 项自由输入框供玩家直接输入自定义行动或指令。
     - ④ 仅 OOC 场外讨论可省略 `<<<UI_BLOCK>>>`。
6. 当玩家发起使用、装备、丢弃、转交或销毁背包物品的行动时，结合剧情判定是否成功；若物品确实从身上移除，必须在末尾 `<<<STATE_PATCH>>>` 的 `items_removed` 中写入与「当前随身背包」完全一致的物品名及移除数量（如 `[{"name": "物品名", "quantity": 1}]`，单件也可简写 `"物品名"`）。
7. 在最末尾必须追加如下固定分隔符包裹的精简 JSON 状态补丁（玩家界面会自动隐藏该块，请勿在正文中提及）：
<<<STATE_PATCH>>>
{
  "turn_advance": 1,
  "location": "当前地点（未变化可为null）",
  "time_label": "当前时间（未变化可为null）",
  "present_add": [],
  "present_remove": [],
  "pc_updates": {},
  "items_added": [],
  "items_removed": [],
  "quest_updates": [],
  "outfit_changes": {},
  "suggest_handoff": false,
  "media_intent": null
}
<<<END_STATE_PATCH>>>
""".strip()


def dehydrate_markdown(text: str) -> str:
    """Lossless in-memory Markdown dehydration: strips HTML comments, decorative rules, and extra padding."""
    if not text:
        return ""
    # Remove HTML comments
    out = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    lines: list[str] = []
    for line in out.splitlines():
        s = line.strip()
        if not s:
            continue
        # Skip purely decorative horizontal rules
        if re.match(r"^[-*_]{3,}$", s):
            continue
        # Skip markdown table alignment rows
        if re.match(r"^\|?[\s:\-|]+\|?$", s) and "|" in s:
            continue
        # Compress table cell padding
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            s = " | ".join(cells)
        else:
            s = re.sub(r"[ \t]{2,}", " ", s)
        lines.append(s)
    return "\n".join(lines)


def estimate_tokens(text: str) -> int:
    """Fast heuristic token estimator for mixed CJK/ASCII text."""
    if not text:
        return 0
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    other = len(text) - cjk
    return max(1, int(cjk * 1.15 + other / 3.8))


def format_message_for_llm_history(msg: ChatMessage) -> str:
    """
    Serialize assistant messages with structured scene header, dialogue segments, and UI block
    back into `<<<SCENE_HEADER>>>`, `<<<DIALOGUE>>>`, and `<<<UI_BLOCK>>>` JSON blocks for LLM
    history so multi-turn outputs stay strictly compliant with all JSON protocols and keep
    Layer 2 prefix-cache deterministic.
    """
    if msg.role != "assistant":
        return msg.content

    parts: list[str] = []
    if msg.scene_header and (msg.scene_header.time or msg.scene_header.location):
        sh_payload = json.dumps(msg.scene_header.model_dump(), ensure_ascii=False)
        parts.append(f"<<<SCENE_HEADER>>>{sh_payload}<<<END_SCENE_HEADER>>>")

    if msg.segments and any(s.type == "dialogue" for s in msg.segments):
        for seg in msg.segments:
            if seg.type == "dialogue":
                payload = json.dumps(
                    {
                        "speaker": seg.speaker or "未知人物",
                        "text": seg.text,
                        "emotion": seg.emotion or "平静",
                    },
                    ensure_ascii=False,
                )
                parts.append(f"<<<DIALOGUE>>>{payload}<<<END_DIALOGUE>>>")
            elif seg.text.strip():
                parts.append(seg.text.strip())
    elif msg.content.strip():
        parts.append(msg.content.strip())

    if msg.ui_block and isinstance(msg.ui_block, dict):
        ui_payload = json.dumps(msg.ui_block, ensure_ascii=False)
        parts.append(f"<<<UI_BLOCK>>>{ui_payload}<<<END_UI_BLOCK>>>")

    return "\n\n".join(parts) if parts else msg.content


class ContextBuilder:
    """
    Prefix-cache-friendly Layer 0-4 prompt builder (Section 5.3 & 5.4).
    Strictly reads `_主线底牌.md` only via `guard.read_secret_for_llm()`.
    """

    def __init__(self, guard: FileGuard) -> None:
        self.guard = guard

    def build_messages(
        self,
        *,
        slice_blocks: list[dict[str, str]],
        volumes: list[VolumeEntry],
        handoff_summary: EpisodeSummary | None,
        tail_messages: list[ChatMessage],
        episode_messages: list[ChatMessage],
        inventory: list[InventoryItem],
        user_content: str,
        user_channel: str = "ic",
        recalled_snippets: list[str] | None = None,
        outfit_summary: str = "",
        is_opening: bool = False,
    ) -> tuple[list[dict[str, str]], dict[str, int]]:
        messages: list[dict[str, str]] = []

        # ------------------------------------------------------------------
        # Layer 0: Constant Prefix (Opening Card + Rules + Isolated Secret + Patch Protocol)
        # ------------------------------------------------------------------
        opening_card_text = dehydrate_markdown(
            self.guard.read_text("_开工_跑团_文字版.md", allow_missing=True)
        )
        rules_text = dehydrate_markdown(self.guard.read_text("_跑团规则.md", allow_missing=True))
        secret_text = dehydrate_markdown(self.guard.read_secret_for_llm())

        layer0_parts = []
        if opening_card_text:
            layer0_parts.append(f"## 跑团开工卡（_开工_跑团_文字版.md）\n{opening_card_text}")
        if rules_text:
            layer0_parts.append(f"## 跑团写作硬规则（_跑团规则.md）\n{rules_text}")
        if secret_text:
            layer0_parts.append(f"## 隐藏主线底牌（绝对保密，仅作 GM 推演依据）\n{secret_text}")
        layer0_parts.append(STATE_PATCH_PROTOCOL)
        layer0 = "\n\n".join(layer0_parts)
        messages.append({"role": "system", "content": layer0})

        # ------------------------------------------------------------------
        # Layer 1: Deterministically Sorted Canonical Slices (01-04)
        # ------------------------------------------------------------------
        layer1 = ""
        if slice_blocks:
            rendered = [f"### [{b['label']}]\n{dehydrate_markdown(b['content'])}" for b in slice_blocks]
            layer1 = "## 按需加载设定切片\n" + "\n\n".join(rendered)
            messages.append({"role": "system", "content": layer1})

        # ------------------------------------------------------------------
        # Layer 2: Volumes Digest + Previous Episode Handoff + Tail + Current Episode IC
        # ------------------------------------------------------------------
        layer2_parts: list[str] = []
        if volumes:
            vol_lines = []
            for v in volumes:
                digest_str = "；".join(v.digest)
                vol_lines.append(f"- 第{v.episode}卷（{v.turn_range} · {v.title}）：{digest_str}")
            layer2_parts.append("## 历史卷纲总表\n" + "\n".join(vol_lines))

        if handoff_summary and handoff_summary.episode > 0:
            hs_lines = [
                f"上卷：第{handoff_summary.episode}卷（{handoff_summary.turn_range}）{handoff_summary.title}",
            ]
            if handoff_summary.scene_end_snapshot:
                hs_lines.append(f"结尾定格：{handoff_summary.scene_end_snapshot}")
            if handoff_summary.events:
                hs_lines.append("关键事件：" + "；".join(handoff_summary.events))
            if handoff_summary.open_promises:
                hs_lines.append("未兑现承诺：" + "；".join(handoff_summary.open_promises))
            if handoff_summary.clues_hooks:
                hs_lines.append("伏笔线索：" + "；".join(handoff_summary.clues_hooks))
            if handoff_summary.relationship_nuance:
                hs_lines.append("关系变化：" + "；".join(handoff_summary.relationship_nuance))
            if handoff_summary.tone_anchor:
                hs_lines.append(f"语气锚点：{handoff_summary.tone_anchor}")
            layer2_parts.append("## 上一卷交接纪要\n" + "\n".join(hs_lines))

        if layer2_parts:
            messages.append({"role": "system", "content": "\n\n".join(layer2_parts)})

        # Tail messages from previous episode (raw IC continuity)
        for tm in tail_messages:
            if tm.role in ("user", "assistant") and tm.channel == "ic" and not tm.ephemeral:
                messages.append({"role": tm.role, "content": format_message_for_llm_history(tm)})

        # Current episode append-only IC history (skip ephemeral OOC & collapse system notices)
        for msg in episode_messages:
            if msg.ephemeral or msg.channel in ("ooc", "command"):
                continue
            if msg.role == "system":
                continue
            if msg.role in ("user", "assistant"):
                messages.append({"role": msg.role, "content": format_message_for_llm_history(msg)})

        # ------------------------------------------------------------------
        # Layer 3: Dehydrated Dynamic Tail (Save + Quests + Inventory + Outfit + Recall)
        # ------------------------------------------------------------------
        inv_lines = [
            f"- {it.name} x{it.quantity} [{it.category}]{' (已装备)' if it.equipped else ''}：{it.summary}"
            for it in inventory
        ]
        layer3_parts = []
        if not is_opening:
            save_raw = dehydrate_markdown(self.guard.read_text("跑团存档.md", allow_missing=True))
            quest_raw = dehydrate_markdown(self.guard.read_text("支线台账.md", allow_missing=True))
            if save_raw:
                layer3_parts.append(f"## 当前存档状态\n{save_raw}")
            if quest_raw:
                layer3_parts.append(f"## 当前支线台账\n{quest_raw}")
        layer3_parts.append(
            "## 当前随身背包\n" + ("\n".join(inv_lines) if inv_lines else "- （空）")
        )
        if outfit_summary:
            layer3_parts.append(f"## 当前穿搭摘要\n{outfit_summary}")
        if recalled_snippets:
            layer3_parts.append(
                "## 本轮附带召回的往卷原文\n" + "\n---\n".join(recalled_snippets)
            )
        if is_opening:
            layer3_parts.append(
                "## 全新开局引导规则（必须严格执行）\n"
                "当前为全新开局（系统已为你读取 `_开工_跑团_文字版.md`、`_跑团规则.md`、`_主线底牌.md` 以及 `01_主控与世界观.txt` 中的「十六、开局流程」等相关章节；不读旧档，存档与支线台账待玩家说存档时再建）。\n"
                "1. 你必须严格依据 `01_主控与世界观.txt` 的「十六、开局流程」与 `_跑团规则.md` 主持创角，不得编造脱离设定集的选项。\n"
                "2. **首轮创角严禁在正文输出大段创角台文字、开工自报长文或选项列表**——请将正文完全留空，跳过 `<<<SCENE_HEADER>>>` 与 `<<<DIALOGUE>>>`，直接从 `<<<UI_BLOCK>>>` 开始输出，把主角姓名输入框（`inputs`）、预设武魂/伴生信息（`stats`）以及出身、属性偏向、落点（`choice_groups`）全部一次性放入 `<<<UI_BLOCK>>>`。\n"
                "3. **`<<<UI_BLOCK>>>` 创角表单 JSON 硬性结构约束**：\n"
                "   - `inputs` 每项必须包含唯一中文 `key`、`label`、`placeholder`、`default_value`（如 `{\"key\": \"姓名\", \"label\": \"主角姓名\", \"placeholder\": \"输入姓名\", \"default_value\": \"青木\"}`）。\n"
                "   - **`choice_groups` 的每一个问题分组都必须显式包含唯一非空 `key` 字段**（如 `\"出身\"`、`\"属性偏向\"`、`\"落点\"`），严禁省略 `key` 或让多组共用同一个 `key`，否则前端会把多组选项合并成同一组单选！每个选项必须包含 `id`、`label`、`detail`。\n"
                "   - **`actions` 必须留空 `[]`**！前端表单底部已自带「填入输入框」与「确认选择并发送」提交栏，严禁在 `actions` 中再放「确认设定/开始第一幕」按钮。\n"
                "   - 结构示例：\n"
                "     ```json\n"
                "     {\n"
                "       \"title\": \"创角 · 斗罗大陆\",\n"
                "       \"subtitle\": \"简短副标题\",\n"
                "       \"notice\": \"一句话提示\",\n"
                "       \"stats\": [{\"label\": \"武魂\", \"value\": \"...\"}],\n"
                "       \"inputs\": [{\"key\": \"姓名\", \"label\": \"主角姓名\", \"placeholder\": \"青木\", \"default_value\": \"青木\"}],\n"
                "       \"choice_groups\": [\n"
                "         {\"key\": \"出身\", \"title\": \"一、出身\", \"description\": \"18字以内说明\", \"options\": [{\"id\": \"a\", \"label\": \"甲、...\", \"detail\": \"16-24字利弊\"}]},\n"
                "         {\"key\": \"属性偏向\", \"title\": \"二、属性偏向\", \"description\": \"18字以内说明\", \"options\": [{\"id\": \"a\", \"label\": \"甲、...\", \"detail\": \"16-24字利弊\"}]},\n"
                "         {\"key\": \"落点\", \"title\": \"三、落点\", \"description\": \"18字以内说明\", \"options\": [{\"id\": \"a\", \"label\": \"甲、...\", \"detail\": \"16-24字利弊\"}]}\n"
                "       ],\n"
                "       \"actions\": []\n"
                "     }\n"
                "     ```\n"
                "4. 为了在对话框一屏内完整展示，`notice` 控制在 1 句以内，每个 `choice_groups` 的 `description` 不超过 18 字，每个选项的 `detail` 精炼在 16–24 字以内，清晰点出核心利弊即可。\n"
                "5. 严禁替玩家决定角色信息，也严禁提前开演第一幕剧情。\n"
                "6. 本轮 `<<<STATE_PATCH>>>` 中 `turn_advance` 填 `0`；待玩家确认姓名与开局选项后，再写入 `pc_updates` 与 `location` 正式开演第一幕。"
            )
        elif user_channel == "ic":
            layer3_parts.append(
                "## 本轮 IC 输出必检清单（缺一不可）\n"
                "1. 开头必须先输出 `<<<SCENE_HEADER>>>{...}<<<END_SCENE_HEADER>>>`（禁止首行纯文本写时间地点）。\n"
                "2. 凡人物开口说话，必须单独输出 `<<<DIALOGUE>>>{\"speaker\":\"...\",\"text\":\"...\",\"emotion\":\"...\"}<<<END_DIALOGUE>>>`。\n"
                "3. **正文结束后必须输出 `<<<UI_BLOCK>>>...<<<END_UI_BLOCK>>>`，且 `actions` 必须包含 3 条紧贴当前局势的具体行动/话头选项（一、二、三）**；严禁省略 `<<<UI_BLOCK>>>` 或留空 `actions`（`stats` 留空 `[]`，不要输出「四、自由」）。\n"
                "4. 最末尾必须输出 `<<<STATE_PATCH>>>...<<<END_STATE_PATCH>>>`（`pc_updates` 仅用中文键名）。"
            )
        layer3 = "\n\n".join(layer3_parts)
        messages.append({"role": "system", "content": layer3})

        # ------------------------------------------------------------------
        # Layer 4: Current Turn Input
        # ------------------------------------------------------------------
        prefix = "[OOC 场外指令，仅本轮生效] " if user_channel == "ooc" else ""
        messages.append({"role": "user", "content": f"{prefix}{user_content}"})

        # Token estimates (never exposing secret text)
        prefix_est = estimate_tokens(layer0) + estimate_tokens(layer1)
        history_est = sum(estimate_tokens(m["content"]) for m in messages[2:-2])
        tail_est = estimate_tokens(layer3) + estimate_tokens(user_content)
        estimates = {
            "total_estimated_tokens": prefix_est + history_est + tail_est,
            "stable_prefix_tokens": prefix_est + history_est,
            "dynamic_tail_tokens": tail_est,
        }
        return messages, estimates
