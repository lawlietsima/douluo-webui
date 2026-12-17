from __future__ import annotations

from abc import ABC, abstractmethod

from pathlib import Path

from ..schemas import MediaRequest, MediaResult, MediaSettings, ServiceStatus


class MediaProvider(ABC):
    """Abstract contract for image/video generation providers (Section 6.2)."""

    @abstractmethod
    async def health_check(self) -> ServiceStatus:
        ...

    @abstractmethod
    async def generate_image(self, req: MediaRequest) -> MediaResult:
        ...

    @abstractmethod
    async def generate_video(self, req: MediaRequest) -> MediaResult:
        ...


class NoOpMediaProvider(MediaProvider):
    """Default unconfigured provider with graceful degradation."""

    async def health_check(self) -> ServiceStatus:
        return ServiceStatus(name="media", status="disabled", message="出图/出片服务未配置")

    async def generate_image(self, req: MediaRequest) -> MediaResult:
        return MediaResult(status="disabled", message="出图/出片服务未配置")

    async def generate_video(self, req: MediaRequest) -> MediaResult:
        return MediaResult(status="disabled", message="出图/出片服务未配置")


def create_media_provider(
    settings: MediaSettings,
    archive_root: str | Path | None = None,
) -> MediaProvider:
    if not settings.enabled or settings.provider_type == "noop":
        return NoOpMediaProvider()
    if settings.provider_type == "comfyui":
        from .media_comfyui import ComfyUIMediaProvider

        return ComfyUIMediaProvider(settings, archive_root=archive_root)
    return NoOpMediaProvider()
