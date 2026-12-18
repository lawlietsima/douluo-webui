from __future__ import annotations

import io
import json
import re
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

from .archive_parser import ArchiveParser
from .file_guard import FileGuard, ForbiddenPathError, SECRET_REL_PATH
from .index_slicer import IndexSlicer
from .schemas import (
    ActiveState,
    BranchMeta,
    ChatMessage,
    EpisodeSummary,
    InventoryItem,
    SlotMeta,
    VolumeEntry,
)


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


FRESH_SAVE_MD = (
    "# 跑团存档\n\n"
    "- 当前回合：0\n"
    "- 当前地点：待开局选定\n"
    "- 当前时间：开局前\n"
    "- 在场人物：无\n\n"
    "## 主角面板\n"
    "- 姓名：未命名\n"
    "- 状态：待创建\n"
)
FRESH_QUESTS_MD = "# 支线台账\n\n## 进行中\n- （暂无）\n"


class SlotManager:
    """
    Manages `_webui_data/` branches, active state, sessions, inventory, volumes,
    handoff summaries, isolated save slots, `auto_before_load`, forking, and sanitized zip export/import.
    """

    def __init__(self, guard: FileGuard) -> None:
        self.guard = guard
        self.parser = ArchiveParser(guard)
        self.slicer = IndexSlicer(guard)
        self._ensure_initialized()

    def _webui_rel(self, *parts: str) -> str:
        return "/".join(("_webui_data", *parts))

    def _branch_rel(self, branch_id: str, *parts: str) -> str:
        return "/".join(("_webui_data", "branches", branch_id, *parts))

    def _read_json(self, rel: str, default: Any) -> Any:
        raw = self.guard.read_text(rel, allow_missing=True)
        if not raw.strip():
            return default
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return default

    def _write_json(self, rel: str, data: Any) -> None:
        text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        self.guard.write_text_atomic(rel, text)

    def _ensure_initialized(self) -> None:
        if not self.guard.root.exists():
            return
        active_rel = self._webui_rel("active.json")
        if not (self.guard.root / active_rel).exists():
            hashes = self.guard.snapshot_archive_hashes()
            parsed = self.parser.parse_save_file()
            active = ActiveState(
                branch_id="main",
                episode=1,
                session_id="ep_01",
                total_turn=parsed.get("turn", 0),
                episode_turn=0,
                archive_hashes=hashes,
            )
            self._write_json(active_rel, active.model_dump())

        main_meta_rel = self._branch_rel("main", "branch_meta.json")
        if not (self.guard.root / main_meta_rel).exists():
            meta = BranchMeta(branch_id="main", name="主线")
            self._write_json(main_meta_rel, meta.model_dump())
            self._write_json(self._branch_rel("main", "volumes.json"), [])
            self._write_json(self._branch_rel("main", "inventory.json"), [])
            self._write_json(
                self._branch_rel("main", "current_handoff.json"),
                {"ep_summary": None, "tail_messages": []},
            )
            self.guard.write_text_atomic(self._branch_rel("main", "sessions", "ep_01.jsonl"), "")
            self.sync_branch_workspace("main")

    # ------------------------------------------------------------------
    # Per-Branch Workspace Snapshot (`跑团存档.md` & `支线台账.md`)
    # ------------------------------------------------------------------

    def sync_branch_workspace(self, branch_id: str) -> None:
        """Persist current root archive files into the branch's isolated workspace copy."""
        save_md = self.guard.read_text("跑团存档.md", allow_missing=True)
        quest_md = self.guard.read_text("支线台账.md", allow_missing=True)
        self.guard.write_text_atomic(self._branch_rel(branch_id, "workspace", "跑团存档.md"), save_md)
        self.guard.write_text_atomic(self._branch_rel(branch_id, "workspace", "支线台账.md"), quest_md)

    def _resolve_branch_workspace_files(self, branch_id: str) -> tuple[str, str]:
        """
        Resolve `(跑团存档.md, 支线台账.md)` for `branch_id`.
        Priority:
        1. Dedicated branch `workspace/` snapshot.
        2. Legacy fallback: `slots/auto_before_load/` (auto-created before new-game / fork).
        3. Legacy fallback: latest saved slot in `slots/`.
        4. Legacy fallback: most recent `undo_snapshots/` entry.
        5. Clean Turn-0 fresh template (never leak another branch's root save).
        """
        ws_save_rel = self._branch_rel(branch_id, "workspace", "跑团存档.md")
        ws_quest_rel = self._branch_rel(branch_id, "workspace", "支线台账.md")
        if (self.guard.root / ws_save_rel).exists():
            save_md = self.guard.read_text(ws_save_rel, allow_missing=True)
            quest_md = (
                self.guard.read_text(ws_quest_rel, allow_missing=True)
                if (self.guard.root / ws_quest_rel).exists()
                else FRESH_QUESTS_MD
            )
            return save_md, quest_md

        # Legacy fallback 1: auto_before_load slot
        abl_save_rel = self._branch_rel(branch_id, "slots", "auto_before_load", "跑团存档.md")
        if (self.guard.root / abl_save_rel).exists():
            abl_quest_rel = self._branch_rel(branch_id, "slots", "auto_before_load", "支线台账.md")
            save_md = self.guard.read_text(abl_save_rel, allow_missing=True)
            quest_md = (
                self.guard.read_text(abl_quest_rel, allow_missing=True)
                if (self.guard.root / abl_quest_rel).exists()
                else FRESH_QUESTS_MD
            )
            return save_md, quest_md

        # Legacy fallback 2: newest slot in branch
        for slot in self.list_slots(branch_id):
            s_save_rel = self._branch_rel(branch_id, "slots", slot.slot_id, "跑团存档.md")
            if (self.guard.root / s_save_rel).exists():
                s_quest_rel = self._branch_rel(branch_id, "slots", slot.slot_id, "支线台账.md")
                save_md = self.guard.read_text(s_save_rel, allow_missing=True)
                quest_md = (
                    self.guard.read_text(s_quest_rel, allow_missing=True)
                    if (self.guard.root / s_quest_rel).exists()
                    else FRESH_QUESTS_MD
                )
                return save_md, quest_md

        # Legacy fallback 3: newest undo snapshot
        undo_dir = self.guard.root / "_webui_data" / "branches" / branch_id / "undo_snapshots"
        if undo_dir.exists():
            candidates = [p for p in undo_dir.iterdir() if p.is_dir() and (p / "跑团存档.md").exists()]
            candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            if candidates:
                latest = candidates[0].name
                u_save_rel = self._branch_rel(branch_id, "undo_snapshots", latest, "跑团存档.md")
                u_quest_rel = self._branch_rel(branch_id, "undo_snapshots", latest, "支线台账.md")
                save_md = self.guard.read_text(u_save_rel, allow_missing=True)
                quest_md = (
                    self.guard.read_text(u_quest_rel, allow_missing=True)
                    if (self.guard.root / u_quest_rel).exists()
                    else FRESH_QUESTS_MD
                )
                return save_md, quest_md

        return FRESH_SAVE_MD, FRESH_QUESTS_MD

    # ------------------------------------------------------------------
    # Active State, Branch, Volumes, Inventory, Handoff, Sessions
    # ------------------------------------------------------------------

    def get_active(self) -> ActiveState:
        data = self._read_json(self._webui_rel("active.json"), {})
        return ActiveState(**data) if data else ActiveState()

    def save_active(self, active: ActiveState) -> None:
        active.updated_at = _now_iso()
        self._write_json(self._webui_rel("active.json"), active.model_dump())

    def list_branches(self) -> list[BranchMeta]:
        b_root = self.guard.root / "_webui_data" / "branches"
        if not b_root.exists():
            return []
        result: list[BranchMeta] = []
        for child in sorted(b_root.iterdir()):
            if child.is_dir():
                data = self._read_json(self._branch_rel(child.name, "branch_meta.json"), None)
                if data:
                    result.append(BranchMeta(**data))
        return result

    def get_volumes(self, branch_id: str) -> list[VolumeEntry]:
        raw = self._read_json(self._branch_rel(branch_id, "volumes.json"), [])
        return [VolumeEntry(**v) for v in raw]

    def save_volumes(self, branch_id: str, volumes: list[VolumeEntry]) -> None:
        self._write_json(
            self._branch_rel(branch_id, "volumes.json"),
            [v.model_dump() for v in volumes],
        )

    def get_inventory(self, branch_id: str) -> list[InventoryItem]:
        raw = self._read_json(self._branch_rel(branch_id, "inventory.json"), [])
        return [InventoryItem(**it) for it in raw]

    def save_inventory(self, branch_id: str, items: list[InventoryItem]) -> None:
        self._write_json(
            self._branch_rel(branch_id, "inventory.json"),
            [it.model_dump() for it in items],
        )

    def get_handoff(self, branch_id: str) -> tuple[EpisodeSummary | None, list[ChatMessage]]:
        data = self._read_json(self._branch_rel(branch_id, "current_handoff.json"), {})
        ep_s = EpisodeSummary(**data["ep_summary"]) if data.get("ep_summary") else None
        tails = [ChatMessage(**m) for m in data.get("tail_messages", [])]
        return ep_s, tails

    def save_handoff(
        self,
        branch_id: str,
        ep_summary: EpisodeSummary | None,
        tail_messages: list[ChatMessage],
    ) -> None:
        self._write_json(
            self._branch_rel(branch_id, "current_handoff.json"),
            {
                "ep_summary": ep_summary.model_dump() if ep_summary else None,
                "tail_messages": [m.model_dump() for m in tail_messages],
            },
        )

    def read_session_messages(self, branch_id: str, session_id: str) -> list[ChatMessage]:
        rel = self._branch_rel(branch_id, "sessions", f"{session_id}.jsonl")
        raw = self.guard.read_text(rel, allow_missing=True)
        msgs: list[ChatMessage] = []
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                msgs.append(ChatMessage(**json.loads(line)))
            except Exception:
                continue
        return msgs

    def write_session_messages(self, branch_id: str, session_id: str, messages: list[ChatMessage]) -> None:
        rel = self._branch_rel(branch_id, "sessions", f"{session_id}.jsonl")
        content = "\n".join(json.dumps(m.model_dump(), ensure_ascii=False) for m in messages)
        if content:
            content += "\n"
        self.guard.write_text_atomic(rel, content)

    def append_session_message(self, branch_id: str, session_id: str, message: ChatMessage) -> None:
        msgs = self.read_session_messages(branch_id, session_id)
        msgs.append(message)
        self.write_session_messages(branch_id, session_id, msgs)

    def attach_media_to_message(
        self,
        branch_id: str,
        session_id: str,
        msg_id: str | None,
        attachment: dict[str, Any],
        replace_index: int | None = None,
        replace_asset_path: str | None = None,
    ) -> tuple[bool, str | None]:
        msgs = self.read_session_messages(branch_id, session_id)
        if not msgs:
            return False, None
        target = None
        if msg_id:
            target = next((m for m in msgs if m.msg_id == msg_id), None)
        if target is None:
            target = next((m for m in reversed(msgs) if m.role == "assistant"), None)
        if target is None:
            return False, None

        old_asset_path: str | None = None
        replaced_idx: int | None = None
        if replace_asset_path:
            for idx, item in enumerate(target.media_attachments):
                if isinstance(item, dict) and item.get("asset_path") == replace_asset_path:
                    replaced_idx = idx
                    break
        if replaced_idx is None and replace_index is not None:
            if 0 <= replace_index < len(target.media_attachments):
                replaced_idx = replace_index

        if replaced_idx is not None:
            prev = target.media_attachments[replaced_idx]
            if isinstance(prev, dict):
                old_asset_path = prev.get("asset_path")
            target.media_attachments[replaced_idx] = attachment
        else:
            target.media_attachments.append(attachment)

        self.write_session_messages(branch_id, session_id, msgs)
        return True, old_asset_path

    def delete_media_file(self, asset_path: str | None) -> bool:
        """Physically delete a generated media file if it lives safely inside 影像/剧情图/."""
        if not asset_path:
            return False
        try:
            full_path, norm_rel = self.guard.resolve_safe(asset_path)
            self.guard._check_write_allowed(norm_rel)
            if not norm_rel.startswith("影像/剧情图/"):
                return False
            if full_path.is_file():
                full_path.unlink(missing_ok=True)
                return True
        except Exception:
            return False
        return False

    def delete_messages_media_files(self, messages: list[ChatMessage]) -> int:
        """Physically delete all media files attached to the given messages."""
        deleted = 0
        for msg in messages:
            for att in msg.media_attachments:
                if isinstance(att, dict) and self.delete_media_file(att.get("asset_path")):
                    deleted += 1
        return deleted

    def remove_media_from_message(
        self,
        branch_id: str,
        session_id: str,
        msg_id: str,
        *,
        index: int | None = None,
        asset_path: str | None = None,
    ) -> tuple[bool, str | None]:
        """Remove a media attachment from a message and physically delete its archive file."""
        candidate_sessions = [session_id]
        sessions_dir = self.guard.root / "_webui_data" / "branches" / branch_id / "sessions"
        if sessions_dir.is_dir():
            for sf in sorted(sessions_dir.glob("*.jsonl")):
                if sf.stem != session_id:
                    candidate_sessions.append(sf.stem)

        target_session: str | None = None
        msgs: list[ChatMessage] = []
        target: ChatMessage | None = None
        for sid in candidate_sessions:
            loaded = self.read_session_messages(branch_id, sid)
            found = next((m for m in loaded if m.msg_id == msg_id), None)
            if found is not None:
                target_session = sid
                msgs = loaded
                target = found
                break

        if target is None or target_session is None:
            return False, None

        remove_idx: int | None = None
        if asset_path:
            for idx, item in enumerate(target.media_attachments):
                if isinstance(item, dict) and item.get("asset_path") == asset_path:
                    remove_idx = idx
                    break
        if remove_idx is None and index is not None:
            if 0 <= index < len(target.media_attachments):
                remove_idx = index
        if remove_idx is None:
            return False, None

        removed = target.media_attachments.pop(remove_idx)
        removed_asset_path = removed.get("asset_path") if isinstance(removed, dict) else None
        self.write_session_messages(branch_id, target_session, msgs)

        if removed_asset_path:
            self.delete_media_file(removed_asset_path)
        elif asset_path:
            self.delete_media_file(asset_path)

        return True, removed_asset_path

    # ------------------------------------------------------------------
    # Per-Turn Undo Snapshots (Current Episode Only)
    # ------------------------------------------------------------------

    def save_undo_snapshot(self, branch_id: str, msg_id: str) -> None:
        snap_dir = self._branch_rel(branch_id, "undo_snapshots", msg_id)
        save_md = self.guard.read_text("跑团存档.md", allow_missing=True)
        quest_md = self.guard.read_text("支线台账.md", allow_missing=True)
        inv = self.get_inventory(branch_id)
        active = self.get_active()
        self.guard.write_text_atomic(f"{snap_dir}/跑团存档.md", save_md)
        self.guard.write_text_atomic(f"{snap_dir}/支线台账.md", quest_md)
        self._write_json(f"{snap_dir}/inventory.json", [i.model_dump() for i in inv])
        self._write_json(f"{snap_dir}/active.json", active.model_dump())

    def restore_undo_snapshot(self, branch_id: str, msg_id: str) -> bool:
        snap_dir = self._branch_rel(branch_id, "undo_snapshots", msg_id)
        if not (self.guard.root / snap_dir).exists():
            return False
        save_md = self.guard.read_text(f"{snap_dir}/跑团存档.md", allow_missing=True)
        quest_md = self.guard.read_text(f"{snap_dir}/支线台账.md", allow_missing=True)
        inv_raw = self._read_json(f"{snap_dir}/inventory.json", [])
        h_save = self.guard.write_text_atomic("跑团存档.md", save_md)
        h_quest = self.guard.write_text_atomic("支线台账.md", quest_md)
        self.save_inventory(branch_id, [InventoryItem(**i) for i in inv_raw])
        active = self.get_active()
        snap_active = self._read_json(f"{snap_dir}/active.json", {})
        if isinstance(snap_active, dict) and "total_turn" in snap_active:
            active.total_turn = int(snap_active["total_turn"])
        active.archive_hashes = {"跑团存档.md": h_save, "支线台账.md": h_quest}
        self.save_active(active)
        self.sync_branch_workspace(branch_id)
        self.slicer.rebuild_index()
        return True

    def clear_undo_snapshots(self, branch_id: str) -> None:
        undo_rel = self._branch_rel(branch_id, "undo_snapshots")
        if (self.guard.root / undo_rel).exists():
            self.guard.delete_safe(undo_rel)

    # ------------------------------------------------------------------
    # Isolated Slot Snapshots (Save / Load / Fork / Delete)
    # ------------------------------------------------------------------

    def list_slots(self, branch_id: str) -> list[SlotMeta]:
        slots_dir = self.guard.root / "_webui_data" / "branches" / branch_id / "slots"
        if not slots_dir.exists():
            return []
        items: list[SlotMeta] = []
        for child in slots_dir.iterdir():
            if child.is_dir():
                data = self._read_json(self._branch_rel(branch_id, "slots", child.name, "meta.json"), None)
                if data:
                    items.append(SlotMeta(**data))
        return sorted(items, key=lambda s: s.created_at, reverse=True)

    def create_slot_snapshot(
        self,
        *,
        slot_id: str | None = None,
        slot_type: str = "manual",
        label: str | None = None,
        note: str = "",
        ep_summary_override: EpisodeSummary | None = None,
        tail_override: list[ChatMessage] | None = None,
    ) -> SlotMeta:
        active = self.get_active()
        branch_id = active.branch_id
        if not slot_id:
            existing = [s.slot_id for s in self.list_slots(branch_id) if s.slot_id.startswith("manual_")]
            seq = len(existing) + 1
            slot_id = f"manual_{seq:02d}"
            while (self.guard.root / self._branch_rel(branch_id, "slots", slot_id)).exists():
                seq += 1
                slot_id = f"manual_{seq:02d}"

        if not re.match(r"^[a-zA-Z0-9_\-]+$", slot_id):
            raise ValueError("槽位 ID 仅允许字母、数字、下划线与连字符")

        parsed = self.parser.parse_save_file()
        inventory = self.get_inventory(branch_id)
        volumes = self.get_volumes(branch_id)
        ep_summary, tail_msgs = self.get_handoff(branch_id)
        if ep_summary_override is not None:
            ep_summary = ep_summary_override
        if tail_override is not None:
            tail_msgs = tail_override

        active_msgs = self.read_session_messages(branch_id, active.session_id)
        last_line = ""
        for m in reversed(active_msgs):
            if m.role == "assistant" and m.content.strip():
                last_line = m.content.strip().splitlines()[-1][:90]
                break

        start_turn = max(1, active.total_turn - active.episode_turn + 1) if active.episode_turn else active.total_turn
        turn_range = f"T{start_turn}-T{active.total_turn}" if active.total_turn > 0 else "T0"

        meta = SlotMeta(
            slot_id=slot_id,
            slot_type=slot_type,  # type: ignore[arg-type]
            label=label or f"第{active.episode}卷 · {parsed.get('location', '存档')}",
            note=note,
            branch_id=branch_id,
            episode=active.episode,
            session_id=active.session_id,
            turn_range=turn_range,
            total_turn=active.total_turn,
            location=parsed.get("location", ""),
            present_characters=parsed.get("present_characters", []),
            last_summary_line=last_line,
            inventory_count=len(inventory),
        )

        slot_rel = self._branch_rel(branch_id, "slots", slot_id)
        save_md = self.guard.read_text("跑团存档.md", allow_missing=True)
        quest_md = self.guard.read_text("支线台账.md", allow_missing=True)

        self._write_json(f"{slot_rel}/meta.json", meta.model_dump())
        self.guard.write_text_atomic(f"{slot_rel}/跑团存档.md", save_md)
        self.guard.write_text_atomic(f"{slot_rel}/支线台账.md", quest_md)
        self._write_json(f"{slot_rel}/inventory.json", [i.model_dump() for i in inventory])
        self._write_json(f"{slot_rel}/volumes.json", [v.model_dump() for v in volumes])
        self._write_json(
            f"{slot_rel}/ep_summary.json",
            ep_summary.model_dump() if ep_summary else None,
        )
        self._write_json(
            f"{slot_rel}/tail_messages.json",
            [m.model_dump() for m in tail_msgs],
        )
        self._write_json(
            f"{slot_rel}/session_pointer.json",
            {
                "session_id": active.session_id,
                "episode": active.episode,
                "episode_turn": active.episode_turn,
                "total_turn": active.total_turn,
                "last_msg_id": active.last_msg_id,
            },
        )
        active_jsonl = "\n".join(json.dumps(m.model_dump(), ensure_ascii=False) for m in active_msgs)
        if active_jsonl:
            active_jsonl += "\n"
        self.guard.write_text_atomic(f"{slot_rel}/active_messages.jsonl", active_jsonl)
        return meta

    def load_slot(
        self,
        slot_id: str,
        *,
        mode: str = "fork",
        branch_name: str | None = None,
        branch_id: str | None = None,
    ) -> dict[str, Any]:
        """
        Atomic load flow (Section 4.3):
        1. Mandatory backup of current live state to `auto_before_load`.
        2. Fork into a new branch (`mode='fork'`) or overwrite target branch (`mode='overwrite'`).
        3. Restore `跑团存档.md` and `支线台账.md` atomically.
        4. Restore `inventory.json`, `volumes.json`, `current_handoff.json`, and active session messages.
        5. Rebuild index via `跑团索引.py` and refresh `active.json`.
        """
        active = self.get_active()
        source_branch = branch_id or active.branch_id
        slot_rel = self._branch_rel(source_branch, "slots", slot_id)
        if not (self.guard.root / slot_rel / "meta.json").exists():
            raise FileNotFoundError(f"存档槽位不存在: {slot_id}")

        # 1. Mandatory safety backup of active branch before load
        if slot_id != "auto_before_load" or source_branch != active.branch_id:
            self.create_slot_snapshot(
                slot_id="auto_before_load",
                slot_type="auto_before_load",
                label="读档前自动备份",
                note=f"加载 {slot_id} 前自动保存",
            )
        if source_branch != active.branch_id:
            self.sync_branch_workspace(active.branch_id)

        meta = SlotMeta(**self._read_json(f"{slot_rel}/meta.json", {}))
        pointer = self._read_json(f"{slot_rel}/session_pointer.json", {})
        save_md = self.guard.read_text(f"{slot_rel}/跑团存档.md", allow_missing=True)
        quest_md = self.guard.read_text(f"{slot_rel}/支线台账.md", allow_missing=True)
        inv_raw = self._read_json(f"{slot_rel}/inventory.json", [])
        vol_raw = self._read_json(f"{slot_rel}/volumes.json", [])
        ep_sum_raw = self._read_json(f"{slot_rel}/ep_summary.json", None)
        tail_raw = self._read_json(f"{slot_rel}/tail_messages.json", [])
        active_jsonl = self.guard.read_text(f"{slot_rel}/active_messages.jsonl", allow_missing=True)

        # 2. Target branch resolution
        if mode == "fork":
            # Persist source branch's live archive files before switching workspace to the forked branch
            self.sync_branch_workspace(source_branch)
            target_branch = f"branch_{uuid.uuid4().hex[:6]}"
            b_meta = BranchMeta(
                branch_id=target_branch,
                name=branch_name or f"分支 · {meta.label[:18]}",
                parent_branch_id=source_branch,
                fork_slot_id=slot_id,
            )
            self._write_json(self._branch_rel(target_branch, "branch_meta.json"), b_meta.model_dump())
            # Copy historical archived session files up to the slot's episode
            src_sessions = self.guard.root / "_webui_data" / "branches" / source_branch / "sessions"
            if src_sessions.exists():
                for sf in sorted(src_sessions.glob("ep_*.jsonl")):
                    ep_num_m = re.match(r"ep_(\d+)\.jsonl", sf.name)
                    if ep_num_m and int(ep_num_m.group(1)) <= meta.episode:
                        content = self.guard.read_text(
                            self._branch_rel(source_branch, "sessions", sf.name), allow_missing=True
                        )
                        self.guard.write_text_atomic(
                            self._branch_rel(target_branch, "sessions", sf.name), content
                        )
        else:
            target_branch = source_branch

        # 3. Restore canonical archive files atomically
        h_save = self.guard.write_text_atomic("跑团存档.md", save_md)
        h_quest = self.guard.write_text_atomic("支线台账.md", quest_md)

        # 4. Restore WebUI branch state
        self.save_inventory(target_branch, [InventoryItem(**i) for i in inv_raw])
        self.save_volumes(target_branch, [VolumeEntry(**v) for v in vol_raw])
        self.save_handoff(
            target_branch,
            EpisodeSummary(**ep_sum_raw) if ep_sum_raw else None,
            [ChatMessage(**m) for m in tail_raw],
        )

        # If loading an auto_episode slot, start cleanly at next episode or resume its session
        target_session_id = pointer.get("session_id") or meta.session_id
        self.guard.write_text_atomic(
            self._branch_rel(target_branch, "sessions", f"{target_session_id}.jsonl"),
            active_jsonl,
        )

        new_active = ActiveState(
            branch_id=target_branch,
            episode=int(pointer.get("episode", meta.episode)),
            session_id=target_session_id,
            total_turn=int(pointer.get("total_turn", meta.total_turn)),
            episode_turn=int(pointer.get("episode_turn", 0)),
            last_msg_id=str(pointer.get("last_msg_id", "")),
            archive_hashes={"跑团存档.md": h_save, "支线台账.md": h_quest},
        )
        self.save_active(new_active)
        self.sync_branch_workspace(target_branch)

        # 5. Rebuild index
        ok, idx_msg = self.slicer.rebuild_index()
        return {
            "branch_id": target_branch,
            "active": new_active.model_dump(),
            "index_ok": ok,
            "index_message": idx_msg,
        }

    def switch_branch(self, branch_id: str) -> ActiveState:
        meta_rel = self._branch_rel(branch_id, "branch_meta.json")
        if not (self.guard.root / meta_rel).exists():
            raise FileNotFoundError(f"分支不存在: {branch_id}")

        current_active = self.get_active()
        if current_active.branch_id != branch_id:
            # 1. Save outgoing branch's live archive files into its isolated workspace
            if (self.guard.root / self._branch_rel(current_active.branch_id, "branch_meta.json")).exists():
                self.sync_branch_workspace(current_active.branch_id)

            # 2. Restore target branch's isolated archive files into workspace root
            save_md, quest_md = self._resolve_branch_workspace_files(branch_id)
            h_save = self.guard.write_text_atomic("跑团存档.md", save_md)
            h_quest = self.guard.write_text_atomic("支线台账.md", quest_md)
            # Materialize target workspace snapshot if it came from a legacy fallback
            self.guard.write_text_atomic(self._branch_rel(branch_id, "workspace", "跑团存档.md"), save_md)
            self.guard.write_text_atomic(self._branch_rel(branch_id, "workspace", "支线台账.md"), quest_md)
            archive_hashes = {"跑团存档.md": h_save, "支线台账.md": h_quest}
            self.slicer.rebuild_index()
        else:
            archive_hashes = self.guard.snapshot_archive_hashes()

        # Find latest session in branch
        s_dir = self.guard.root / "_webui_data" / "branches" / branch_id / "sessions"
        ep_files = sorted(s_dir.glob("ep_*.jsonl")) if s_dir.exists() else []
        latest_session = ep_files[-1].stem if ep_files else "ep_01"
        ep_num = int(latest_session.split("_")[1]) if "_" in latest_session else 1
        msgs = self.read_session_messages(branch_id, latest_session)
        last_msg_id = msgs[-1].msg_id if msgs else ""
        parsed_turn = int(self.parser.parse_save_file().get("turn", 0))
        total_turn = msgs[-1].turn if msgs else parsed_turn
        ep_turns = sum(1 for m in msgs if m.role == "user" and m.channel == "ic")
        active = ActiveState(
            branch_id=branch_id,
            episode=ep_num,
            session_id=latest_session,
            total_turn=total_turn,
            episode_turn=ep_turns,
            last_msg_id=last_msg_id,
            archive_hashes=archive_hashes,
        )
        self.save_active(active)
        return active

    def delete_branch(self, branch_id: str) -> dict[str, Any]:
        if not re.match(r"^[a-zA-Z0-9_\-]+$", branch_id):
            raise ValueError("分支 ID 不合法")
        if branch_id == "main":
            raise ForbiddenPathError("禁止删除默认主线分支 (main)")
        meta_rel = self._branch_rel(branch_id, "branch_meta.json")
        if not (self.guard.root / meta_rel).exists():
            raise FileNotFoundError(f"分支不存在: {branch_id}")

        active = self.get_active()
        switched = False
        if active.branch_id == branch_id:
            remaining = [b.branch_id for b in self.list_branches() if b.branch_id != branch_id]
            fallback = "main" if "main" in remaining else (remaining[0] if remaining else None)
            if not fallback:
                raise ForbiddenPathError("至少需要保留一个可用分支")
            active = self.switch_branch(fallback)
            switched = True

        self.guard.delete_safe(self._branch_rel(branch_id))
        return {
            "deleted": branch_id,
            "switched": switched,
            "active": active.model_dump(),
        }

    def delete_slot(
        self,
        slot_id: str,
        branch_id: str | None = None,
        *,
        force: bool = False,
    ) -> None:
        if slot_id == "auto_before_load" and not force:
            raise ForbiddenPathError("禁止删除防误操作临时备份槽位 auto_before_load")
        bid = branch_id or self.get_active().branch_id
        slot_rel = self._branch_rel(bid, "slots", slot_id)
        if not (self.guard.root / slot_rel).exists():
            raise FileNotFoundError(f"槽位不存在: {slot_id}")
        self.guard.delete_safe(slot_rel)

    def start_new_game(
        self,
        *,
        mode: str = "new_branch",
        branch_name: str | None = None,
    ) -> dict[str, Any]:
        """
        Reset to a clean Turn-0 fresh save for a new playthrough.
        Always snapshots current state to `auto_before_load` first if there is existing progress.
        """
        active = self.get_active()
        cur_msgs = self.read_session_messages(active.branch_id, active.session_id)
        if active.total_turn > 0 or cur_msgs:
            self.create_slot_snapshot(
                slot_id="auto_before_load",
                slot_type="auto_before_load",
                label="开新档前自动备份",
                note="开新档前自动保存",
            )

        if mode == "new_branch":
            # Persist current branch's live archive files before switching to the new branch
            if (self.guard.root / self._branch_rel(active.branch_id, "branch_meta.json")).exists():
                self.sync_branch_workspace(active.branch_id)
            target_branch = f"branch_{uuid.uuid4().hex[:6]}"
            b_meta = BranchMeta(
                branch_id=target_branch,
                name=branch_name or f"新档 · {datetime.now().strftime('%m-%d %H:%M')}",
                parent_branch_id=None,
                fork_slot_id=None,
            )
            self._write_json(self._branch_rel(target_branch, "branch_meta.json"), b_meta.model_dump())
        else:
            target_branch = active.branch_id
            # Clear existing sessions & undo snapshots in current branch
            s_dir = self.guard.root / "_webui_data" / "branches" / target_branch / "sessions"
            if s_dir.exists():
                for sf in s_dir.glob("ep_*.jsonl"):
                    self.guard.delete_safe(self._branch_rel(target_branch, "sessions", sf.name))
            self.clear_undo_snapshots(target_branch)

        self.save_volumes(target_branch, [])
        self.save_inventory(target_branch, [])
        self.save_handoff(target_branch, None, [])
        self.guard.write_text_atomic(self._branch_rel(target_branch, "sessions", "ep_01.jsonl"), "")

        h_save = self.guard.write_text_atomic("跑团存档.md", FRESH_SAVE_MD)
        h_quest = self.guard.write_text_atomic("支线台账.md", FRESH_QUESTS_MD)

        new_active = ActiveState(
            branch_id=target_branch,
            episode=1,
            session_id="ep_01",
            total_turn=0,
            episode_turn=0,
            last_msg_id="",
            archive_hashes={"跑团存档.md": h_save, "支线台账.md": h_quest},
        )
        self.save_active(new_active)
        self.sync_branch_workspace(target_branch)
        idx_ok, idx_msg = self.slicer.rebuild_index()
        return {
            "branch_id": target_branch,
            "active": new_active.model_dump(),
            "index_ok": idx_ok,
            "index_message": idx_msg,
        }

    # ------------------------------------------------------------------
    # Sanitized Branch Export / Import (.zip)
    # ------------------------------------------------------------------

    def export_branch_zip(self, branch_id: str | None = None) -> bytes:
        active = self.get_active()
        bid = branch_id or active.branch_id
        branch_dir = self.guard.root / "_webui_data" / "branches" / bid
        if not branch_dir.exists():
            raise FileNotFoundError(f"分支不存在: {bid}")

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            # Include branch's canonical save & quest files (NEVER _主线底牌.md or settings.json!)
            if bid == active.branch_id:
                save_text = self.guard.read_text("跑团存档.md", allow_missing=True)
                quest_text = self.guard.read_text("支线台账.md", allow_missing=True)
            else:
                save_text, quest_text = self._resolve_branch_workspace_files(bid)
            if save_text:
                zf.writestr("archive/跑团存档.md", save_text.encode("utf-8"))
            if quest_text:
                zf.writestr("archive/支线台账.md", quest_text.encode("utf-8"))

            for path in sorted(branch_dir.rglob("*")):
                if not path.is_file():
                    continue
                rel = path.relative_to(branch_dir).as_posix()
                # Double-guard: never pack secret or settings
                if SECRET_REL_PATH in rel or rel.endswith("settings.json"):
                    continue
                zf.writestr(f"branch/{rel}", path.read_bytes())

        return buf.getvalue()

    def import_branch_zip(self, zip_bytes: bytes, new_branch_name: str | None = None) -> BranchMeta:
        target_branch = f"import_{uuid.uuid4().hex[:6]}"
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                name = info.filename.replace("\\", "/").lstrip("/")
                if ".." in name or SECRET_REL_PATH in name or name.endswith("settings.json"):
                    continue
                if name.startswith("branch/"):
                    sub = name[len("branch/"):]
                    raw = zf.read(info).decode("utf-8-sig", errors="replace")
                    self.guard.write_text_atomic(self._branch_rel(target_branch, sub), raw)
                elif name in ("archive/跑团存档.md", "archive/支线台账.md"):
                    fname = name.split("/", 1)[1]
                    raw = zf.read(info).decode("utf-8-sig", errors="replace")
                    self.guard.write_text_atomic(self._branch_rel(target_branch, "workspace", fname), raw)

        meta_data = self._read_json(self._branch_rel(target_branch, "branch_meta.json"), {})
        meta = BranchMeta(
            branch_id=target_branch,
            name=new_branch_name or meta_data.get("name") or f"导入分支 {target_branch}",
            parent_branch_id=meta_data.get("parent_branch_id"),
            fork_slot_id=meta_data.get("fork_slot_id"),
        )
        self._write_json(self._branch_rel(target_branch, "branch_meta.json"), meta.model_dump())
        return meta
