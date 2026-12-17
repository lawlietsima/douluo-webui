from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod

from ..schemas import ServiceStatus, TTSRequest, TTSResult, TTSSettings, VoiceProfile


def compute_tts_cache_id(character: str, text: str, voice_id: str | None, emotion: str | None) -> str:
    raw = f"{character}|{text}|{voice_id or ''}|{emotion or ''}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:24]


class TTSProvider(ABC):
    """Abstract contract for voice synthesis providers (Section 6.3)."""

    @abstractmethod
    async def health_check(self) -> ServiceStatus:
        ...

    @abstractmethod
    async def list_voices(self) -> list[VoiceProfile]:
        ...

    @abstractmethod
    async def synthesize(self, req: TTSRequest) -> TTSResult:
        ...


class NoOpTTSProvider(TTSProvider):
    """Default unconfigured provider with graceful degradation."""

    async def health_check(self) -> ServiceStatus:
        return ServiceStatus(name="tts", status="disabled", message="配音服务未配置")

    async def list_voices(self) -> list[VoiceProfile]:
        return []

    async def synthesize(self, req: TTSRequest) -> TTSResult:
        return TTSResult(status="disabled", message="配音服务未配置")


def create_tts_provider(settings: TTSSettings) -> TTSProvider:
    # Future providers can be registered by settings.provider_type here.
    return NoOpTTSProvider()
