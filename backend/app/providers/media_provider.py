from __future__ import annotations

from abc import ABC, abstractmethod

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


def create_media_provider(settings: MediaSettings) -> MediaProvider:
    # Future providers can be registered by settings.provider_type here.
    return NoOpMediaProvider()
