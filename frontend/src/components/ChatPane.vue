<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import {
  ArrowUp,
  Bug,
  Clock,
  Copy,
  Film,
  Image as ImageIcon,
  MapPin,
  Moon,
  Pencil,
  RotateCcw,
  Send,
  Square,
  Sun,
  Sunrise,
  Sunset,
  Undo2,
  Volume2,
  Wind,
  X,
} from 'lucide-vue-next'
import { useArchiveStore } from '../stores/useArchiveStore'
import { useSessionStore } from '../stores/useSessionStore'
import { useSettingsStore } from '../stores/useSettingsStore'
import { useSlotStore } from '../stores/useSlotStore'
import { useTaskStore } from '../stores/useTaskStore'
import { renderSafeMarkdown } from '../utils/markdown'
import InteractiveUIBlock from './InteractiveUIBlock.vue'
import type { ChatMessage, MessageSegment, SceneHeaderData } from '../types'

const emit = defineEmits<{
  (e: 'open-slots'): void
  (e: 'open-handoff-edit'): void
}>()

const archiveStore = useArchiveStore()
const sessionStore = useSessionStore()
const settingsStore = useSettingsStore()
const slotStore = useSlotStore()
const taskStore = useTaskStore()

const { save } = storeToRefs(archiveStore)
const { debugMode } = storeToRefs(settingsStore)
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
const editingMsgId = ref<string | null>(null)
const editingText = ref('')
const expandedRawIds = ref<Record<string, boolean>>({})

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

async function onScroll() {
  const el = scrollEl.value
  if (!el) return
  const distToBottom = el.scrollHeight - el.scrollTop - el.clientHeight
  pinnedToBottom = distToBottom < 120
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
  if (!editingText.value.trim()) return
  try {
    await sessionStore.editMessage(msgId, editingText.value)
    editingMsgId.value = null
    taskStore.notify('消息已修改', 'info')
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
  await taskStore.triggerMedia(kind, chars, lastAsst?.content.slice(0, 140) || '')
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
</script>

<template>
  <main class="chat-pane">
    <div ref="scrollEl" class="chat-stream" @scroll="onScroll">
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
          @click="sessionStore.sendMessage('开始游戏', 'ic')"
        >
          开始游戏
        </button>
      </div>

      <!-- Active Episode Messages -->
      <article
        v-for="(msg, msgIdx) in messages"
        :key="msg.msg_id"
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
              <span class="edit-hint">Esc 取消 · Ctrl+Enter 保存</span>
              <div class="edit-btns">
                <button class="ios-btn" @click="editingMsgId = null">取消</button>
                <button class="ios-btn ios-btn-primary" @click="confirmEdit(msg.msg_id)">保存</button>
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

          <div v-else class="asst-card" :class="{ streaming: isActiveStreamMsg(msg, msgIdx) }">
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
            </template>

            <!-- Structured Interactive UI Card (choices, character creation, actions) -->
            <InteractiveUIBlock
              v-if="msg.ui_block && editingMsgId !== msg.msg_id"
              :block="msg.ui_block"
              :flush="!msg.content || !msg.content.trim()"
              :disabled="streaming"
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

            <!-- Reserved Media Attachments -->
            <div v-for="(att, i) in msg.media_attachments || []" :key="i" class="media-slot">
              <img
                v-if="att.status === 'done' && att.asset_url && !String(att.mime_type).startsWith('video')"
                :src="att.asset_url"
                class="media-img"
                alt="剧情媒体"
              />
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

      <!-- 12 Quick Command Pills -->
      <div class="quick-bar">
        <button class="q-pill" @click="sessionStore.runLocalCommand('面板')">面板</button>
        <button class="q-pill" @click="sessionStore.runLocalCommand('局势')">局势</button>
        <button class="q-pill" @click="sessionStore.runLocalCommand('情缘')">情缘</button>
        <div class="inspect-wrap">
          <button class="q-pill" @click="inspectMenuOpen = !inspectMenuOpen">查看</button>
          <div v-if="inspectMenuOpen" class="inspect-popover ios-card">
            <button
              v-for="ch in save?.present_characters || []"
              :key="ch"
              class="pop-item"
              @click="
                inspectMenuOpen = false;
                sessionStore.runLocalCommand('查看', ch)
              "
            >
              {{ ch }}
            </button>
            <span v-if="!(save?.present_characters?.length)" class="pop-empty">无在场角色</span>
          </div>
        </div>
        <button class="q-pill" @click="sessionStore.runLocalCommand('尺度')">尺度</button>
        <button class="q-pill" @click="sessionStore.runLocalCommand('查衣柜')">查衣柜</button>
        <button class="q-pill" @click="sessionStore.runLocalCommand('帮助')">帮助</button>
        <span class="q-sep" />
        <button class="q-pill" @click="handleSaveQuick">存档</button>
        <button class="q-pill" @click="emit('open-slots')">读档</button>
        <span class="q-sep" />
        <button class="q-pill" @click="draftInput = '换衣 '">换衣</button>
        <button class="q-pill" @click="handleMedia('scene')">
          <ImageIcon :size="12" :stroke-width="1.75" aria-hidden="true" />
          <span>出图</span>
        </button>
        <button class="q-pill" @click="handleMedia('short_video')">
          <Film :size="12" :stroke-width="1.75" aria-hidden="true" />
          <span>出片</span>
        </button>
      </div>

      <!-- Input Box -->
      <div class="composer-card ios-card">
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
  </main>
</template>

<style scoped>
.chat-pane {
  height: 100%;
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  background: var(--ios-surface);
  min-width: 0;
}
.chat-stream {
  flex: 1 1 0%;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 16px 22px 24px;
  display: flex;
  flex-direction: column;
  gap: 14px;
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
  background: var(--ios-accent);
  color: var(--ios-on-accent);
  padding: 10px 14px;
  border-radius: 16px 16px 4px 16px;
  white-space: pre-wrap;
  word-break: break-word;
}
.ch-badge {
  display: inline-block;
  font-size: 10px;
  font-weight: 700;
  padding: 1px 5px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.24);
  margin-right: 6px;
}
.asst-card {
  background: var(--ios-bg-grouped);
  border: 1px solid var(--ios-separator);
  border-radius: 16px 16px 16px 4px;
  padding: 14px 16px;
  max-width: 92%;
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
  --sh-accent: #007aff;
  --sh-tint: rgba(0, 122, 255, 0.08);
  --sh-wash: rgba(0, 122, 255, 0.04);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 10px;
  margin-bottom: 12px;
  padding: 8px 12px;
  border-radius: 11px;
  background: linear-gradient(90deg, var(--sh-wash) 0%, var(--ios-surface) 58%);
  border: 1px solid var(--ios-separator);
  border-left: 3px solid var(--sh-accent);
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.03);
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
  margin-top: 6px;
}
.dialogue-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  padding: 5px 8px 5px 10px;
  border-left: 2.5px solid var(--spk-color, var(--ios-accent));
  border-radius: 0 8px 8px 0;
  background: rgba(120, 120, 128, 0.05);
  transition: background var(--transition-fast);
}
.dialogue-row:hover {
  background: rgba(120, 120, 128, 0.09);
}
.dialogue-content {
  flex: 1;
  min-width: 0;
  font-size: 14px;
  line-height: 1.55;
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
.media-slot {
  margin-top: 10px;
}
.media-img,
.media-video {
  max-width: 100%;
  border-radius: var(--radius-md);
}
.media-disabled {
  font-size: 12px;
  color: var(--ios-label-secondary);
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
  padding: 10px 18px 14px;
  border-top: 1px solid var(--ios-separator);
  background: var(--ios-surface);
  display: flex;
  flex-direction: column;
  gap: 8px;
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
  padding: 8px 10px;
  border-radius: 14px;
}
.composer-input {
  width: 100%;
  border: none;
  resize: none;
  outline: none;
  background: transparent;
  font-size: 14px;
  line-height: 1.5;
  max-height: 140px;
}
.composer-toolbar {
  margin-top: 6px;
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
