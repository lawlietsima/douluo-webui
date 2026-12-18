from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# External Service Contracts (Section 6)
# ---------------------------------------------------------------------------

class ServiceStatus(BaseModel):
    name: str
    status: Literal["online", "offline", "disabled", "error"] = "disabled"
    latency_ms: int | None = None
    message: str = ""


class MediaRequest(BaseModel):
    kind: str = "scene"
    characters: list[str] = Field(default_factory=list)
    scene_summary: str
    prompt_hint: str = ""
    output_dir: str = ""
    extra: dict[str, Any] = Field(default_factory=dict)


class MediaResult(BaseModel):
    status: Literal["disabled", "queued", "done", "error"]
    asset_path: str | None = None
    asset_url: str | None = None
    mime_type: str | None = None
    message: str = ""
    raw_prompt: str | None = None
    positive_prompt: str | None = None
    negative_prompt: str | None = None
    duration_ms: int | None = None
    created_at: str | None = None
    request_meta: dict[str, Any] | None = None


class VoiceProfile(BaseModel):
    voice_id: str
    name: str
    character_hint: str = ""


class TTSRequest(BaseModel):
    character: str
    text: str
    voice_id: str | None = None
    emotion: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class TTSResult(BaseModel):
    status: Literal["disabled", "queued", "done", "error"]
    audio_url: str | None = None
    cache_id: str | None = None
    cached: bool = False
    duration_ms: int | None = None
    message: str = ""


class TaskInfo(BaseModel):
    task_id: str
    kind: Literal["media", "tts", "compaction", "other"] = "other"
    status: Literal["queued", "running", "done", "error", "cancelled"] = "queued"
    progress: float = 0.0
    label: str = ""
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: str = ""
    updated_at: str = ""


# ---------------------------------------------------------------------------
# Settings Schema (Section 5.1, 6, 9.5)
# ---------------------------------------------------------------------------

class LLMConfig(BaseModel):
    base_url: str = "https://api.openai.com/v1"
    api_key: str = ""
    model: str = "gpt-4o-mini"
    temperature: float = 0.8
    max_tokens: int = 2048
    timeout_sec: int = 120
    reasoning_effort: str = ""


class CompactionLLMConfig(BaseModel):
    enabled: bool = False
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    temperature: float = 0.2
    max_tokens: int = 2048
    timeout_sec: int = 120
    reasoning_effort: str = ""


class EpisodeSettings(BaseModel):
    soft_turn_limit: int = 20
    hard_turn_limit: int = 25
    tail_turns: int = 3
    handoff_mode: Literal["confirm", "auto"] = "confirm"
    summary_max_volumes: int = 15


class MediaSettings(BaseModel):
    enabled: bool = False
    provider_type: str = "noop"
    endpoint: str = ""
    extra: dict[str, Any] = Field(default_factory=dict)


class TTSSettings(BaseModel):
    enabled: bool = False
    auto_play: bool = False
    provider_type: str = "noop"
    endpoint: str = ""
    voice_map: dict[str, str] = Field(default_factory=dict)
    extra: dict[str, Any] = Field(default_factory=dict)


class SettingsModel(BaseModel):
    archive_root: str = r"G:\jiuguan\斗罗世界"
    detect_external_changes: bool = True
    debug_mode: bool = False
    show_clear_history: bool = False
    llm: LLMConfig = Field(default_factory=LLMConfig)
    compaction_llm: CompactionLLMConfig = Field(default_factory=CompactionLLMConfig)
    episode: EpisodeSettings = Field(default_factory=EpisodeSettings)
    media: MediaSettings = Field(default_factory=MediaSettings)
    tts: TTSSettings = Field(default_factory=TTSSettings)


# ---------------------------------------------------------------------------
# Core Data Models (Section 4.2, 4.4, 7.2)
# ---------------------------------------------------------------------------

class ActiveState(BaseModel):
    branch_id: str = "main"
    episode: int = 1
    session_id: str = "ep_01"
    total_turn: int = 0
    episode_turn: int = 0
    last_msg_id: str = ""
    archive_hashes: dict[str, str] = Field(default_factory=dict)
    updated_at: str = Field(default_factory=lambda: datetime.now().astimezone().isoformat(timespec="seconds"))


class BranchMeta(BaseModel):
    branch_id: str
    name: str
    parent_branch_id: str | None = None
    fork_slot_id: str | None = None
    created_at: str = Field(default_factory=lambda: datetime.now().astimezone().isoformat(timespec="seconds"))


class VolumeEntry(BaseModel):
    episode: int
    turn_range: str
    title: str
    digest: list[str] = Field(default_factory=list)


class EpisodeSummary(BaseModel):
    episode: int
    turn_range: str = ""
    title: str = ""
    volume_digest: list[str] = Field(default_factory=list)
    scene_end_snapshot: str = ""
    events: list[str] = Field(default_factory=list)
    open_promises: list[str] = Field(default_factory=list)
    clues_hooks: list[str] = Field(default_factory=list)
    relationship_nuance: list[str] = Field(default_factory=list)
    tone_anchor: str = ""


class SlotMeta(BaseModel):
    slot_id: str
    slot_type: Literal["auto_episode", "auto_before_load", "manual"]
    label: str
    note: str = ""
    branch_id: str
    episode: int
    session_id: str
    turn_range: str = ""
    total_turn: int = 0
    location: str = ""
    present_characters: list[str] = Field(default_factory=list)
    last_summary_line: str = ""
    inventory_count: int = 0
    created_at: str = Field(default_factory=lambda: datetime.now().astimezone().isoformat(timespec="seconds"))


class InventoryItem(BaseModel):
    id: str
    name: str
    category: Literal["equipment", "consumable", "key_item", "clue"] = "key_item"
    quantity: int = 1
    equipped: bool = False
    usable: bool = True
    summary: str = ""
    effect_hint: str = ""


class InventoryItemCreate(BaseModel):
    name: str
    category: Literal["equipment", "consumable", "key_item", "clue"] = "key_item"
    quantity: int = 1
    equipped: bool = False
    usable: bool = True
    summary: str = ""
    effect_hint: str = ""


class InventoryItemUpdate(BaseModel):
    name: str | None = None
    category: Literal["equipment", "consumable", "key_item", "clue"] | None = None
    quantity: int | None = None
    equipped: bool | None = None
    usable: bool | None = None
    summary: str | None = None
    effect_hint: str | None = None


class SceneHeader(BaseModel):
    time: str = ""
    clock: str = ""
    region: str = ""
    location: str = ""
    ambient: str = ""


class MessageSegment(BaseModel):
    type: Literal["narration", "dialogue", "system"] = "narration"
    speaker: str | None = None
    text: str
    emotion: str | None = None
    tts_cache_id: str | None = None


class TokenUsage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached_tokens: int = 0


class ChatMessage(BaseModel):
    msg_id: str
    turn: int
    episode: int
    role: Literal["user", "assistant", "system"]
    channel: Literal["ic", "ooc", "command", "system"] = "ic"
    ephemeral: bool = False
    content: str
    raw_response: str | None = None
    scene_header: SceneHeader | None = None
    segments: list[MessageSegment] = Field(default_factory=list)
    ui_block: dict[str, Any] | None = None
    state_patch: dict[str, Any] | None = None
    media_attachments: list[dict[str, Any]] = Field(default_factory=list)
    slice_hits: list[str] = Field(default_factory=list)
    token_usage: TokenUsage | None = None
    interrupted: bool = False
    created_at: str = Field(default_factory=lambda: datetime.now().astimezone().isoformat(timespec="seconds"))


class StatePatchItemAdd(BaseModel):
    name: str
    category: Literal["equipment", "consumable", "key_item", "clue"] = "key_item"
    quantity: int = 1
    equipped: bool = False
    usable: bool = True
    summary: str = ""
    effect_hint: str = ""


class StatePatchItemRemove(BaseModel):
    name: str
    quantity: int = 1


class StatePatchQuestUpdate(BaseModel):
    name: str
    status: str = "进行中"
    note: str = ""


class StatePatch(BaseModel):
    turn_advance: int = 1
    location: str | None = None
    time_label: str | None = None
    present_add: list[str] = Field(default_factory=list)
    present_remove: list[str] = Field(default_factory=list)
    pc_updates: dict[str, Any] = Field(default_factory=dict)
    items_added: list[StatePatchItemAdd] = Field(default_factory=list)
    items_removed: list[StatePatchItemRemove | str] = Field(default_factory=list)
    items_updated: list[dict[str, Any]] = Field(default_factory=list)
    equip_changes: dict[str, bool] = Field(default_factory=dict)
    quest_updates: list[StatePatchQuestUpdate] = Field(default_factory=list)
    outfit_changes: dict[str, str] = Field(default_factory=dict)
    suggest_handoff: bool = False
    media_intent: dict[str, Any] | None = None


# ---------------------------------------------------------------------------
# API Request / Response Payloads
# ---------------------------------------------------------------------------

class ChatStreamRequest(BaseModel):
    content: str
    channel: Literal["ic", "ooc"] = "ic"
    ephemeral: bool = False
    recalled_snippets: list[str] = Field(default_factory=list)


class EditMessageRequest(BaseModel):
    content: str


class SaveSlotRequest(BaseModel):
    slot_id: str | None = None
    label: str | None = None
    note: str = ""


class LoadSlotRequest(BaseModel):
    mode: Literal["fork", "overwrite"] = "fork"
    branch_name: str | None = None
    branch_id: str | None = None


class CommitEpisodeRequest(BaseModel):
    summary: EpisodeSummary


class UpdateHandoffRequest(BaseModel):
    ep_summary: EpisodeSummary | None = None
    volumes: list[VolumeEntry] | None = None


class TestLLMRequest(BaseModel):
    target: Literal["main", "compaction"] = "main"
    override: dict[str, Any] | None = None


class TriggerMediaRequest(BaseModel):
    kind: str = "scene"
    characters: list[str] = Field(default_factory=list)
    scene_summary: str = ""
    prompt_hint: str = ""
    msg_id: str | None = None
    optimize_prompt: bool = False
    replace_index: int | None = None
    replace_asset_path: str | None = None


class DeleteMediaRequest(BaseModel):
    msg_id: str
    index: int | None = None
    asset_path: str | None = None


class ReloadArchiveRequest(BaseModel):
    strategy: Literal["reload", "overwrite"] = "reload"
