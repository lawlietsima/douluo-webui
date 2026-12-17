from __future__ import annotations

import json
import re
from typing import Any

from .file_guard import FileGuard
from .index_slicer import IndexSlicer
from .providers.llm_adapter import LLMAdapter
from .schemas import ChatMessage, EpisodeSettings, EpisodeSummary, VolumeEntry
from .slot_manager import SlotManager

COMPACTION_SYSTEM_PROMPT = """
你是跑团档案结卷压缩员。请根据提供的本卷完整 IC 对话与当前档案，输出严格的 JSON 对象，不要附加任何 Markdown 说明或代码块以外的文字。
规则：
1. 事实与记忆分离：不要重复罗列数值或物品表；只提炼事件因果、未兑现承诺、伏笔线索、关系微妙变化与当前场景定格。
2. `volume_digest` 必须为 3–6 条凝练定稿句，将永久写入历史卷纲且不再重写。
3. 严禁泄露任何隐藏底牌。

输出严格符合以下 JSON Schema：
{
  "episode": 1,
  "turn_range": "T1-T20",
  "title": "本卷简短标题（6-14字）",
  "volume_digest": ["条目1", "条目2", "条目3"],
  "scene_end_snapshot": "当前场景结尾定格（1-2句）",
  "events": ["T3-T5：关键事件"],
  "open_promises": ["未兑现的约定或期限"],
  "clues_hooks": ["尚未揭晓的线索与伏笔"],
  "relationship_nuance": ["角色态度与称呼的细微变化"],
  "tone_anchor": "当前场景语气与节奏锚点"
}
""".strip()


def _extract_json_obj(raw: str) -> dict[str, Any]:
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    m = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if m:
        cleaned = m.group(0)
    cleaned = re.sub(r",\s*([}\]])", r"\1", cleaned)
    return json.loads(cleaned)


class EpisodeManager:
    """
    Implements Section 5 Episode Reset 6-step atomic compaction with 1x auto-repair retry,
    failure protection (never mutating active session on error), and immutable volumes.json append.
    """

    def __init__(self, guard: FileGuard, slots: SlotManager, slicer: IndexSlicer) -> None:
        self.guard = guard
        self.slots = slots
        self.slicer = slicer

    def check_turn_hint(self, episode_turn: int, settings: EpisodeSettings, suggest_handoff: bool = False) -> str:
        if episode_turn >= settings.hard_turn_limit:
            return "hard_limit"
        if episode_turn >= settings.soft_turn_limit or suggest_handoff:
            return "soft_limit"
        return "none"

    async def generate_compaction_draft(
        self,
        llm: LLMAdapter,
    ) -> EpisodeSummary:
        """
        Step 2 of Episode Reset: calls LLM (or compaction_llm) to generate EpisodeSummary draft.
        Retries once with validation error feedback if JSON is malformed.
        If it still fails, raises RuntimeError without touching active session or files.
        """
        active = self.slots.get_active()
        msgs = self.slots.read_session_messages(active.branch_id, active.session_id)
        ic_msgs = [
            m for m in msgs
            if m.role in ("user", "assistant") and m.channel == "ic" and not m.ephemeral
        ]
        if not ic_msgs:
            return EpisodeSummary(
                episode=active.episode,
                turn_range=f"T{active.total_turn}-T{active.total_turn}",
                title=f"第{active.episode}卷结卷",
                volume_digest=["本卷尚无对话记录。"],
                scene_end_snapshot="",
            )

        start_t = ic_msgs[0].turn or max(1, active.total_turn - len(ic_msgs) + 1)
        end_t = ic_msgs[-1].turn or active.total_turn
        turn_range = f"T{start_t}-T{end_t}"

        transcript = "\n".join(
            f"[{'玩家' if m.role == 'user' else 'GM'} T{m.turn}] {m.content}"
            for m in ic_msgs
        )
        save_md = self.guard.read_text("跑团存档.md", allow_missing=True)

        prompt_messages = [
            {"role": "system", "content": COMPACTION_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"当前卷号：第 {active.episode} 卷（回合区间 {turn_range}）\n\n"
                    f"【当前存档】\n{save_md[:2000]}\n\n"
                    f"【本卷 IC 对话记录】\n{transcript}"
                ),
            },
        ]

        raw_out, _usage = await llm.complete_json(prompt_messages, use_compaction=True)
        try:
            parsed = _extract_json_obj(raw_out)
            parsed["episode"] = active.episode
            parsed.setdefault("turn_range", turn_range)
            return EpisodeSummary.model_validate(parsed)
        except Exception as first_err:
            # 1x automatic repair retry with error feedback
            repair_messages = [
                *prompt_messages,
                {"role": "assistant", "content": raw_out},
                {
                    "role": "user",
                    "content": f"上一次输出的 JSON 校验失败：{first_err}。请仅输出修正后的合法 JSON 对象。",
                },
            ]
            raw_retry, _usage2 = await llm.complete_json(repair_messages, use_compaction=True)
            try:
                parsed2 = _extract_json_obj(raw_retry)
                parsed2["episode"] = active.episode
                parsed2.setdefault("turn_range", turn_range)
                return EpisodeSummary.model_validate(parsed2)
            except Exception as second_err:
                raise RuntimeError(
                    f"结卷压缩失败（JSON 校验重试仍未通过：{second_err}），当前会话与存档已完整保留。"
                ) from second_err

    def commit_episode_reset(
        self,
        summary: EpisodeSummary,
        settings: EpisodeSettings,
    ) -> dict[str, Any]:
        """
        Steps 3-6 of Episode Reset:
        - Append immutable `VolumeEntry` to `volumes.json` (never rewriting older volumes).
        - Extract last `tail_turns` IC exchanges as continuity tail.
        - Create isolated `auto_ep{nn}` slot snapshot.
        - Rebuild index via `跑团索引.py`.
        - Open clean `ep_{nn+1}.jsonl` session & advance `active.json`.
        """
        active = self.slots.get_active()
        branch_id = active.branch_id
        current_ep = active.episode

        msgs = self.slots.read_session_messages(branch_id, active.session_id)
        ic_msgs = [
            m for m in msgs
            if m.role in ("user", "assistant") and m.channel == "ic" and not m.ephemeral
        ]
        tail_count = max(2, settings.tail_turns * 2)
        tail_msgs = ic_msgs[-tail_count:] if ic_msgs else []

        # Append immutable volume digest (never overwrite prior volumes)
        volumes = self.slots.get_volumes(branch_id)
        if not any(v.episode == current_ep for v in volumes):
            volumes.append(
                VolumeEntry(
                    episode=current_ep,
                    turn_range=summary.turn_range or f"T1-T{active.total_turn}",
                    title=summary.title or f"第{current_ep}卷",
                    digest=summary.volume_digest[:6],
                )
            )
            self.slots.save_volumes(branch_id, volumes)

        # Update current handoff package
        self.slots.save_handoff(branch_id, summary, tail_msgs)

        # Save isolated auto_ep{nn} snapshot
        slot_id = f"auto_ep{current_ep:02d}"
        slot_meta = self.slots.create_slot_snapshot(
            slot_id=slot_id,
            slot_type="auto_episode",
            label=f"第{current_ep}卷结卷 · {summary.title}",
            ep_summary_override=summary,
            tail_override=tail_msgs,
        )

        # Clear single-episode undo snapshots and open next episode
        self.slots.clear_undo_snapshots(branch_id)
        next_ep = current_ep + 1
        next_session_id = f"ep_{next_ep:02d}"
        self.slots.write_session_messages(branch_id, next_session_id, [])

        active.episode = next_ep
        active.session_id = next_session_id
        active.episode_turn = 0
        active.archive_hashes = self.guard.snapshot_archive_hashes()
        self.slots.save_active(active)

        idx_ok, idx_msg = self.slicer.rebuild_index()
        return {
            "archived_slot": slot_meta.model_dump(),
            "new_active": active.model_dump(),
            "volumes_count": len(volumes),
            "suggest_volume_merge": len(volumes) >= settings.summary_max_volumes,
            "index_ok": idx_ok,
            "index_message": idx_msg,
        }
