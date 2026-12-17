from __future__ import annotations

from pathlib import Path

from .archive_parser import ArchiveParser
from .config import ConfigManager
from .context_builder import ContextBuilder
from .episode_manager import EpisodeManager
from .file_guard import FileGuard
from .index_slicer import IndexSlicer
from .providers import LLMAdapter, create_media_provider, create_tts_provider
from .search_service import SearchService
from .slot_manager import SlotManager
from .task_runner import TaskRunner


class AppRuntime:
    """Singleton service container that dynamically refreshes when archive_root or settings change."""

    def __init__(self) -> None:
        self.config = ConfigManager()
        self.task_runner = TaskRunner(max_concurrency=2)
        self._root_str = ""
        self.guard: FileGuard
        self.parser: ArchiveParser
        self.slicer: IndexSlicer
        self.slots: SlotManager
        self.context: ContextBuilder
        self.episodes: EpisodeManager
        self.search: SearchService
        self._rebuild_for_root()

    def _rebuild_for_root(self) -> None:
        root = self.config.settings.archive_root
        self._root_str = root
        self.guard = FileGuard(root)
        self.parser = ArchiveParser(self.guard)
        self.slicer = IndexSlicer(self.guard)
        self.slots = SlotManager(self.guard)
        self.context = ContextBuilder(self.guard)
        self.episodes = EpisodeManager(self.guard, self.slots, self.slicer)
        self.search = SearchService(self.guard)

    def ensure_current(self) -> None:
        if self.config.settings.archive_root != self._root_str:
            self._rebuild_for_root()

    def refresh_archive_root(self) -> None:
        self._rebuild_for_root()

    def get_llm(self) -> LLMAdapter:
        s = self.config.settings
        return LLMAdapter(s.llm, s.compaction_llm)

    def get_media_provider(self):
        return create_media_provider(
            self.config.settings.media,
            archive_root=self.config.settings.archive_root,
        )

    def get_tts_provider(self):
        return create_tts_provider(self.config.settings.tts)

    def archive_exists(self) -> bool:
        return Path(self.config.settings.archive_root).exists()


runtime = AppRuntime()
