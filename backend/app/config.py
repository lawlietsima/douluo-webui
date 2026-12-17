from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .file_guard import FileGuard
from .schemas import SettingsModel

LOCAL_FALLBACK_CONFIG = Path(__file__).resolve().parent.parent / ".local_settings.json"
MASK_SENTINEL = "********"


def mask_api_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return MASK_SENTINEL
    return f"{key[:4]}...{key[-4:]}"


class ConfigManager:
    """Manages settings.json inside `{archive_root}/_webui_data/settings.json` with fallback."""

    def __init__(self) -> None:
        self._settings = self._load_initial()

    def _load_initial(self) -> SettingsModel:
        # 1. Check local pointer config first to know custom archive_root
        base_data: dict[str, Any] = {}
        if LOCAL_FALLBACK_CONFIG.exists():
            try:
                base_data = json.loads(LOCAL_FALLBACK_CONFIG.read_text(encoding="utf-8"))
            except Exception:
                base_data = {}

        env_root = os.environ.get("DOULUO_ARCHIVE_ROOT")
        if env_root:
            base_data["archive_root"] = env_root

        provisional = SettingsModel(**base_data) if base_data else SettingsModel()
        root_path = Path(provisional.archive_root)
        archive_settings_path = root_path / "_webui_data" / "settings.json"

        if archive_settings_path.exists():
            try:
                disk_data = json.loads(archive_settings_path.read_text(encoding="utf-8-sig"))
                merged = {**base_data, **disk_data}
                if env_root:
                    merged["archive_root"] = env_root
                provisional = SettingsModel(**merged)
            except Exception:
                pass

        # Optional env var override for API keys if left empty
        if not provisional.llm.api_key and os.environ.get("OPENAI_API_KEY"):
            provisional.llm.api_key = os.environ["OPENAI_API_KEY"]

        return provisional

    @property
    def settings(self) -> SettingsModel:
        return self._settings

    def reload(self) -> SettingsModel:
        self._settings = self._load_initial()
        return self._settings

    def get_masked_dict(self) -> dict[str, Any]:
        data = self._settings.model_dump()
        data["llm"]["api_key"] = mask_api_key(data["llm"].get("api_key", ""))
        data["compaction_llm"]["api_key"] = mask_api_key(
            data["compaction_llm"].get("api_key", "")
        )
        data["llm"]["has_api_key"] = bool(self._settings.llm.api_key)
        data["compaction_llm"]["has_api_key"] = bool(self._settings.compaction_llm.api_key)
        return data

    def _is_masked_value(self, value: str, current: str) -> bool:
        if not value:
            return False
        return value == MASK_SENTINEL or value == mask_api_key(current)

    def update(self, payload: dict[str, Any]) -> SettingsModel:
        current = self._settings.model_dump()

        # Preserve existing API keys when UI submits masked placeholder
        if isinstance(payload.get("llm"), dict):
            incoming_key = payload["llm"].get("api_key")
            if incoming_key is not None and self._is_masked_value(
                incoming_key, self._settings.llm.api_key
            ):
                payload["llm"]["api_key"] = self._settings.llm.api_key
            current["llm"] = {**current["llm"], **payload["llm"]}

        if isinstance(payload.get("compaction_llm"), dict):
            incoming_ckey = payload["compaction_llm"].get("api_key")
            if incoming_ckey is not None and self._is_masked_value(
                incoming_ckey, self._settings.compaction_llm.api_key
            ):
                payload["compaction_llm"]["api_key"] = self._settings.compaction_llm.api_key
            current["compaction_llm"] = {
                **current["compaction_llm"],
                **payload["compaction_llm"],
            }

        for section in ("episode", "media", "tts"):
            if isinstance(payload.get(section), dict):
                current[section] = {**current[section], **payload[section]}

        for top_key in ("archive_root", "detect_external_changes", "debug_mode", "show_clear_history"):
            if top_key in payload and payload[top_key] is not None:
                current[top_key] = payload[top_key]

        updated = SettingsModel(**current)
        self._settings = updated
        self.save()
        return updated

    def save(self) -> None:
        raw_json = json.dumps(self._settings.model_dump(), ensure_ascii=False, indent=2) + "\n"
        # Save pointer to local fallback (without leaking secrets if archive_root exists)
        try:
            LOCAL_FALLBACK_CONFIG.write_text(
                json.dumps({"archive_root": self._settings.archive_root}, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        except Exception:
            pass

        root = Path(self._settings.archive_root)
        if root.exists():
            guard = FileGuard(root)
            guard.write_text_atomic("_webui_data/settings.json", raw_json)
        else:
            # If archive_root doesn't exist yet, store full config locally so settings persist
            LOCAL_FALLBACK_CONFIG.write_text(raw_json, encoding="utf-8")
