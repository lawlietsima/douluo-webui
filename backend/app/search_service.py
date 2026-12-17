from __future__ import annotations

import json
import re
from typing import Any

from .file_guard import FileGuard


class SearchService:
    """Lightweight local keyword search across `branches/{branch_id}/sessions/*.jsonl` (IC messages only)."""

    def __init__(self, guard: FileGuard) -> None:
        self.guard = guard

    def search_sessions(self, branch_id: str, query: str, limit: int = 40) -> list[dict[str, Any]]:
        q = query.strip()
        if not q:
            return []
        sessions_dir = self.guard.root / "_webui_data" / "branches" / branch_id / "sessions"
        if not sessions_dir.exists():
            return []

        pattern = re.compile(re.escape(q), re.IGNORECASE)
        hits: list[dict[str, Any]] = []

        for path in sorted(sessions_dir.glob("ep_*.jsonl")):
            session_id = path.stem
            raw = self.guard.read_text(
                f"_webui_data/branches/{branch_id}/sessions/{path.name}", allow_missing=True
            )
            for line in raw.splitlines():
                if not line.strip():
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if msg.get("channel") != "ic" or msg.get("ephemeral"):
                    continue
                content = msg.get("content", "")
                m = pattern.search(content)
                if not m:
                    continue
                start = max(0, m.start() - 50)
                end = min(len(content), m.end() + 90)
                snippet = content[start:end].replace("\n", " ")
                if start > 0:
                    snippet = "…" + snippet
                if end < len(content):
                    snippet = snippet + "…"
                hits.append(
                    {
                        "session_id": session_id,
                        "episode": msg.get("episode", 1),
                        "turn": msg.get("turn", 0),
                        "msg_id": msg.get("msg_id", ""),
                        "role": msg.get("role", "assistant"),
                        "snippet": snippet,
                        "full_excerpt": content[:400],
                        "created_at": msg.get("created_at", ""),
                    }
                )
                if len(hits) >= limit:
                    return hits
        return hits
