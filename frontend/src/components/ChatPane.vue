<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import {
  ArrowUp,
  Bug,
  ChevronUp,
  Clock,
  Copy,
  Download,
  Film,
  Image as ImageIcon,
  Loader2,
  MapPin,
  Moon,
  Pencil,
  RotateCcw,
  Send,
  Square,
  Sun,
  Sunrise,
  Sunset,
  Trash2,
  Undo2,
  Volume2,
  Wind,
  X,
  ZoomIn,
} from 'lucide-vue-next'
import { useArchiveStore } from '../stores/useArchiveStore'
import { useSessionStore } from '../stores/useSessionStore'
import { useSettingsStore } from '../stores/useSettingsStore'
import { useSlotStore } from '../stores/useSlotStore'
import { useTaskStore } from '../stores/useTaskStore'
import { renderSafeMarkdown } from '../utils/markdown'
import InteractiveUIBlock from './InteractiveUIBlock.vue'
import SvgGameOrnament from './SvgGameOrnament.vue'
import type { ChatMessage, MessageSegment, SceneHeaderData } from '../types'

const emit = defineEmits<{
  (e: 'open-slots'): void
  (e: 'open-handoff-edit'): void
  (e: 'start-opening'): void
}>()

const archiveStore = useArchiveStore()
const sessionStore = useSessionStore()
const settingsStore = useSettingsStore()
const slotStore = useSlotStore()
const taskStore = useTaskStore()

const { save } = storeToRefs(archiveStore)
const { debugMode } = storeToRefs(settingsStore)
const { pendingMediaMap, replacingMediaMap } = storeToRefs(taskStore)
const {
  active,
  messages,
  archivedEpisodes,
  loadingOlder,
  streaming,
  draftInput,
  channel,
  oocEphemeral,
  recalledSnippets,
  scrollToBottomTick,
} = storeToRefs(sessionStore)

const scrollEl = ref<HTMLElement | null>(null)
const inspectMenuOpen = ref(false)
const cmdMenuOpen = ref(false)
const editingMsgId = ref<string | null>(null)
const editingText = ref('')
const expandedRawIds = ref<Record<string, boolean>>({})
const lightboxUrl = ref('')

function toggleRawResponse(msgId: string) {
  expandedRawIds.value[msgId] = !expandedRawIds.value[msgId]
}

async function copyRawResponse(text: string) {
  try {
    await navigator.clipboard.writeText(text)
    taskStore.notify('已复制原始响应', 'info')
  } catch {
    taskStore.notify('复制失败，请手动选中复制', 'warning')
  }
}

function getDebugPayload(msg: ChatMessage): string {
  if (msg.raw_response && msg.raw_response.trim()) {
    return msg.raw_response
  }
  const fallback: Record<string, any> = {
    note: '该历史消息在开启原始响应记录前生成，以下为已保存字段',
    content: msg.content,
  }
  if (msg.ui_block) fallback.ui_block = msg.ui_block
  if (msg.state_patch) fallback.state_patch = msg.state_patch
  return JSON.stringify(fallback, null, 2)
}

let pinnedToBottom = true
let suppressLoadOlder = false

async function scrollToBottom(force = false) {
  if (!force && !pinnedToBottom) return
  if (force) {
    pinnedToBottom = true
    suppressLoadOlder = true
  }
  await nextTick()
  const el = scrollEl.value
  if (!el) {
    if (force) suppressLoadOlder = false
    return
  }
  if (!force && !pinnedToBottom) return
  el.scrollTop = el.scrollHeight
  if (force) {
    requestAnimationFrame(() => {
      if (scrollEl.value && pinnedToBottom) {
        scrollEl.value.scrollTop = scrollEl.value.scrollHeight
      }
      suppressLoadOlder = false
    })
  }
}

watch(scrollToBottomTick, () => {
  scrollToBottom(true)
})

watch(
  () => {
    const last = messages.value[messages.value.length - 1]
    return [
      messages.value.length,
      last?.msg_id || '',
      last?.content.length || 0,
      last?.segments?.length || 0,
      Boolean(last?.ui_block),
      Boolean(last?.scene_header),
    ]
  },
  () => {
    scrollToBottom(false)
  },
)

onMounted(() => {
  if (messages.value.length > 0) {
    scrollToBottom(true)
  }
})

function isActiveStreamMsg(msg: ChatMessage, idx: number): boolean {
  return streaming.value && msg.role === 'assistant' && idx === messages.value.length - 1
}

function isHistoricalUiBlock(idx: number): boolean {
  return idx < messages.value.length - 1
}

async function onScroll() {
  const el = scrollEl.value
  if (!el) return
  const distToBottom = el.scrollHeight - el.scrollTop - el.clientHeight
  pinnedToBottom = distToBottom < 120
  syncActiveTurnFromScroll()
  if (
    !suppressLoadOlder &&
    el.scrollTop < 48 &&
    el.scrollHeight > el.clientHeight &&
    !loadingOlder.value
  ) {
    const prevHeight = el.scrollHeight
    const loaded = await sessionStore.loadPreviousEpisode()
    if (loaded) {
      await nextTick()
      if (scrollEl.value) {
        scrollEl.value.scrollTop = scrollEl.value.scrollHeight - prevHeight
      }
    }
  }
}

function handleKeydown(ev: KeyboardEvent) {
  if (ev.isComposing || ev.keyCode === 229) return
  if (ev.key === 'Enter' && !ev.shiftKey) {
    ev.preventDefault()
    sessionStore.sendMessage()
  }
}

function startEdit(msg: ChatMessage) {
  editingMsgId.value = msg.msg_id
  editingText.value = msg.content
}

function handleEditKeydown(ev: KeyboardEvent, msgId: string) {
  if (ev.key === 'Escape') {
    ev.preventDefault()
    editingMsgId.value = null
  } else if ((ev.ctrlKey || ev.metaKey) && ev.key === 'Enter') {
    ev.preventDefault()
    confirmEdit(msgId)
  }
}

async function confirmEdit(msgId: string) {
  const text = editingText.value.trim()
  if (!text) return
  const target = messages.value.find((m) => m.msg_id === msgId)
  if (target?.role === 'user' && sessionStore.streaming) {
    taskStore.notify('当前正在生成中，请先停止后再修改发送', 'warning')
    return
  }
  editingMsgId.value = null
  try {
    const res = await sessionStore.editMessage(msgId, text)
    if (!res?.regenerated) {
      taskStore.notify('消息已修改', 'info')
    }
  } catch (err: any) {
    taskStore.notify(err.message || '编辑失败', 'error')
  }
}

async function handleSaveQuick() {
  try {
    const meta = await slotStore.saveManualSlot()
    taskStore.notify(`已保存：${meta.slot_id}`, 'info')
  } catch (err: any) {
    taskStore.notify(err.message || '存档失败', 'error')
  }
}

async function handleMedia(kind: 'scene' | 'short_video') {
  const chars = save.value?.present_characters || []
  const lastAsst = [...messages.value].reverse().find((m) => m.role === 'assistant')
  await taskStore.triggerMedia(kind, chars, lastAsst?.content.slice(0, 140) || '', lastAsst?.msg_id)
}

const expandedMediaPrompts = ref<Record<string, boolean>>({})

function toggleMediaPrompts(msgId: string, idx: number) {
  const key = `${msgId}:${idx}`
  expandedMediaPrompts.value[key] = !expandedMediaPrompts.value[key]
}

function formatMediaDuration(ms?: number | null): string {
  if (typeof ms !== 'number' || !Number.isFinite(ms) || ms <= 0) return ''
  if (ms < 1000) return `${ms}ms`
  return `${(ms / 1000).toFixed(1)}s`
}

async function regenerateMedia(msg: ChatMessage, att: Record<string, any>, idx: number) {
  const replacePath = typeof att.asset_path === 'string' && att.asset_path ? att.asset_path : undefined
  const meta = att.request_meta
  if (meta && typeof meta === 'object') {
    await taskStore.triggerMedia(
      String(meta.kind || 'scene'),
      Array.isArray(meta.characters) ? meta.characters : [],
      String(meta.scene_summary || ''),
      msg.msg_id,
      String(meta.prompt_hint || ''),
      Boolean(meta.optimize_prompt),
      idx,
      replacePath,
    )
    return
  }
  const chars = save.value?.present_characters || []
  await taskStore.triggerMedia('scene', chars, msg.content.slice(0, 140) || '', msg.msg_id, '', false, idx, replacePath)
}

async function deleteMediaAttachment(msg: ChatMessage, att: Record<string, any>, idx: number) {
  const ok = await taskStore.confirm({
    title: '删除图片',
    message: '确认删除这张生成的图片吗？本地存档中的对应图片文件也会一并删除且无法恢复。',
    confirmText: '确认删除',
    cancelText: '取消',
    danger: true,
  })
  if (!ok) return
  try {
    const assetPath = typeof att.asset_path === 'string' && att.asset_path ? att.asset_path : undefined
    await taskStore.deleteMedia(msg.msg_id, idx, assetPath)
    if (lightboxUrl.value && lightboxUrl.value === att.asset_url) {
      lightboxUrl.value = ''
    }
  } catch (err: any) {
    taskStore.notify(err.message || '删除图片失败', 'error')
  }
}

function formatPatchSummary(patch: Record<string, any>, hasSceneHeader = false): string[] {
  const lines: string[] = []
  if (!hasSceneHeader && patch.location) lines.push(`地点：${patch.location}`)
  if (!hasSceneHeader && patch.time_label) lines.push(`时间：${patch.time_label}`)
  if (Array.isArray(patch.inventory_notes) && patch.inventory_notes.length) {
    lines.push(`物品：${patch.inventory_notes.join('，')}`)
  }
  // 支线台账补丁标签暂已注释
  // if (Array.isArray(patch.quest_updates) && patch.quest_updates.length) {
  //   lines.push(
  //     `支线：${patch.quest_updates.map((q: any) => `${q.name}(${q.status})`).join('，')}`,
  //   )
  // }
  return lines
}

function splitTimeClock(raw: string): { time: string; clock: string } {
  const s = raw.trim()
  const m = s.match(/^([^（(]+?)\s*[（(]([^）)]+)[）)]\s*$/)
  if (m) return { time: m[1].trim(), clock: m[2].trim() }
  return { time: s, clock: '' }
}

function splitRegionLocation(raw: string): { region: string; location: string } {
  const s = raw.trim()
  for (const sep of ['，', ',', '·']) {
    const idx = s.indexOf(sep)
    if (idx > 0 && idx <= 12 && idx < s.length - 1) {
      return {
        region: s.slice(0, idx).trim(),
        location: s.slice(idx + 1).trim(),
      }
    }
  }
  return { region: '', location: s }
}

function parseLegacySceneLine(line: string): SceneHeaderData | null {
  const s = line.trim()
  if (!s || s.length > 68) return null

  const diamond = s.match(/^◇\s*(.+?)\s*◇$/)
  if (diamond && diamond[1].includes('·')) {
    const parts = diamond[1]
      .split('·')
      .map((p) => p.trim())
      .filter(Boolean)
    if (parts.length >= 2) {
      const t = splitTimeClock(parts.slice(0, -1).join(' · '))
      const loc = splitRegionLocation(parts[parts.length - 1])
      return { time: t.time, clock: t.clock, region: loc.region, location: loc.location, ambient: '' }
    }
  }

  const shichen = s.match(
    /^([^。！？·|｜]{0,16}[子丑寅卯辰巳午未申酉戌亥]时(?:\s*[（(][^）)]{1,20}[）)])?)\s*[·|｜]\s*(.+)$/,
  )
  if (shichen) {
    const t = splitTimeClock(shichen[1])
    const loc = splitRegionLocation(shichen[2])
    return { time: t.time, clock: t.clock, region: loc.region, location: loc.location, ambient: '' }
  }

  const dayMatch = s.match(/^(第[^·。\n]{1,12}(?:年|日)[^·。\n]{0,12})\s*[·|｜]\s*(.+)$/)
  if (dayMatch) {
    const t = splitTimeClock(dayMatch[1])
    const loc = splitRegionLocation(dayMatch[2])
    return { time: t.time, clock: t.clock, region: loc.region, location: loc.location, ambient: '' }
  }

  return null
}

function resolveSceneView(msg: ChatMessage): {
  header: SceneHeaderData | null
  segments: MessageSegment[]
  content: string
} {
  const baseSegments = msg.segments || []
  const baseContent = msg.content || ''

  if (
    msg.scene_header &&
    (msg.scene_header.time || msg.scene_header.location || msg.scene_header.region)
  ) {
    return { header: msg.scene_header, segments: baseSegments, content: baseContent }
  }

  // Fallback for already-saved historical turns whose first line holds plain-text time · location
  if (baseSegments.length > 0 && baseSegments[0].type === 'narration') {
    const firstParsed = parseLegacySceneLine(baseSegments[0].text)
    if (firstParsed) {
      return {
        header: firstParsed,
        segments: baseSegments.slice(1),
        content: baseContent,
      }
    }
  }

  if (baseContent.trim()) {
    const lines = baseContent.split(/\r?\n/)
    const firstIdx = lines.findIndex((ln) => ln.trim().length > 0)
    if (firstIdx !== -1) {
      const firstParsed = parseLegacySceneLine(lines[firstIdx])
      if (firstParsed) {
        return {
          header: firstParsed,
          segments: baseSegments,
          content: lines.slice(firstIdx + 1).join('\n').trimStart(),
        }
      }
    }
  }

  return { header: null, segments: baseSegments, content: baseContent }
}

function hasAnySceneHeader(msg: ChatMessage): boolean {
  return Boolean(resolveSceneView(msg).header)
}

function sceneTimeTheme(time?: string): 'sunrise' | 'day' | 'sunset' | 'night' | 'default' {
  const t = (time || '').trim()
  if (/[寅卯]时|黎明|破晓|清晨|早/.test(t)) return 'sunrise'
  if (/[辰巳午未]时|正午|午间|上午|下午|白昼/.test(t)) return 'day'
  if (/[申酉]时|黄昏|傍晚|日落|夕阳/.test(t)) return 'sunset'
  if (/[戌亥子丑]时|夜|子夜|午夜|三更/.test(t)) return 'night'
  return 'default'
}

const SPEAKER_PALETTE = [
  '#007AFF',
  '#5856D6',
  '#AF52DE',
  '#D97706',
  '#0D9488',
  '#E11D48',
]

function speakerAccent(speaker: string | null | undefined): string {
  const s = (speaker || '').trim()
  if (!s) return SPEAKER_PALETTE[0]
  let hash = 0
  for (let i = 0; i < s.length; i++) {
    hash = (hash * 31 + s.charCodeAt(i)) >>> 0
  }
  return SPEAKER_PALETTE[hash % SPEAKER_PALETTE.length]
}

function speakLine(speaker: string | null | undefined, text: string, emotion?: string | null) {
  taskStore.speakDialogue(speaker || '角色', text, emotion)
}

interface NavTurnItem {
  id: string
  targetMsgId: string
  title: string
  body: string
  timeLabel: string
}

function cleanSnippet(raw: string, maxLen = 96): string {
  const s = (raw || '')
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/[#>*`_\[\]]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
  if (s.length <= maxLen) return s
  return `${s.slice(0, maxLen).trim()}…`
}

function formatMsgClock(iso?: string): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false })
}

const navTurns = computed<NavTurnItem[]>(() => {
  const allMsgs: ChatMessage[] = [
    ...archivedEpisodes.value.flatMap((ep) => ep.messages),
    ...messages.value,
  ]
  const items: NavTurnItem[] = []
  let i = 0
  while (i < allMsgs.length) {
    const cur = allMsgs[i]
    if (cur.role === 'user') {
      const next = allMsgs[i + 1]
      const hasReply = next && next.role !== 'user'
      const bodySrc = hasReply ? next.content : ''
      const clock =
        (hasReply && next.scene_header?.clock) ||
        formatMsgClock(cur.created_at) ||
        formatMsgClock(hasReply ? next.created_at : undefined)
      items.push({
        id: cur.msg_id,
        targetMsgId: cur.msg_id,
        title: cleanSnippet(cur.content, 48) || '行动指令',
        body: cleanSnippet(bodySrc, 96),
        timeLabel: clock,
      })
      i += hasReply ? 2 : 1
    } else {
      const hdr = cur.scene_header
      const fallbackTitle = hdr?.location
        ? `${hdr.time || '剧情'} · ${hdr.location}`
        : cur.role === 'system'
          ? '系统指令'
          : '开篇剧情'
      items.push({
        id: cur.msg_id,
        targetMsgId: cur.msg_id,
        title: fallbackTitle,
        body: cleanSnippet(cur.content, 96),
        timeLabel: hdr?.clock || formatMsgClock(cur.created_at),
      })
      i += 1
    }
  }
  return items
})

const activeTurnId = ref<string>('')
const hoveredTurnId = ref<string | null>(null)

function syncActiveTurnFromScroll() {
  const el = scrollEl.value
  if (!el || !navTurns.value.length) return
  const streamRect = el.getBoundingClientRect()
  const anchorY = streamRect.top + streamRect.height * 0.38
  let current = navTurns.value[0].id
  for (const turn of navTurns.value) {
    const node = el.querySelector(`[data-msg-id="${turn.targetMsgId}"]`) as HTMLElement | null
    if (!node) continue
    if (node.getBoundingClientRect().top <= anchorY) {
      current = turn.id
    } else {
      break
    }
  }
  activeTurnId.value = current
}

function jumpToTurn(targetMsgId: string) {
  const el = scrollEl.value
  if (!el) return
  const node = el.querySelector(`[data-msg-id="${targetMsgId}"]`) as HTMLElement | null
  if (!node) return
  pinnedToBottom = false
  activeTurnId.value = targetMsgId
  node.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

watch(
  () => navTurns.value.length,
  async () => {
    await nextTick()
    if (!activeTurnId.value && navTurns.value.length) {
      activeTurnId.value = navTurns.value[navTurns.value.length - 1].id
    }
    syncActiveTurnFromScroll()
  },
  { immediate: true },
)

const selectionMenu = ref<{
  visible: boolean
  x: number
  y: number
  placement: 'top' | 'bottom'
  text: string
  msgId?: string
}>({
  visible: false,
  x: 0,
  y: 0,
  placement: 'top',
  text: '',
  msgId: undefined,
})

function hideSelectionMenu() {
  if (selectionMenu.value.visible) {
    selectionMenu.value = { ...selectionMenu.value, visible: false, text: '' }
  }
}

function updateSelectionMenu() {
  const sel = window.getSelection()
  const stream = scrollEl.value
  if (!sel || sel.isCollapsed || !stream || sel.rangeCount === 0) {
    hideSelectionMenu()
    return
  }
  const text = sel.toString().trim()
  if (!text) {
    hideSelectionMenu()
    return
  }
  const range = sel.getRangeAt(0)
  const ancestor = range.commonAncestorContainer
  const el = ancestor.nodeType === Node.TEXT_NODE ? ancestor.parentElement : (ancestor as HTMLElement | null)
  if (!el || !stream.contains(el) || el.closest('input, textarea, .composer-area')) {
    hideSelectionMenu()
    return
  }
  const rect = range.getBoundingClientRect()
  if (!rect || (rect.width === 0 && rect.height === 0)) {
    hideSelectionMenu()
    return
  }
  const msgNode = el.closest('[data-msg-id]') as HTMLElement | null
  const fallbackAsst = [...messages.value].reverse().find((m) => m.role === 'assistant')?.msg_id
  const msgId = msgNode?.dataset.msgId || fallbackAsst

  const centerX = Math.min(Math.max(rect.left + rect.width / 2, 92), window.innerWidth - 92)
  const showBelow = rect.top < 78
  const posY = showBelow ? rect.bottom + 8 : rect.top - 8
  selectionMenu.value = {
    visible: true,
    x: centerX,
    y: posY,
    placement: showBelow ? 'bottom' : 'top',
    text,
    msgId,
  }
}

function handleGlobalPointerDown(e: MouseEvent) {
  const target = e.target as HTMLElement | null
  if (target?.closest('.selection-menu')) return
  hideSelectionMenu()
}

function handleLightboxKeydown(ev: KeyboardEvent) {
  if (ev.key === 'Escape' && lightboxUrl.value) {
    ev.preventDefault()
    ev.stopPropagation()
    lightboxUrl.value = ''
  }
}

onMounted(() => {
  document.addEventListener('mousedown', handleGlobalPointerDown)
  window.addEventListener('keydown', handleLightboxKeydown, true)
})

onUnmounted(() => {
  document.removeEventListener('mousedown', handleGlobalPointerDown)
  window.removeEventListener('keydown', handleLightboxKeydown, true)
})

async function triggerSelectionImage() {
  const promptText = selectionMenu.value.text.trim()
  const targetMsgId = selectionMenu.value.msgId
  hideSelectionMenu()
  window.getSelection()?.removeAllRanges()
  if (!promptText) return
  await taskStore.triggerMedia('scene', [], '', targetMsgId, promptText)
}

async function copySelectedText() {
  const text = selectionMenu.value.text
  hideSelectionMenu()
  window.getSelection()?.removeAllRanges()
  if (!text) return
  try {
    await navigator.clipboard.writeText(text)
    taskStore.notify('已复制选中文本', 'info')
  } catch {
    taskStore.notify('复制失败，请手动复制', 'warning')
  }
}
</script>

<template>
  <main class="chat-pane">
    <div class="chat-stream-wrap">
      <!-- Subtle rotating soul-astrolabe SVG backdrop -->
      <svg class="stage-astrolabe" viewBox="0 0 400 400" fill="none" aria-hidden="true">
        <circle cx="200" cy="200" r="188" stroke="currentColor" stroke-width="0.8" stroke-dasharray="4 6" />
        <circle cx="200" cy="200" r="146" stroke="currentColor" stroke-width="0.7" />
        <circle cx="200" cy="200" r="102" stroke="currentColor" stroke-width="0.7" stroke-dasharray="10 6" />
        <polygon points="200,12 222,178 388,200 222,222 200,388 178,222 12,200 178,178" stroke="currentColor" stroke-width="0.7" />
        <polygon points="67,67 190,174 333,67 226,190 333,333 210,226 67,333 174,210" stroke="currentColor" stroke-width="0.5" opacity="0.6" />
      </svg>
      <div
        ref="scrollEl"
        class="chat-stream"
        @scroll="onScroll"
        @mouseup="updateSelectionMenu"
        @keyup="updateSelectionMenu"
      >
      <div v-if="(active?.episode || 1) > 1 && archivedEpisodes.every((e) => e.episode > 1)" class="load-older-bar">
        <button class="ios-btn" :disabled="loadingOlder" @click="sessionStore.loadPreviousEpisode()">
          <ArrowUp :size="13" :stroke-width="1.75" aria-hidden="true" />
          <span>{{ loadingOlder ? '加载上一卷…' : '加载上一卷原文' }}</span>
        </button>
      </div>

      <!-- Archived Previous Episodes (Read-only) -->
      <template v-for="epBlock in archivedEpisodes" :key="epBlock.session_id">
        <article
          v-for="msg in epBlock.messages"
          :key="msg.msg_id"
          :data-msg-id="msg.msg_id"
          class="msg-block archived"
          :class="[`role-${msg.role}`, `ch-${msg.channel}`]"
        >
          <div v-if="msg.role === 'user'" class="user-bubble">
            <span v-if="msg.channel === 'ooc'" class="ch-badge">OOC</span>
            <div class="bubble-text">{{ msg.content }}</div>
          </div>
          <div v-else class="asst-card">
            <div
              v-if="resolveSceneView(msg).header"
              class="scene-header-banner"
              :class="`tone-${sceneTimeTheme(resolveSceneView(msg).header?.time)}`"
            >
              <div
                v-if="resolveSceneView(msg).header?.time || resolveSceneView(msg).header?.clock"
                class="sh-time-pill"
              >
                <Sunrise v-if="sceneTimeTheme(resolveSceneView(msg).header?.time) === 'sunrise'" :size="13" :stroke-width="2" aria-hidden="true" />
                <Sun v-else-if="sceneTimeTheme(resolveSceneView(msg).header?.time) === 'day'" :size="13" :stroke-width="2" aria-hidden="true" />
                <Sunset v-else-if="sceneTimeTheme(resolveSceneView(msg).header?.time) === 'sunset'" :size="13" :stroke-width="2" aria-hidden="true" />
                <Moon v-else-if="sceneTimeTheme(resolveSceneView(msg).header?.time) === 'night'" :size="13" :stroke-width="2" aria-hidden="true" />
                <Clock v-else :size="13" :stroke-width="2" aria-hidden="true" />
                <span v-if="resolveSceneView(msg).header?.time" class="sh-time-label">{{ resolveSceneView(msg).header?.time }}</span>
                <span v-if="resolveSceneView(msg).header?.clock" class="sh-clock">{{ resolveSceneView(msg).header?.clock }}</span>
              </div>
              <span
                v-if="(resolveSceneView(msg).header?.time || resolveSceneView(msg).header?.clock) && (resolveSceneView(msg).header?.region || resolveSceneView(msg).header?.location)"
                class="sh-divider"
                aria-hidden="true"
              />
              <div
                v-if="resolveSceneView(msg).header?.region || resolveSceneView(msg).header?.location"
                class="sh-location"
              >
                <MapPin :size="13" :stroke-width="1.9" class="sh-pin" aria-hidden="true" />
                <span v-if="resolveSceneView(msg).header?.region" class="sh-region">{{ resolveSceneView(msg).header?.region }}</span>
                <span v-if="resolveSceneView(msg).header?.region && resolveSceneView(msg).header?.location" class="sh-dot">·</span>
                <span v-if="resolveSceneView(msg).header?.location" class="sh-place">{{ resolveSceneView(msg).header?.location }}</span>
              </div>
              <div v-if="resolveSceneView(msg).header?.ambient" class="sh-ambient">
                <Wind :size="12" :stroke-width="1.8" aria-hidden="true" />
                <span>{{ resolveSceneView(msg).header?.ambient }}</span>
              </div>
            </div>

            <template v-if="resolveSceneView(msg).segments.length">
              <div v-for="(seg, idx) in resolveSceneView(msg).segments" :key="idx" class="seg-item">
                <div
                  v-if="seg.type === 'dialogue'"
                  class="dialogue-row"
                  :style="{ '--spk-color': speakerAccent(seg.speaker) }"
                >
                  <div class="dialogue-content">
                    <span class="speaker-badge">{{ seg.speaker }}</span>
                    <span class="dialogue-text">「{{ seg.text }}」</span>
                  </div>
                  <button
                    class="tts-btn"
                    title="朗读（配音预留）"
                    aria-label="朗读对白"
                    @click="speakLine(seg.speaker, seg.text, seg.emotion)"
                  >
                    <Volume2 :size="13" :stroke-width="1.75" aria-hidden="true" />
                  </button>
                </div>
                <div v-else class="narration-para md-body" v-html="renderSafeMarkdown(seg.text)" />
              </div>
            </template>
            <div v-else class="md-body" v-html="renderSafeMarkdown(resolveSceneView(msg).content)" />
            <div v-if="debugMode" class="asst-footer">
              <span class="turn-stamp">T{{ msg.turn }}</span>
              <div class="asst-actions">
                <button
                  class="mini-action"
                  :class="{ 'debug-active': expandedRawIds[msg.msg_id] }"
                  title="查看模型原始响应"
                  @click="toggleRawResponse(msg.msg_id)"
                >
                  <Bug :size="12" :stroke-width="1.75" aria-hidden="true" />
                  <span>原始响应</span>
                </button>
              </div>
            </div>
            <div v-if="debugMode && expandedRawIds[msg.msg_id]" class="debug-raw-box">
              <div class="debug-raw-head">
                <span>
                  {{ msg.raw_response ? `原始响应 · ${msg.raw_response.length} 字符` : '原始响应（旧消息回退视图）' }}
                </span>
                <button class="mini-action" title="复制原始响应" @click="copyRawResponse(getDebugPayload(msg))">
                  <Copy :size="12" :stroke-width="1.75" aria-hidden="true" />
                  <span>复制</span>
                </button>
              </div>
              <pre class="debug-raw-pre">{{ getDebugPayload(msg) }}</pre>
            </div>
          </div>
        </article>

        <div class="episode-divider">
          <span class="div-line" />
          <span class="div-label">
            第 {{ epBlock.episode }} 卷已自动存档（{{ epBlock.volume?.turn_range || '' }}
            {{ epBlock.volume?.title ? `· ${epBlock.volume.title}` : '' }}） · 已开启新会话
          </span>
          <button class="div-link" @click="emit('open-handoff-edit')">查看/微调纪要</button>
          <span class="div-line" />
        </div>
      </template>

      <!-- Current Episode Divider if episode > 1 and no older episodes loaded yet -->
      <div v-if="(active?.episode || 1) > 1 && archivedEpisodes.length === 0" class="episode-divider">
        <span class="div-line" />
        <span class="div-label">第 {{ active?.episode }} 卷会话</span>
        <button class="div-link" @click="emit('open-handoff-edit')">查看/微调上卷纪要</button>
        <span class="div-line" />
      </div>

      <!-- Empty Fresh Save Guided Opening Button -->
      <div
        v-if="messages.length === 0 && archivedEpisodes.length === 0"
        class="opening-card ios-card"
      >
        <div class="opening-title">当前为空白新档（第 1 卷 · T0）</div>
        <button
          class="ios-btn ios-btn-primary"
          :disabled="streaming"
          @click="emit('start-opening')"
        >
          开始游戏
        </button>
      </div>

      <!-- Active Episode Messages -->
      <article
        v-for="(msg, msgIdx) in messages"
        :key="msg.msg_id"
        :data-msg-id="msg.msg_id"
        class="msg-block"
        :class="[`role-${msg.role}`, `ch-${msg.channel}`]"
      >
        <!-- Local 0-Token Command Card -->
        <div v-if="msg.role === 'system'" class="ios-card cmd-card">
          <div class="cmd-meta">本地直出 · 0 Token</div>
          <div class="md-body" v-html="renderSafeMarkdown(msg.content)" />
        </div>

        <!-- User Bubble -->
        <div v-else-if="msg.role === 'user'" class="user-row">
          <div v-if="editingMsgId !== msg.msg_id" class="msg-hover-actions">
            <button class="mini-action" title="重生成" @click="sessionStore.regenerateFrom(msg.msg_id)">
              <RotateCcw :size="12" :stroke-width="1.75" aria-hidden="true" />
            </button>
            <button class="mini-action" title="编辑" @click="startEdit(msg)">
              <Pencil :size="12" :stroke-width="1.75" aria-hidden="true" />
            </button>
            <button class="mini-action" title="回溯到此" @click="sessionStore.rollbackTo(msg.msg_id)">
              <Undo2 :size="12" :stroke-width="1.75" aria-hidden="true" />
            </button>
          </div>
          <div v-if="editingMsgId === msg.msg_id" class="inline-edit-card">
            <textarea
              v-model="editingText"
              rows="3"
              class="edit-textarea"
              autofocus
              @keydown="handleEditKeydown($event, msg.msg_id)"
            />
            <div class="edit-footer">
              <span class="edit-hint">Esc 取消 · Ctrl+Enter 保存并发送</span>
              <div class="edit-btns">
                <button class="ios-btn" @click="editingMsgId = null">取消</button>
                <button class="ios-btn ios-btn-primary" @click="confirmEdit(msg.msg_id)">保存并发送</button>
              </div>
            </div>
          </div>
          <div v-else class="user-bubble">
            <span v-if="msg.channel === 'ooc'" class="ch-badge">OOC</span>
            <div class="bubble-text">{{ msg.content }}</div>
          </div>
        </div>

        <!-- Assistant Narrative + Dialogue Segments + State Patch + Media -->
        <div v-else class="asst-wrapper">
          <!-- Compact iOS Typing Bubble before first token arrives -->
          <div
            v-if="isActiveStreamMsg(msg, msgIdx) && !msg.content.trim() && !msg.scene_header"
            class="typing-pill"
            role="status"
            aria-label="正在生成"
          >
            <span class="typing-dots" aria-hidden="true">
              <i /><i /><i />
            </span>
            <span class="typing-label">推演中</span>
          </div>

          <div v-else class="asst-card" :class="{ streaming: isActiveStreamMsg(msg, msgIdx), 'is-latest': msgIdx === messages.length - 1 }">
            <SvgGameOrnament variant="corners" :active="isActiveStreamMsg(msg, msgIdx) || msgIdx === messages.length - 1" />
            <SvgGameOrnament
              v-if="isActiveStreamMsg(msg, msgIdx) || msgIdx === messages.length - 1"
              variant="flame-border"
              :active="isActiveStreamMsg(msg, msgIdx)"
            />
            <div v-if="editingMsgId === msg.msg_id" class="inline-edit-card asst-edit">
              <textarea
                v-model="editingText"
                rows="6"
                class="edit-textarea"
                autofocus
                @keydown="handleEditKeydown($event, msg.msg_id)"
              />
              <div class="edit-footer">
                <span class="edit-hint">Esc 取消 · Ctrl+Enter 保存</span>
                <div class="edit-btns">
                  <button class="ios-btn" @click="editingMsgId = null">取消</button>
                  <button class="ios-btn ios-btn-primary" @click="confirmEdit(msg.msg_id)">保存</button>
                </div>
              </div>
            </div>

            <template v-else>
              <!-- Structured Scene Time & Location Banner -->
              <div
                v-if="resolveSceneView(msg).header"
                class="scene-header-banner"
                :class="`tone-${sceneTimeTheme(resolveSceneView(msg).header?.time)}`"
              >
                <div
                  v-if="resolveSceneView(msg).header?.time || resolveSceneView(msg).header?.clock"
                  class="sh-time-pill"
                >
                  <Sunrise v-if="sceneTimeTheme(resolveSceneView(msg).header?.time) === 'sunrise'" :size="13" :stroke-width="2" aria-hidden="true" />
                  <Sun v-else-if="sceneTimeTheme(resolveSceneView(msg).header?.time) === 'day'" :size="13" :stroke-width="2" aria-hidden="true" />
                  <Sunset v-else-if="sceneTimeTheme(resolveSceneView(msg).header?.time) === 'sunset'" :size="13" :stroke-width="2" aria-hidden="true" />
                  <Moon v-else-if="sceneTimeTheme(resolveSceneView(msg).header?.time) === 'night'" :size="13" :stroke-width="2" aria-hidden="true" />
                  <Clock v-else :size="13" :stroke-width="2" aria-hidden="true" />
                  <span v-if="resolveSceneView(msg).header?.time" class="sh-time-label">{{ resolveSceneView(msg).header?.time }}</span>
                  <span v-if="resolveSceneView(msg).header?.clock" class="sh-clock">{{ resolveSceneView(msg).header?.clock }}</span>
                </div>
                <span
                  v-if="(resolveSceneView(msg).header?.time || resolveSceneView(msg).header?.clock) && (resolveSceneView(msg).header?.region || resolveSceneView(msg).header?.location)"
                  class="sh-divider"
                  aria-hidden="true"
                />
                <div
                  v-if="resolveSceneView(msg).header?.region || resolveSceneView(msg).header?.location"
                  class="sh-location"
                >
                  <MapPin :size="13" :stroke-width="1.9" class="sh-pin" aria-hidden="true" />
                  <span v-if="resolveSceneView(msg).header?.region" class="sh-region">{{ resolveSceneView(msg).header?.region }}</span>
                  <span v-if="resolveSceneView(msg).header?.region && resolveSceneView(msg).header?.location" class="sh-dot">·</span>
                  <span v-if="resolveSceneView(msg).header?.location" class="sh-place">{{ resolveSceneView(msg).header?.location }}</span>
                </div>
                <div v-if="resolveSceneView(msg).header?.ambient" class="sh-ambient">
                  <Wind :size="12" :stroke-width="1.8" aria-hidden="true" />
                  <span>{{ resolveSceneView(msg).header?.ambient }}</span>
                </div>
              </div>

              <template v-if="resolveSceneView(msg).segments.length">
                <div v-for="(seg, idx) in resolveSceneView(msg).segments" :key="idx" class="seg-item">
                  <div
                    v-if="seg.type === 'dialogue'"
                    class="dialogue-row"
                    :style="{ '--spk-color': speakerAccent(seg.speaker) }"
                  >
                    <div class="dialogue-content">
                      <span class="speaker-badge">{{ seg.speaker }}</span>
                      <span class="dialogue-text">「{{ seg.text }}」</span>
                    </div>
                    <button
                      class="tts-btn"
                      title="朗读（配音预留）"
                      aria-label="朗读对白"
                      @click="speakLine(seg.speaker, seg.text, seg.emotion)"
                    >
                      <Volume2 :size="13" :stroke-width="1.75" aria-hidden="true" />
                    </button>
                  </div>
                  <div v-else class="narration-para md-body" v-html="renderSafeMarkdown(seg.text)" />
                </div>
              </template>

              <div
                v-else-if="resolveSceneView(msg).content.trim()"
                class="md-body"
                v-html="renderSafeMarkdown(resolveSceneView(msg).content)"
              />

              <SvgGameOrnament v-if="msg.ui_block" variant="divider" />
            </template>

            <!-- Structured Interactive UI Card (choices, character creation, actions) -->
            <InteractiveUIBlock
              v-if="msg.ui_block && editingMsgId !== msg.msg_id"
              :block="msg.ui_block"
              :flush="!msg.content || !msg.content.trim()"
              :disabled="streaming || isHistoricalUiBlock(msgIdx)"
              :readonly="isHistoricalUiBlock(msgIdx)"
              @send="(text) => sessionStore.sendMessage(text, 'ic')"
              @fill="(text) => { draftInput = text }"
            />

            <!-- State Patch Delta Bar -->
            <div
              v-if="msg.state_patch && formatPatchSummary(msg.state_patch, hasAnySceneHeader(msg)).length"
              class="patch-bar"
            >
              <span
                v-for="line in formatPatchSummary(msg.state_patch, hasAnySceneHeader(msg))"
                :key="line"
                class="patch-chip"
              >
                {{ line }}
              </span>
            </div>

            <!-- Reserved Media Attachments & In-Chat Loading -->
            <div v-if="pendingMediaMap[msg.msg_id]" class="media-loading-card">
              <Loader2 :size="16" class="spin-icon" aria-hidden="true" />
              <span>{{ pendingMediaMap[msg.msg_id] }}</span>
            </div>
            <div v-for="(att, i) in msg.media_attachments || []" :key="i" class="media-slot">
              <div v-if="replacingMediaMap[`${msg.msg_id}:${i}`]" class="media-loading-card">
                <Loader2 :size="16" class="spin-icon" aria-hidden="true" />
                <span>{{ replacingMediaMap[`${msg.msg_id}:${i}`] }}</span>
              </div>
              <template v-else-if="att.status === 'done' && att.asset_url && !String(att.mime_type).startsWith('video')">
                <div class="media-thumb-wrap">
                  <button
                    type="button"
                    class="media-thumb-btn"
                    title="点击放大查看"
                    @click="lightboxUrl = att.asset_url"
                  >
                    <img
                      :src="att.asset_url"
                      class="media-img"
                      alt="剧情媒体"
                    />
                  </button>
                  <div class="media-hover-actions">
                    <button
                      type="button"
                      class="media-action-pill"
                      title="使用相同参数重新生成"
                      @click.stop="regenerateMedia(msg, att, i)"
                    >
                      <RotateCcw :size="12" aria-hidden="true" />
                      <span>重新生成</span>
                    </button>
                    <button
                      v-if="debugMode && (att.positive_prompt || att.negative_prompt !== undefined)"
                      type="button"
                      class="media-action-pill"
                      title="查看本次出图正反向提示词"
                      @click.stop="toggleMediaPrompts(msg.msg_id, i)"
                    >
                      <Code2 :size="12" aria-hidden="true" />
                      <span>{{ expandedMediaPrompts[`${msg.msg_id}:${i}`] ? '收起提示词' : '提示词' }}</span>
                    </button>
                    <button
                      type="button"
                      class="media-action-pill"
                      title="点击放大查看"
                      @click.stop="lightboxUrl = att.asset_url"
                    >
                      <ZoomIn :size="12" aria-hidden="true" />
                      <span>放大</span>
                    </button>
                    <button
                      type="button"
                      class="media-action-pill media-action-pill--danger"
                      title="删除此图片（同步删除本地文件）"
                      @click.stop="deleteMediaAttachment(msg, att, i)"
                    >
                      <Trash2 :size="12" aria-hidden="true" />
                      <span>删除</span>
                    </button>
                  </div>
                </div>
                <div v-if="att.duration_ms || att.created_at" class="media-meta-bar">
                  <span v-if="att.duration_ms" class="media-meta-item">
                    生成耗时 {{ formatMediaDuration(att.duration_ms) }}
                  </span>
                  <span v-if="att.created_at" class="media-meta-item">
                    {{ att.created_at }}
                  </span>
                </div>
                <div
                  v-if="debugMode && expandedMediaPrompts[`${msg.msg_id}:${i}`]"
                  class="media-debug-prompts"
                >
                  <div class="mdp-header">
                    <span class="mdp-title">出图提示词</span>
                    <button
                      type="button"
                      class="mdp-collapse-btn"
                      title="收起提示词"
                      @click="toggleMediaPrompts(msg.msg_id, i)"
                    >
                      <ChevronUp :size="12" aria-hidden="true" />
                      <span>收起提示词</span>
                    </button>
                  </div>
                  <div class="mdp-row">
                    <span class="mdp-label">原始提示词（优化前）：</span>
                    <pre class="mdp-text">{{ att.raw_prompt || att.request_meta?.prompt_hint || '(空 — 仅结合当前场景)' }}</pre>
                  </div>
                  <div class="mdp-row">
                    <span class="mdp-label">正向提示词（优化后）：</span>
                    <pre class="mdp-text">{{ att.positive_prompt || '(无)' }}</pre>
                  </div>
                  <div class="mdp-row">
                    <span class="mdp-label">负向提示词：</span>
                    <pre class="mdp-text">{{ att.negative_prompt || '(空)' }}</pre>
                  </div>
                </div>
              </template>
              <video
                v-else-if="att.status === 'done' && att.asset_url"
                :src="att.asset_url"
                controls
                class="media-video"
              />
              <span v-else class="media-disabled">{{ att.message || '出图/出片服务未配置' }}</span>
            </div>

            <div v-if="isActiveStreamMsg(msg, msgIdx)" class="stream-footer">
              <span class="stream-dot" aria-hidden="true" />
              <span>生成中</span>
            </div>
            <div v-else class="asst-footer">
              <span class="turn-stamp">T{{ msg.turn }}</span>
              <div class="asst-actions">
                <button
                  v-if="debugMode"
                  class="mini-action"
                  :class="{ 'debug-active': expandedRawIds[msg.msg_id] }"
                  title="查看模型原始响应"
                  @click="toggleRawResponse(msg.msg_id)"
                >
                  <Bug :size="12" :stroke-width="1.75" aria-hidden="true" />
                  <span>原始响应</span>
                </button>
                <button class="mini-action" title="编辑" @click="startEdit(msg)">
                  <Pencil :size="12" :stroke-width="1.75" aria-hidden="true" />
                  <span>编辑</span>
                </button>
                <button class="mini-action" title="重生成" @click="sessionStore.regenerateFrom(msg.msg_id)">
                  <RotateCcw :size="12" :stroke-width="1.75" aria-hidden="true" />
                  <span>重生成</span>
                </button>
                <button class="mini-action" title="回溯到此" @click="sessionStore.rollbackTo(msg.msg_id)">
                  <Undo2 :size="12" :stroke-width="1.75" aria-hidden="true" />
                  <span>回溯</span>
                </button>
              </div>
            </div>

            <div v-if="debugMode && !isActiveStreamMsg(msg, msgIdx) && expandedRawIds[msg.msg_id]" class="debug-raw-box">
              <div class="debug-raw-head">
                <span>
                  {{ msg.raw_response ? `原始响应 · ${msg.raw_response.length} 字符` : '原始响应（旧消息回退视图）' }}
                </span>
                <button class="mini-action" title="复制原始响应" @click="copyRawResponse(getDebugPayload(msg))">
                  <Copy :size="12" :stroke-width="1.75" aria-hidden="true" />
                  <span>复制</span>
                </button>
              </div>
              <pre class="debug-raw-pre">{{ getDebugPayload(msg) }}</pre>
            </div>
          </div>
        </div>
      </article>
    </div>

    <!-- Turn Quick-Navigation Dot Rail -->
    <nav
      v-if="navTurns.length >= 2"
      class="turn-nav-rail"
      aria-label="对话轮次快速定位"
      @mouseleave="hoveredTurnId = null"
    >
      <div
        v-for="(turn, idx) in navTurns"
        :key="turn.id"
        class="turn-nav-item"
        @mouseenter="hoveredTurnId = turn.id"
      >
        <button
          type="button"
          class="turn-dot-btn"
          :class="{ active: activeTurnId === turn.id, hovered: hoveredTurnId === turn.id }"
          :aria-label="`跳转到第 ${idx + 1} 轮：${turn.title}`"
          @click="jumpToTurn(turn.targetMsgId)"
        >
          <span class="turn-dot" />
        </button>

        <div v-if="hoveredTurnId === turn.id" class="turn-hover-card" role="tooltip">
          <div class="thc-title">{{ turn.title }}</div>
          <div v-if="turn.body" class="thc-body">{{ turn.body }}</div>
          <div class="thc-footer">
            <span>{{ idx + 1 }} / {{ navTurns.length }}</span>
            <span v-if="turn.timeLabel">{{ turn.timeLabel }}</span>
          </div>
        </div>
      </div>
    </nav>
    </div>

    <!-- Selection Floating Menu -->
    <div
      v-if="selectionMenu.visible"
      class="selection-menu"
      :class="`place-${selectionMenu.placement}`"
      :style="{ left: `${selectionMenu.x}px`, top: `${selectionMenu.y}px` }"
      role="toolbar"
      aria-label="选中文本操作"
    >
      <button type="button" class="sel-btn primary" @click="triggerSelectionImage">
        <ImageIcon :size="13" :stroke-width="2" aria-hidden="true" />
        <span>出图</span>
      </button>
      <span class="sel-divider" aria-hidden="true" />
      <button type="button" class="sel-btn" @click="copySelectedText">
        <Copy :size="13" :stroke-width="1.8" aria-hidden="true" />
        <span>复制</span>
      </button>
    </div>

    <!-- Quick Commands + Composer -->
    <footer class="composer-area">
      <!-- Recalled Snippets Bar -->
      <div v-if="recalledSnippets.length" class="recall-bar">
        <span v-for="(r, idx) in recalledSnippets" :key="idx" class="recall-chip">
          <span>召回：{{ r.label }}</span>
          <button class="chip-x" aria-label="移除召回" @click="sessionStore.removeRecalledSnippet(idx)">
            <X :size="11" :stroke-width="2" aria-hidden="true" />
          </button>
        </span>
      </div>

      <!-- Input Box -->
      <div class="composer-card ios-card">
        <SvgGameOrnament variant="corners" :active="!!draftInput.trim()" />
        <SvgGameOrnament variant="flame-border" :active="!!draftInput.trim()" />
        <textarea
          v-model="draftInput"
          class="composer-input"
          rows="2"
          :placeholder="channel === 'ic' ? '输入行动或对白（Enter 发送，Shift+Enter 换行）' : '输入场外指令（Enter 发送，Shift+Enter 换行）'"
          @keydown="handleKeydown"
        />
        <div class="composer-toolbar">
          <div class="mode-controls">
            <div class="ios-segmented">
              <button :class="{ active: channel === 'ic' }" @click="channel = 'ic'">IC</button>
              <button :class="{ active: channel === 'ooc' }" @click="channel = 'ooc'">OOC</button>
            </div>
            <label v-if="channel === 'ooc'" class="ephemeral-check">
              <input v-model="oocEphemeral" type="checkbox" />
              <span>阅后即焚</span>
            </label>
            <div class="cmd-menu-wrap">
              <button type="button" class="q-pill" @click="cmdMenuOpen = !cmdMenuOpen">
                <span>快捷指令 ▾</span>
              </button>
              <div v-if="cmdMenuOpen" class="cmd-popover ios-card">
                <div class="cmd-pop-grid">
                  <button class="pop-item" @click="cmdMenuOpen = false; sessionStore.runLocalCommand('面板')">面板</button>
                  <button class="pop-item" @click="cmdMenuOpen = false; sessionStore.runLocalCommand('局势')">局势</button>
                  <button class="pop-item" @click="cmdMenuOpen = false; sessionStore.runLocalCommand('情缘')">情缘</button>
                  <button class="pop-item" @click="cmdMenuOpen = false; sessionStore.runLocalCommand('尺度')">尺度</button>
                  <button class="pop-item" @click="cmdMenuOpen = false; sessionStore.runLocalCommand('查衣柜')">查衣柜</button>
                  <button class="pop-item" @click="cmdMenuOpen = false; sessionStore.runLocalCommand('帮助')">帮助</button>
                </div>
                <div v-if="save?.present_characters?.length" class="cmd-pop-sep">查看在场角色</div>
                <div v-if="save?.present_characters?.length" class="cmd-pop-grid">
                  <button
                    v-for="ch in save.present_characters"
                    :key="ch"
                    class="pop-item"
                    @click="cmdMenuOpen = false; sessionStore.runLocalCommand('查看', ch)"
                  >
                    {{ ch }}
                  </button>
                </div>
              </div>
            </div>
            <button type="button" class="q-pill" @click="draftInput = '换衣 '">换衣</button>
            <button type="button" class="q-pill" @click="handleMedia('scene')">
              <ImageIcon :size="12" :stroke-width="1.75" aria-hidden="true" />
              <span>出图</span>
            </button>
            <button type="button" class="q-pill" @click="handleMedia('short_video')">
              <Film :size="12" :stroke-width="1.75" aria-hidden="true" />
              <span>出片</span>
            </button>
          </div>

          <button
            v-if="streaming"
            class="ios-btn ios-btn-danger"
            @click="sessionStore.stopStreaming()"
          >
            <Square :size="13" :stroke-width="2" aria-hidden="true" />
            <span>中止</span>
          </button>
          <button
            v-else
            class="ios-btn ios-btn-primary"
            :disabled="!draftInput.trim()"
            @click="sessionStore.sendMessage()"
          >
            <Send :size="13" :stroke-width="1.75" aria-hidden="true" />
            <span>发送</span>
          </button>
        </div>
      </div>
    </footer>

    <!-- Lightbox Modal -->
    <div v-if="lightboxUrl" class="lightbox-backdrop" @click.self="lightboxUrl = ''">
      <div class="lightbox-content">
        <div class="lightbox-toolbar">
          <a :href="lightboxUrl" download class="lb-btn primary">
            <Download :size="14" aria-hidden="true" />
            <span>下载原图</span>
          </a>
          <button type="button" class="lb-btn" @click="lightboxUrl = ''">
            <X :size="14" aria-hidden="true" />
            <span>关闭</span>
          </button>
        </div>
        <img :src="lightboxUrl" class="lightbox-img" alt="高清大图预览" />
      </div>
    </div>
  </main>
</template>

<style scoped>
.chat-pane {
  height: 100%;
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  background: var(--stage-bg);
  min-width: 0;
}
.chat-stream-wrap {
  position: relative;
  flex: 1 1 0%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.stage-astrolabe {
  position: absolute;
  top: 50%;
  left: 50%;
  width: min(620px, 76%);
  height: min(620px, 76%);
  transform: translate(-50%, -50%);
  color: var(--ios-accent);
  opacity: 0.045;
  pointer-events: none;
  z-index: 0;
  animation: astrolabeSpin 110s linear infinite;
}
@keyframes astrolabeSpin {
  from {
    transform: translate(-50%, -50%) rotate(0deg);
  }
  to {
    transform: translate(-50%, -50%) rotate(360deg);
  }
}
.chat-stream {
  position: relative;
  z-index: 1;
  flex: 1 1 0%;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 22px 42px 24px 28px;
  display: flex;
  flex-direction: column;
  gap: 20px;
}
.chat-stream > .msg-block,
.chat-stream > .episode-divider,
.chat-stream > .load-older-bar,
.chat-stream > .opening-card {
  width: 100%;
  max-width: 820px;
  margin-left: auto;
  margin-right: auto;
}
.turn-nav-rail {
  position: absolute;
  right: 10px;
  top: 50%;
  transform: translateY(-50%);
  z-index: 20;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 3px;
  max-height: 72%;
  padding: 8px 3px;
  border-radius: var(--radius-pill);
  background: var(--ios-surface-elevated);
  border: 1px solid var(--ios-separator);
}
.turn-nav-item {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
}
.turn-dot-btn {
  width: 18px;
  height: 14px;
  padding: 0;
  border: none;
  background: transparent;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.turn-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--ios-label-tertiary);
  opacity: 0.45;
  transition: transform var(--transition-fast), background var(--transition-fast), opacity var(--transition-fast);
}
.turn-dot-btn:hover .turn-dot,
.turn-dot-btn.hovered .turn-dot {
  opacity: 0.9;
  transform: scale(1.35);
  background: var(--ios-label-secondary);
}
.turn-dot-btn.active .turn-dot {
  width: 8px;
  height: 8px;
  opacity: 1;
  background: var(--ios-label-primary);
}
.turn-hover-card {
  position: absolute;
  right: calc(100% + 12px);
  left: auto;
  top: 50%;
  transform: translateY(-50%);
  width: 300px;
  background: var(--ios-surface);
  border: 1px solid var(--ios-separator);
  border-radius: 14px;
  padding: 12px 14px;
  box-shadow: var(--shadow-float);
  display: flex;
  flex-direction: column;
  gap: 6px;
  pointer-events: none;
  z-index: 30;
}
.thc-title {
  font-size: 13.5px;
  font-weight: 700;
  color: var(--ios-label-primary);
  line-height: 1.4;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.thc-body {
  font-size: 12.5px;
  color: var(--ios-label-secondary);
  line-height: 1.5;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.thc-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 11.5px;
  color: var(--ios-label-tertiary);
  font-variant-numeric: tabular-nums;
  padding-top: 2px;
}
@media (max-width: 640px) {
  .turn-nav-rail {
    display: none;
  }
}
.selection-menu {
  position: fixed;
  z-index: 60;
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 4px;
  border-radius: 11px;
  background: var(--ios-surface);
  border: 1px solid var(--ios-separator);
  box-shadow: var(--shadow-float);
}
.selection-menu.place-top {
  transform: translate(-50%, -100%);
}
.selection-menu.place-bottom {
  transform: translate(-50%, 0);
}
.sel-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  border: none;
  background: transparent;
  color: var(--ios-label-primary);
  font-size: 12.5px;
  font-weight: 600;
  padding: 5px 10px;
  border-radius: 8px;
  cursor: pointer;
  white-space: nowrap;
  transition: background var(--transition-fast), color var(--transition-fast);
}
.sel-btn:hover {
  background: var(--ios-fill-hover);
}
.sel-btn.primary {
  color: var(--ios-accent);
}
.sel-btn.primary:hover {
  background: var(--ios-accent-soft);
}
.sel-divider {
  width: 1px;
  height: 16px;
  background: var(--ios-separator);
}
.chat-stream > * {
  width: 100%;
  max-width: 820px;
  margin-left: auto;
  margin-right: auto;
}
.load-older-bar {
  display: flex;
  justify-content: center;
}
.opening-card {
  margin: 24px auto;
  padding: 18px 20px;
  max-width: 380px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  background: var(--ios-bg-grouped);
}
.opening-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--ios-label-secondary);
}
.episode-divider {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 8px 0;
  font-size: 12px;
  color: var(--ios-label-secondary);
}
.div-line {
  flex: 1;
  height: 1px;
  background: var(--ios-separator);
}
.div-label {
  white-space: nowrap;
}
.div-link {
  border: none;
  background: transparent;
  color: var(--ios-accent);
  font-size: 12px;
  font-weight: 500;
  padding: 2px 4px;
  white-space: nowrap;
}
.div-link:hover {
  text-decoration: underline;
}
.msg-block.archived {
  opacity: 0.76;
}
.cmd-card {
  padding: 12px 14px;
  background: var(--ios-bg-grouped);
}
.cmd-meta {
  font-size: 11px;
  font-weight: 600;
  color: var(--ios-label-secondary);
  margin-bottom: 6px;
}
.user-row {
  display: flex;
  justify-content: flex-end;
  align-items: flex-end;
  gap: 6px;
}
.user-row:hover .msg-hover-actions {
  opacity: 1;
}
.msg-hover-actions {
  display: flex;
  gap: 4px;
  opacity: 0;
  transition: opacity var(--transition-fast);
}
.user-bubble {
  max-width: 78%;
  background: var(--user-bubble-bg);
  border: 1px solid var(--user-bubble-border);
  color: var(--user-bubble-text);
  padding: 10px 14px;
  border-radius: 14px 14px 4px 14px;
  white-space: pre-wrap;
  word-break: break-word;
  box-shadow: var(--shadow-card);
}
.ch-badge {
  display: inline-block;
  font-size: 10px;
  font-weight: 700;
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--ch-badge-bg);
  color: var(--ch-badge-text);
  margin-right: 6px;
}
.asst-card {
  position: relative;
  background: var(--ios-surface);
  border: 1px solid var(--ios-separator);
  border-radius: 16px;
  padding: 22px 26px;
  max-width: 100%;
  box-shadow: var(--shadow-card);
}
.asst-card.is-latest {
  border-color: var(--ios-separator-strong);
}
.asst-trace-svg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  z-index: 3;
}
.asst-trace-rect {
  fill: none;
  stroke: var(--ios-accent);
  stroke-width: 1.75;
  stroke-dasharray: 72 168;
  stroke-linecap: round;
  animation: borderTrace 2.4s linear infinite;
}
.asst-card :deep(.md-body) {
  font-family: var(--font-serif);
  font-size: 15.5px;
  line-height: 1.88;
  letter-spacing: 0.015em;
  color: var(--ios-label-primary);
}
.asst-card :deep(.md-body p) {
  margin: 0 0 12px;
}
.asst-card :deep(.md-body p:last-child) {
  margin-bottom: 0;
}
.typing-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  border-radius: 18px 18px 18px 4px;
  background: var(--ios-bg-grouped);
  border: 1px solid var(--ios-separator);
}
.typing-dots {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.typing-dots i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--ios-accent);
  opacity: 0.35;
  animation: iosTypingPulse 1.2s infinite ease-in-out;
}
.typing-dots i:nth-child(2) {
  animation-delay: 0.18s;
}
.typing-dots i:nth-child(3) {
  animation-delay: 0.36s;
}
.typing-label {
  font-size: 12px;
  color: var(--ios-label-secondary);
}
.stream-footer {
  margin-top: 10px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: var(--ios-label-secondary);
}
.stream-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--ios-accent);
  animation: iosTypingPulse 1.1s infinite ease-in-out;
}
@keyframes iosTypingPulse {
  0%, 80%, 100% { opacity: 0.28; transform: scale(0.88); }
  40% { opacity: 1; transform: scale(1); }
}
.scene-header-banner {
  --sh-accent: var(--ios-accent);
  --sh-tint: var(--ios-accent-soft);
  --sh-wash: var(--ios-accent-soft);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 10px;
  margin-bottom: 12px;
  padding: 8px 12px;
  border-radius: 10px;
  background: var(--scene-banner-bg);
  border: 1px solid var(--ios-separator);
  border-left: 3px solid var(--sh-accent);
}
.scene-header-banner.tone-sunrise {
  --sh-accent: #ea580c;
  --sh-tint: rgba(234, 88, 12, 0.11);
  --sh-wash: rgba(251, 146, 60, 0.09);
}
.scene-header-banner.tone-day {
  --sh-accent: #d97706;
  --sh-tint: rgba(217, 119, 6, 0.11);
  --sh-wash: rgba(245, 158, 11, 0.08);
}
.scene-header-banner.tone-sunset {
  --sh-accent: #c2410c;
  --sh-tint: rgba(194, 65, 12, 0.11);
  --sh-wash: rgba(234, 88, 12, 0.08);
}
.scene-header-banner.tone-night {
  --sh-accent: #4f46e5;
  --sh-tint: rgba(79, 70, 229, 0.11);
  --sh-wash: rgba(99, 102, 241, 0.07);
}
.sh-time-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 8px;
  border-radius: var(--radius-pill);
  background: var(--sh-tint);
  color: var(--sh-accent);
  font-size: 12px;
  font-weight: 600;
  line-height: 1.45;
  white-space: nowrap;
}
.sh-time-label {
  font-weight: 600;
}
.sh-clock {
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 500;
  opacity: 0.85;
}
.sh-divider {
  width: 1px;
  height: 14px;
  background: var(--ios-separator-strong);
  flex-shrink: 0;
}
.sh-location {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  font-size: 12.5px;
  line-height: 1.4;
  min-width: 0;
}
.sh-pin {
  color: var(--sh-accent);
  flex-shrink: 0;
}
.sh-region {
  color: var(--ios-label-secondary);
  font-weight: 500;
}
.sh-dot {
  color: var(--ios-label-tertiary);
}
.sh-place {
  color: var(--ios-label-primary);
  font-weight: 600;
}
.sh-ambient {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  border-radius: var(--radius-pill);
  background: var(--ios-bg-grouped);
  border: 1px solid var(--ios-separator);
  color: var(--ios-label-secondary);
  font-size: 11px;
  font-weight: 500;
  white-space: nowrap;
}
.seg-item + .seg-item {
  margin-top: 12px;
}
.dialogue-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 10px 8px 12px;
  border-left: 3px solid var(--spk-color, var(--ios-accent));
  border-radius: 0 10px 10px 0;
  background: rgba(120, 120, 128, 0.055);
  transition: background var(--transition-fast);
}
.dialogue-row:hover {
  background: rgba(120, 120, 128, 0.09);
}
.dialogue-content {
  flex: 1;
  min-width: 0;
  font-size: 15px;
  line-height: 1.75;
  letter-spacing: 0.01em;
  color: var(--ios-label-primary);
}
.speaker-badge {
  display: inline-block;
  font-size: 11px;
  font-weight: 600;
  line-height: 1.4;
  padding: 1px 6px;
  margin-right: 6px;
  border-radius: 5px;
  color: #ffffff;
  background: var(--spk-color, var(--ios-accent));
  vertical-align: 1px;
}
.tts-btn {
  flex-shrink: 0;
  border: none;
  background: transparent;
  color: var(--ios-label-secondary);
  width: 22px;
  height: 22px;
  border-radius: 6px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  opacity: 0;
  transition: opacity var(--transition-fast), background var(--transition-fast);
}
.dialogue-row:hover .tts-btn,
.tts-btn:focus-visible {
  opacity: 1;
}
.tts-btn:hover {
  background: var(--ios-fill-secondary);
  color: var(--ios-label-primary);
}
.dialogue-text {
  word-break: break-word;
}
.patch-bar {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--ios-separator);
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.patch-chip {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: var(--radius-pill);
  background: var(--ios-surface);
  border: 1px solid var(--ios-separator);
  color: var(--ios-label-secondary);
}
.media-loading-card {
  margin-top: 10px;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 9px 14px;
  border-radius: 10px;
  background: rgba(212, 168, 79, 0.1);
  border: 1px solid rgba(212, 168, 79, 0.28);
  color: var(--ios-accent);
  font-size: 12.5px;
}
.spin-icon {
  animation: spinRotate 1s linear infinite;
}
@keyframes spinRotate {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
.media-slot {
  margin-top: 10px;
}
.media-thumb-wrap {
  position: relative;
  display: inline-block;
  max-width: min(440px, 100%);
}
.media-thumb-btn {
  position: relative;
  display: block;
  padding: 0;
  border: 1px solid var(--ios-separator-strong);
  border-radius: 10px;
  overflow: hidden;
  background: #0b0e15;
  cursor: zoom-in;
  transition: transform var(--transition-fast), border-color var(--transition-fast);
}
.media-thumb-wrap:hover .media-thumb-btn {
  transform: translateY(-1px);
  border-color: var(--ios-accent);
}
.media-img {
  display: block;
  max-width: min(440px, 100%);
  max-height: 320px;
  width: auto;
  height: auto;
  object-fit: cover;
}
.media-hover-actions {
  position: absolute;
  left: 8px;
  right: 8px;
  bottom: 8px;
  z-index: 2;
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  align-items: center;
  gap: 5px;
  opacity: 0;
  pointer-events: none;
  transition: opacity var(--transition-fast);
}
.media-thumb-wrap:hover .media-hover-actions {
  opacity: 1;
  pointer-events: auto;
}
.media-action-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  border-radius: 9999px;
  background: rgba(11, 14, 21, 0.84);
  border: 1px solid rgba(212, 168, 79, 0.4);
  color: #ece9e2;
  font-size: 11px;
  line-height: 1.2;
  white-space: nowrap;
  flex-shrink: 0;
  cursor: pointer;
  backdrop-filter: blur(6px);
}
.media-action-pill:hover {
  background: rgba(212, 168, 79, 0.24);
  border-color: var(--ios-accent);
}
.media-action-pill--danger:hover {
  background: rgba(220, 68, 68, 0.28);
  border-color: rgba(248, 113, 113, 0.85);
  color: #fecaca;
}
.media-meta-bar {
  margin-top: 5px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  font-size: 11px;
  color: var(--ios-label-tertiary, var(--ios-label-secondary));
}
.media-meta-item {
  font-variant-numeric: tabular-nums;
}
.media-debug-prompts {
  margin-top: 6px;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--ios-bg-grouped);
  border: 1px solid var(--ios-separator);
  font-size: 11.5px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.mdp-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-bottom: 4px;
  border-bottom: 1px solid var(--ios-separator);
}
.mdp-title {
  font-size: 11px;
  font-weight: 600;
  color: var(--ios-label-secondary);
}
.mdp-collapse-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 2px 7px;
  border-radius: 9999px;
  border: 1px solid var(--ios-separator);
  background: transparent;
  color: var(--ios-label-secondary);
  font-size: 11px;
  line-height: 1.3;
  cursor: pointer;
  transition: color var(--transition-fast), border-color var(--transition-fast), background var(--transition-fast);
}
.mdp-collapse-btn:hover {
  color: var(--ios-accent);
  border-color: var(--ios-accent);
  background: rgba(212, 168, 79, 0.1);
}
.mdp-row {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.mdp-label {
  font-weight: 600;
  color: var(--ios-accent);
}
.mdp-text {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: var(--font-mono, monospace);
  font-size: 11px;
  line-height: 1.45;
  color: var(--ios-label-secondary);
}
.media-video {
  max-width: 320px;
  border-radius: var(--radius-md);
}
.media-disabled {
  font-size: 12px;
  color: var(--ios-label-secondary);
}
.lightbox-backdrop {
  position: fixed;
  inset: 0;
  z-index: 200;
  background: rgba(4, 6, 12, 0.88);
  backdrop-filter: blur(10px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
}
.lightbox-content {
  max-width: 92vw;
  max-height: 92vh;
  display: flex;
  flex-direction: column;
  gap: 10px;
  align-items: flex-end;
}
.lightbox-toolbar {
  display: flex;
  gap: 8px;
}
.lb-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 12px;
  border-radius: 9px;
  font-size: 13px;
  font-weight: 600;
  color: #ffffff;
  background: rgba(255, 255, 255, 0.16);
  border: 1px solid rgba(255, 255, 255, 0.28);
  backdrop-filter: blur(8px);
  text-decoration: none;
  cursor: pointer;
  transition: background var(--transition-fast), filter var(--transition-fast);
}
.lb-btn:hover {
  background: rgba(255, 255, 255, 0.26);
}
.lb-btn.primary {
  background: var(--ios-accent);
  border-color: transparent;
}
.lb-btn.primary:hover {
  background: var(--ios-accent);
  filter: brightness(1.08);
}
.lightbox-img {
  max-width: 90vw;
  max-height: 82vh;
  border-radius: 12px;
  border: 1px solid var(--ios-separator-strong);
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.75);
  object-fit: contain;
}
.cmd-menu-wrap {
  position: relative;
}
.cmd-popover {
  position: absolute;
  bottom: calc(100% + 8px);
  left: 0;
  width: 240px;
  padding: 8px;
  z-index: 40;
  box-shadow: var(--shadow-sheet);
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.cmd-pop-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 4px;
}
.cmd-pop-sep {
  font-size: 11px;
  color: var(--ios-label-secondary);
  padding-top: 4px;
  border-top: 1px solid var(--ios-separator);
}
.asst-footer {
  margin-top: 10px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.turn-stamp {
  font-size: 11px;
  font-family: var(--font-mono);
  color: var(--ios-label-secondary);
}
.asst-actions {
  display: flex;
  gap: 6px;
  opacity: 0;
  transition: opacity var(--transition-fast);
}
.asst-card:hover .asst-actions {
  opacity: 1;
}
.mini-action {
  border: none;
  background: transparent;
  color: var(--ios-label-secondary);
  font-size: 11px;
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 2px 6px;
  border-radius: 6px;
}
.mini-action:hover {
  background: var(--ios-fill-secondary);
  color: var(--ios-label-primary);
}
.inline-edit-card {
  width: min(520px, 88%);
  background: var(--ios-surface);
  color: var(--ios-label-primary);
  border: 1.5px solid var(--ios-accent);
  border-radius: 14px;
  padding: 10px 12px;
  box-shadow: 0 6px 20px rgba(0, 122, 255, 0.12);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.inline-edit-card.asst-edit {
  width: 100%;
}
.edit-textarea {
  width: 100%;
  border: none;
  outline: none;
  resize: vertical;
  min-height: 72px;
  background: transparent;
  color: var(--ios-label-primary);
  font-size: 14px;
  line-height: 1.55;
  padding: 2px;
}
.edit-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-top: 8px;
  border-top: 1px solid var(--ios-separator);
}
.edit-hint {
  font-size: 11px;
  color: var(--ios-label-secondary);
}
.edit-btns {
  display: flex;
  justify-content: flex-end;
  gap: 6px;
}
.composer-area {
  flex-shrink: 0;
  padding: 10px 28px 16px;
  background: linear-gradient(180deg, transparent 0%, var(--ios-bg-grouped) 28%);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.composer-card {
  position: relative;
  border-radius: 16px !important;
  box-shadow: 0 6px 24px rgba(0, 0, 0, 0.06) !important;
  border: 1px solid var(--ios-separator-strong) !important;
}
.composer-area > * {
  width: 100%;
  max-width: 820px;
  margin-left: auto;
  margin-right: auto;
}
.recall-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.recall-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  padding: 2px 8px;
  border-radius: var(--radius-pill);
  background: var(--ios-accent-soft);
  color: var(--ios-accent);
}
.chip-x {
  border: none;
  background: transparent;
  color: inherit;
  padding: 0;
  display: inline-flex;
}
.quick-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
}
.q-pill {
  height: 26px;
  padding: 0 9px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--ios-separator);
  background: var(--ios-bg-grouped);
  color: var(--ios-label-primary);
  font-size: 12px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  transition: background var(--transition-fast);
}
.q-pill:hover {
  background: var(--ios-fill-hover);
}
.q-sep {
  width: 1px;
  height: 14px;
  background: var(--ios-separator);
  margin: 0 2px;
}
.inspect-wrap {
  position: relative;
}
.inspect-popover {
  position: absolute;
  bottom: 32px;
  left: 0;
  min-width: 120px;
  padding: 6px;
  z-index: 30;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.pop-item {
  border: none;
  background: transparent;
  text-align: left;
  padding: 6px 8px;
  border-radius: 6px;
  font-size: 12px;
}
.pop-item:hover {
  background: var(--ios-fill-secondary);
}
.pop-empty {
  font-size: 12px;
  color: var(--ios-label-secondary);
  padding: 4px 8px;
}
.composer-card {
  padding: 14px 20px;
  border-radius: 16px;
}
.composer-input {
  width: 100%;
  border: none;
  resize: none;
  outline: none;
  background: transparent;
  font-size: 14px;
  line-height: 1.55;
  padding: 2px 4px;
  max-height: 140px;
}
.composer-toolbar {
  margin-top: 8px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.mode-controls {
  display: flex;
  align-items: center;
  gap: 10px;
}
.ephemeral-check {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  color: var(--ios-label-secondary);
}
.mini-action.debug-active {
  color: var(--ios-accent);
  background: var(--ios-accent-soft);
}
.debug-raw-box {
  margin-top: 10px;
  border: 1px solid var(--ios-separator);
  border-radius: 10px;
  background: var(--ios-bg-grouped);
  overflow: hidden;
}
.debug-raw-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 10px;
  border-bottom: 1px solid var(--ios-separator);
  font-size: 11px;
  font-weight: 600;
  color: var(--ios-label-secondary);
}
.debug-raw-pre {
  margin: 0;
  padding: 10px 12px;
  max-height: 360px;
  overflow: auto;
  font-family: var(--font-mono);
  font-size: 11.5px;
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-word;
  color: var(--ios-label-primary);
}
</style>
