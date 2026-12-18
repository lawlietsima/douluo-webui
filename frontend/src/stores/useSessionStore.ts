import { defineStore } from 'pinia'
import { ref } from 'vue'
import { apiRequest, streamChatSSE } from '../api/client'
import type {
  ActiveState,
  ChatMessage,
  EpisodeSettings,
  TokenEstimate,
  TokenUsage,
  VolumeEntry,
} from '../types'
import { useArchiveStore } from './useArchiveStore'
import { useSettingsStore } from './useSettingsStore'
import { useSlotStore } from './useSlotStore'
import { useTaskStore } from './useTaskStore'

export interface ArchivedEpisodeBlock {
  episode: number
  session_id: string
  volume?: VolumeEntry | null
  messages: ChatMessage[]
}

export const useSessionStore = defineStore('session', () => {
  const active = ref<ActiveState | null>(null)
  const episodeSettings = ref<EpisodeSettings>({
    soft_turn_limit: 20,
    hard_turn_limit: 25,
    tail_turns: 3,
    handoff_mode: 'confirm',
    summary_max_volumes: 15,
  })
  const messages = ref<ChatMessage[]>([])
  const archivedEpisodes = ref<ArchivedEpisodeBlock[]>([])
  const loadingOlder = ref(false)
  const streaming = ref(false)
  const draftInput = ref('')
  const channel = ref<'ic' | 'ooc'>('ic')
  const oocEphemeral = ref(true)
  const recalledSnippets = ref<Array<{ label: string; text: string }>>([])
  const lastSliceHits = ref<string[]>([])
  const tokenEstimate = ref<TokenEstimate>({
    total_estimated_tokens: 0,
    stable_prefix_tokens: 0,
    dynamic_tail_tokens: 0,
  })
  const lastUsage = ref<TokenUsage | null>(null)
  const episodeHint = ref<'none' | 'soft_limit' | 'hard_limit'>('none')
  const scrollToBottomTick = ref(0)

  let abortCtrl: AbortController | null = null

  async function refreshAllState(options?: { preserveScroll?: boolean }) {
    const data = await apiRequest('/api/state')
    const archiveStore = useArchiveStore()
    const slotStore = useSlotStore()
    const settingsStore = useSettingsStore()

    archiveStore.hydrate(data)
    slotStore.hydrate(data)
    settingsStore.hydrateServices(data)

    active.value = data.active || null
    messages.value = data.messages || []
    archivedEpisodes.value = []
    if (data.token_estimate) tokenEstimate.value = data.token_estimate
    if (data.episode_settings) episodeSettings.value = data.episode_settings
    if ((active.value?.episode_turn ?? 0) < episodeSettings.value.soft_turn_limit) {
      episodeHint.value = 'none'
    }

    const lastAsst = [...messages.value].reverse().find((m) => m.role === 'assistant')
    lastSliceHits.value = lastAsst?.slice_hits || []
    lastUsage.value = lastAsst?.token_usage || null
    if (!options?.preserveScroll) {
      scrollToBottomTick.value += 1
    }
    return data
  }

  async function loadPreviousEpisode() {
    if (!active.value || loadingOlder.value) return false
    const lowestLoaded =
      archivedEpisodes.value.length > 0
        ? archivedEpisodes.value[0].episode
        : active.value.episode
    if (lowestLoaded <= 1) return false

    const targetEp = lowestLoaded - 1
    const sid = `ep_${String(targetEp).padStart(2, '0')}`
    loadingOlder.value = true
    try {
      const res = await apiRequest(`/api/sessions/${sid}`)
      archivedEpisodes.value = [
        {
          episode: targetEp,
          session_id: sid,
          volume: res.volume || null,
          messages: res.messages || [],
        },
        ...archivedEpisodes.value,
      ]
      return true
    } finally {
      loadingOlder.value = false
    }
  }

  function addRecalledSnippet(label: string, text: string) {
    if (!recalledSnippets.value.some((s) => s.text === text)) {
      recalledSnippets.value.push({ label, text })
    }
  }

  function removeRecalledSnippet(idx: number) {
    recalledSnippets.value.splice(idx, 1)
  }

  async function runLocalCommand(cmd: string, target = '') {
    const taskStore = useTaskStore()
    try {
      const q = target ? `?target=${encodeURIComponent(target)}` : ''
      const res = await apiRequest(`/api/commands/${encodeURIComponent(cmd)}${q}`)
      const cardMsg: ChatMessage = {
        msg_id: `cmd_${Date.now()}`,
        turn: active.value?.total_turn || 0,
        episode: active.value?.episode || 1,
        role: 'system',
        channel: 'command',
        ephemeral: true,
        content: res.markdown,
        segments: [],
        media_attachments: [],
        slice_hits: [],
        created_at: new Date().toISOString(),
      }
      messages.value.push(cardMsg)
      scrollToBottomTick.value += 1
    } catch (err: any) {
      taskStore.notify(err.message || '指令执行失败', 'error')
    }
  }

  async function sendMessage(overrideText?: string, overrideChannel?: 'ic' | 'ooc') {
    const content = (overrideText ?? draftInput.value).trim()
    if (!content || streaming.value) return

    const taskStore = useTaskStore()
    const archiveStore = useArchiveStore()
    const slotStore = useSlotStore()

    const useChannel = overrideChannel ?? channel.value
    const isEphemeral = useChannel === 'ooc' ? oocEphemeral.value : false

    if (overrideText === undefined) draftInput.value = ''

    const tempUserId = `u_${Date.now()}`
    const tempAsstId = `a_${Date.now()}`

    messages.value.push({
      msg_id: tempUserId,
      turn: (active.value?.total_turn || 0) + (useChannel === 'ic' ? 1 : 0),
      episode: active.value?.episode || 1,
      role: 'user',
      channel: useChannel,
      ephemeral: isEphemeral,
      content,
      segments: [],
      media_attachments: [],
      slice_hits: [],
      created_at: new Date().toISOString(),
    })

    const asstMsg: ChatMessage = {
      msg_id: tempAsstId,
      turn: (active.value?.total_turn || 0) + (useChannel === 'ic' ? 1 : 0),
      episode: active.value?.episode || 1,
      role: 'assistant',
      channel: useChannel,
      ephemeral: isEphemeral,
      content: '',
      segments: [],
      media_attachments: [],
      slice_hits: [],
      created_at: new Date().toISOString(),
    }
    messages.value.push(asstMsg)
    scrollToBottomTick.value += 1

    streaming.value = true
    abortCtrl = new AbortController()

    const recalls = recalledSnippets.value.map((r) => `[${r.label}] ${r.text}`)
    recalledSnippets.value = []

    try {
      await streamChatSSE(
        {
          content,
          channel: useChannel,
          ephemeral: isEphemeral,
          recalled_snippets: recalls,
        },
        {
          signal: abortCtrl.signal,
          onEvent: (event, data) => {
            if (event === 'meta') {
              const u = messages.value.find((m) => m.msg_id === tempUserId)
              if (u && data.user_msg_id) u.msg_id = data.user_msg_id
              if (data.msg_id) asstMsg.msg_id = data.msg_id
              if (data.slice_hits) {
                asstMsg.slice_hits = data.slice_hits
                lastSliceHits.value = data.slice_hits
              }
              if (data.token_estimate) tokenEstimate.value = data.token_estimate
            } else if (event === 'delta') {
              asstMsg.content += data.text || ''
            } else if (event === 'scene_header') {
              asstMsg.scene_header = data.scene_header || null
            } else if (event === 'segments') {
              if (typeof data.content === 'string') {
                asstMsg.content = data.content
              }
              asstMsg.segments = data.segments || []
            } else if (event === 'ui_block') {
              asstMsg.ui_block = data.ui_block || null
            } else if (event === 'state_patch') {
              asstMsg.state_patch = data
            } else if (event === 'media_event') {
              asstMsg.media_attachments.push(data)
            } else if (event === 'system_notice') {
              taskStore.notify(data.message, data.level === 'warning' ? 'warning' : 'info')
            } else if (event === 'episode_hint') {
              episodeHint.value = data.hint || 'none'
              if (data.hint === 'hard_limit') {
                taskStore.notify('已达本卷硬上限，正在自动生成结卷摘要…', 'warning')
                slotStore.requestCompaction().catch((e) => taskStore.notify(e.message, 'error'))
              } else if (data.hint === 'soft_limit') {
                taskStore.notify('已进入结卷软窗口，可在自然落幕处点击「归档并开新会话」。', 'info')
              }
            } else if (event === 'done') {
              if (data.token_usage) {
                asstMsg.token_usage = data.token_usage
                lastUsage.value = data.token_usage
              }
              if (typeof data.raw_response === 'string') {
                asstMsg.raw_response = data.raw_response
              }
            } else if (event === 'error') {
              taskStore.notify(data.message || '生成出错', 'error')
            }
          },
        },
      )
      await refreshAllState({ preserveScroll: true })
    } catch (err: any) {
      if (err.name === 'AbortError') {
        asstMsg.interrupted = true
        taskStore.notify('已中止生成', 'warning')
      } else if (err.status === 409) {
        archiveStore.conflicts = err.detail?.changed_files || ['跑团存档.md']
        messages.value = messages.value.filter(
          (m) => m.msg_id !== tempUserId && m.msg_id !== tempAsstId,
        )
      } else {
        taskStore.notify(err.message || '请求失败', 'error')
      }
    } finally {
      streaming.value = false
      abortCtrl = null
    }
  }

  function stopStreaming() {
    abortCtrl?.abort()
  }

  async function editMessage(msgId: string, content: string) {
    const res = await apiRequest(`/api/message/${msgId}/edit`, {
      method: 'POST',
      body: JSON.stringify({ content }),
    })
    if (res?.regenerate) {
      await refreshAllState()
      if (res.prompt_content) {
        await sendMessage(res.prompt_content, res.channel === 'ooc' ? 'ooc' : 'ic')
      }
      return { regenerated: true }
    }
    const target = messages.value.find((m) => m.msg_id === msgId)
    if (target) {
      target.content = typeof res?.content === 'string' ? res.content : content
      if (Array.isArray(res?.segments)) {
        target.segments = res.segments
      }
    }
    return { regenerated: false }
  }

  async function rollbackTo(msgId: string) {
    const taskStore = useTaskStore()
    await apiRequest(`/api/message/${msgId}/rollback`, { method: 'POST' })
    await refreshAllState()
    taskStore.notify('已回溯至该消息节点并还原档案快照', 'info')
  }

  async function regenerateFrom(msgId: string) {
    const res = await apiRequest(`/api/message/${msgId}/regen`, { method: 'POST' })
    await refreshAllState()
    if (res.prompt_content) {
      await sendMessage(res.prompt_content, res.channel === 'ooc' ? 'ooc' : 'ic')
    }
  }

  return {
    active,
    episodeSettings,
    messages,
    archivedEpisodes,
    loadingOlder,
    streaming,
    draftInput,
    channel,
    oocEphemeral,
    recalledSnippets,
    lastSliceHits,
    tokenEstimate,
    lastUsage,
    episodeHint,
    scrollToBottomTick,
    refreshAllState,
    loadPreviousEpisode,
    addRecalledSnippet,
    removeRecalledSnippet,
    runLocalCommand,
    sendMessage,
    stopStreaming,
    editMessage,
    rollbackTo,
    regenerateFrom,
  }
})
