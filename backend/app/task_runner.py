from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any, Literal

from .schemas import TaskInfo

LifecycleHook = Callable[[TaskInfo], Awaitable[None]]


class TaskRunner:
    """Async background task scheduler with concurrency limit and lifecycle hooks (Section 6.4)."""

    def __init__(self, max_concurrency: int = 2) -> None:
        self.max_concurrency = max(1, max_concurrency)
        self._sem = asyncio.Semaphore(self.max_concurrency)
        self._tasks: dict[str, TaskInfo] = {}
        self._handles: dict[str, asyncio.Task[Any]] = {}
        self._before_hooks: list[LifecycleHook] = []
        self._after_hooks: list[LifecycleHook] = []

    def register_before_run(self, hook: LifecycleHook) -> None:
        self._before_hooks.append(hook)

    def register_after_run(self, hook: LifecycleHook) -> None:
        self._after_hooks.append(hook)

    def list_tasks(self) -> list[TaskInfo]:
        return sorted(self._tasks.values(), key=lambda t: t.created_at, reverse=True)[:50]

    def get_task(self, task_id: str) -> TaskInfo | None:
        return self._tasks.get(task_id)

    def submit(
        self,
        kind: Literal["media", "tts", "compaction", "other"],
        label: str,
        coro_fn: Callable[[], Awaitable[dict[str, Any]]],
    ) -> TaskInfo:
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        task_id = f"task_{uuid.uuid4().hex[:10]}"
        info = TaskInfo(
            task_id=task_id,
            kind=kind,
            status="queued",
            progress=0.0,
            label=label,
            created_at=now,
            updated_at=now,
        )
        self._tasks[task_id] = info

        async def _runner() -> None:
            async with self._sem:
                if info.status == "cancelled":
                    return
                info.status = "running"
                info.progress = 0.2
                info.updated_at = datetime.now().astimezone().isoformat(timespec="seconds")
                for hook in self._before_hooks:
                    await hook(info)
                try:
                    res = await coro_fn()
                    info.result = res
                    info.progress = 1.0
                    info.status = "done"
                except asyncio.CancelledError:
                    info.status = "cancelled"
                    raise
                except Exception as exc:
                    info.status = "error"
                    info.error = str(exc)
                finally:
                    info.updated_at = datetime.now().astimezone().isoformat(timespec="seconds")
                    for hook in self._after_hooks:
                        await hook(info)

        self._handles[task_id] = asyncio.create_task(_runner())
        return info

    def cancel(self, task_id: str) -> TaskInfo | None:
        info = self._tasks.get(task_id)
        if not info:
            return None
        if info.status in ("queued", "running"):
            info.status = "cancelled"
            info.updated_at = datetime.now().astimezone().isoformat(timespec="seconds")
            handle = self._handles.get(task_id)
            if handle and not handle.done():
                handle.cancel()
        return info

    def clear(self, *, cancel_running: bool = True) -> int:
        """Clear all recorded tasks and optionally cancel any queued/running handles."""
        count = len(self._tasks)
        if cancel_running:
            for tid, info in list(self._tasks.items()):
                if info.status in ("queued", "running"):
                    info.status = "cancelled"
                    info.updated_at = datetime.now().astimezone().isoformat(timespec="seconds")
                handle = self._handles.get(tid)
                if handle and not handle.done():
                    handle.cancel()
        self._tasks.clear()
        self._handles.clear()
        return count
