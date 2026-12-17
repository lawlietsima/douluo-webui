export interface ServiceStatus {
  name: string
  status: 'online' | 'offline' | 'disabled' | 'error'
  latency_ms?: number | null
  message: string
}

export interface ActiveState {
  branch_id: string
  episode: number
  session_id: string
  total_turn: number
  episode_turn: number
  last_msg_id: string
  archive_hashes: Record<string, string>
  updated_at: string
}

export interface BranchMeta {
  branch_id: string
  name: string
  parent_branch_id?: string | null
  fork_slot_id?: string | null
  created_at: string
}

export interface VolumeEntry {
  episode: number
  turn_range: string
  title: string
  digest: string[]
}

export interface EpisodeSummary {
  episode: number
  turn_range: string
  title: string
  volume_digest: string[]
  scene_end_snapshot: string
  events: string[]
  open_promises: string[]
  clues_hooks: string[]
  relationship_nuance: string[]
  tone_anchor: string
}

export interface SlotMeta {
  slot_id: string
  slot_type: 'auto_episode' | 'auto_before_load' | 'manual'
  label: string
  note: string
  branch_id: string
  episode: number
  session_id: string
  turn_range: string
  total_turn: number
  location: string
  present_characters: string[]
  last_summary_line: string
  inventory_count: number
  created_at: string
}

export type InventoryCategory = 'equipment' | 'consumable' | 'key_item' | 'clue'

export interface InventoryItem {
  id: string
  name: string
  category: InventoryCategory
  quantity: number
  equipped: boolean
  usable: boolean
  summary: string
  effect_hint: string
}

export interface SceneHeaderData {
  time?: string
  clock?: string
  region?: string
  location?: string
  ambient?: string
}

export interface MessageSegment {
  type: 'narration' | 'dialogue' | 'system'
  speaker?: string | null
  text: string
  emotion?: string | null
  tts_cache_id?: string | null
}

export interface TokenUsage {
  prompt_tokens: number
  completion_tokens: number
  cached_tokens: number
}

export interface UIBlockOption {
  id: string
  label: string
  detail?: string
}

export interface UIBlockChoiceGroup {
  key: string
  title: string
  description?: string
  options: UIBlockOption[]
}

export interface UIBlockData {
  title?: string | null
  subtitle?: string | null
  notice?: string | null
  stats?: Array<{ label: string; value: string; progress?: number }>
  inputs?: Array<{ key: string; label: string; placeholder?: string; default_value?: string }>
  choice_groups?: UIBlockChoiceGroup[]
  actions?: Array<{ label: string; detail?: string }>
}

export interface ChatMessage {
  msg_id: string
  turn: number
  episode: number
  role: 'user' | 'assistant' | 'system'
  channel: 'ic' | 'ooc' | 'command' | 'system'
  ephemeral: boolean
  content: string
  raw_response?: string | null
  scene_header?: SceneHeaderData | null
  segments: MessageSegment[]
  ui_block?: UIBlockData | null
  state_patch?: Record<string, any> | null
  media_attachments: Array<Record<string, any>>
  slice_hits: string[]
  token_usage?: TokenUsage | null
  interrupted?: boolean
  created_at: string
}

export interface QuestItem {
  name: string
  status: string
  note: string
}

export interface SaveParsed {
  exists: boolean
  turn: number
  location: string
  time_label: string
  pc: {
    name: string
    attributes: Record<string, string>
    status: string[]
  }
  present_characters: string[]
  relationships: Array<Record<string, string>>
  situation: string
  scale_info: string
  has_inventory_section: boolean
}

export interface WardrobeData {
  wardrobe_markdown: string
  menu_markdown: string
  options: Array<{ label: string; description: string }>
}

export interface TokenEstimate {
  total_estimated_tokens: number
  stable_prefix_tokens: number
  dynamic_tail_tokens: number
}

export interface EpisodeSettings {
  soft_turn_limit: number
  hard_turn_limit: number
  tail_turns: number
  handoff_mode: 'confirm' | 'auto'
  summary_max_volumes: number
}

export interface TaskInfo {
  task_id: string
  kind: 'media' | 'tts' | 'compaction' | 'other'
  status: 'queued' | 'running' | 'done' | 'error' | 'cancelled'
  progress: number
  label: string
  result?: Record<string, any> | null
  error?: string | null
  created_at: string
  updated_at: string
}

export interface SearchHit {
  session_id: string
  episode: number
  turn: number
  msg_id: string
  role: string
  snippet: string
  full_excerpt: string
  created_at: string
}
