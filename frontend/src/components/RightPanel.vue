<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { storeToRefs } from 'pinia'
import {
  Activity,
  BookOpen,
  ChevronDown,
  ChevronRight,
  Compass,
  Eye,
  HardDrive,
  ImagePlus,
  Shirt,
  Sparkles,
  Users,
  X,
} from 'lucide-vue-next'
import { useArchiveStore } from '../stores/useArchiveStore'
import { useSessionStore } from '../stores/useSessionStore'
import { useSlotStore } from '../stores/useSlotStore'
import { useTaskStore } from '../stores/useTaskStore'
import SvgGameOrnament from './SvgGameOrnament.vue'

const emit = defineEmits<{
  (e: 'open-slots'): void
  (e: 'open-handoff-edit'): void
}>()

const archiveStore = useArchiveStore()
const sessionStore = useSessionStore()
const slotStore = useSlotStore()
const taskStore = useTaskStore()

const { save, portraits, wardrobe } = storeToRefs(archiveStore)
const { lastSliceHits, messages } = storeToRefs(sessionStore)
const { slots, volumes, handoffSummary } = storeToRefs(slotStore)

const wardrobeOpen = ref(false)
const memoryOpen = ref(false)
const diagOpen = ref(false)

const charMenu = ref<{ open: boolean; x: number; y: number; name: string }>({
  open: false,
  x: 0,
  y: 0,
  name: '',
})
const charImageModal = ref<{ open: boolean; name: string; prompt: string; submitting: boolean }>({
  open: false,
  name: '',
  prompt: '',
  submitting: false,
})
const charPromptInputRef = ref<HTMLTextAreaElement | null>(null)

const presentCharacters = computed(() => save.value?.present_characters || [])

const cleanSituation = computed(() => {
  const raw = (save.value?.situation || '').trim()
  if (!raw) return ''
  // If backend returned full markdown dump (starts with "# 跑团存档"), skip redundant dump
  if (raw.startsWith('# 跑团存档') || raw.includes('## 主角面板')) {
    const m = raw.match(/##\s*当前局势\s*([\s\S]*?)(?=##|$)/)
    if (m && m[1]?.trim()) return m[1].trim()
    return ''
  }
  return raw
})

function portraitUrl(name: string): string | null {
  const rel = portraits.value[name]
  if (!rel) return null
  return `/api/assets/file?ref=${encodeURIComponent(rel)}`
}

function inspectCharacter(name: string) {
  sessionStore.runLocalCommand('查看', name)
}

function openCharMenu(ev: MouseEvent, name: string) {
  const menuW = 156
  const menuH = 88
  const x = Math.min(ev.clientX, window.innerWidth - menuW - 8)
  const y = Math.min(ev.clientY, window.innerHeight - menuH - 8)
  charMenu.value = {
    open: true,
    x: Math.max(8, x),
    y: Math.max(8, y),
    name,
  }
}

function closeCharMenu() {
  if (charMenu.value.open) {
    charMenu.value.open = false
  }
}

function openCharImageModal(name: string) {
  closeCharMenu()
  charImageModal.value = {
    open: true,
    name,
    prompt: '',
    submitting: false,
  }
  nextTick(() => {
    charPromptInputRef.value?.focus()
  })
}

function closeCharImageModal() {
  if (charImageModal.value.submitting) return
  charImageModal.value.open = false
}

async function submitCharImage() {
  const targetName = charImageModal.value.name.trim()
  if (!targetName || charImageModal.value.submitting) return
  charImageModal.value.submitting = true
  try {
    const lastAsst = [...messages.value].reverse().find((m) => m.role === 'assistant')
    const res = await taskStore.triggerMedia(
      'scene',
      [targetName],
      '',
      lastAsst?.msg_id,
      charImageModal.value.prompt.trim(),
      true,
    )
    charImageModal.value.open = false
    if (res.status === 'queued') {
      taskStore.notify(`已提交「${targetName}」提示词优化与出图任务`, 'info')
    }
  } catch (err: any) {
    taskStore.notify(err?.message || '提交出图任务失败', 'error')
  } finally {
    charImageModal.value.submitting = false
  }
}

function handleCharPromptKeydown(ev: KeyboardEvent) {
  if (ev.isComposing || ev.keyCode === 229) return
  if (ev.key === 'Enter' && !ev.shiftKey) {
    ev.preventDefault()
    submitCharImage()
  }
}

function handleGlobalKeydown(ev: KeyboardEvent) {
  if (ev.key !== 'Escape') return
  if (charImageModal.value.open) {
    ev.preventDefault()
    ev.stopPropagation()
    closeCharImageModal()
    return
  }
  if (charMenu.value.open) {
    ev.preventDefault()
    ev.stopPropagation()
    closeCharMenu()
  }
}

onMounted(() => {
  window.addEventListener('click', closeCharMenu)
  window.addEventListener('scroll', closeCharMenu, true)
  window.addEventListener('keydown', handleGlobalKeydown, true)
})

onUnmounted(() => {
  window.removeEventListener('click', closeCharMenu)
  window.removeEventListener('scroll', closeCharMenu, true)
  window.removeEventListener('keydown', handleGlobalKeydown, true)
})

function triggerOutfit(label: string) {
  sessionStore.draftInput = `换衣 ${label}`
  taskStore.notify(`已填入换衣指令：${label}`, 'info')
}

function slotBadge(type: string) {
  if (type === 'auto_episode') return '结卷'
  if (type === 'auto_before_load') return '保护'
  return '手动'
}
</script>

<template>
  <aside class="right-panel">
    <!-- Current Situation HUD -->
    <section v-if="cleanSituation" class="panel-section">
      <div class="ios-section-title">
        <span class="title-with-icon">
          <Compass :size="13" :stroke-width="1.75" aria-hidden="true" />
          当前局势
        </span>
      </div>
      <div class="ios-card section-card situation-card">
        <p class="situation-text">{{ cleanSituation }}</p>
      </div>
    </section>

    <!-- Present Characters -->
    <section class="panel-section">
      <div class="ios-section-title">
        <span class="title-with-icon">
          <Users :size="13" :stroke-width="1.75" aria-hidden="true" />
          在场人物
        </span>
        <span class="count-pill">{{ presentCharacters.length }}</span>
      </div>
      <div class="ios-card section-card party-card">
        <SvgGameOrnament variant="corners" />
        <div v-if="presentCharacters.length" class="char-pills">
          <button
            v-for="name in presentCharacters"
            :key="name"
            class="char-pill"
            :title="`左键查看 ${name}（0 Token）· 右键出图`"
            @click="inspectCharacter(name)"
            @contextmenu.prevent.stop="openCharMenu($event, name)"
          >
            <span class="char-pill-avatar">
              <img v-if="portraitUrl(name)" :src="portraitUrl(name)!" :alt="name" loading="lazy" />
              <span v-else>{{ name.slice(0, 1) }}</span>
            </span>
            <span class="char-pill-name">{{ name }}</span>
          </button>
        </div>
        <div v-else class="empty-hint">当前场景无在场同行角色</div>
      </div>
    </section>

    <!-- Wardrobe Accordion -->
    <section class="panel-section">
      <button class="ios-card accordion-trigger" @click="wardrobeOpen = !wardrobeOpen">
        <span class="title-with-icon">
          <Shirt :size="14" :stroke-width="1.75" aria-hidden="true" />
          衣柜与换装
        </span>
        <ChevronDown v-if="wardrobeOpen" :size="15" :stroke-width="1.75" aria-hidden="true" />
        <ChevronRight v-else :size="15" :stroke-width="1.75" aria-hidden="true" />
      </button>
      <div v-if="wardrobeOpen" class="ios-card section-card mt-6">
        <div v-if="wardrobe.options.length" class="wardrobe-list">
          <button
            v-for="opt in wardrobe.options"
            :key="opt.label"
            class="wardrobe-item"
            @click="triggerOutfit(opt.label)"
          >
            <span class="w-label">{{ opt.label }}</span>
            <span v-if="opt.description" class="w-desc">{{ opt.description }}</span>
          </button>
        </div>
        <div v-else class="empty-hint">未检测到换装菜单条目</div>
      </div>
    </section>

    <!-- Quick Slots -->
    <section class="panel-section">
      <div class="ios-section-title">
        <span class="title-with-icon">
          <HardDrive :size="13" :stroke-width="1.75" aria-hidden="true" />
          分卷与槽位
        </span>
        <button class="text-link" @click="emit('open-slots')">管理</button>
      </div>
      <div class="ios-card section-card">
        <div v-if="slots.length" class="slot-list">
          <button
            v-for="sl in slots.slice(0, 6)"
            :key="sl.slot_id"
            class="slot-item"
            @click="emit('open-slots')"
          >
            <div class="slot-top">
              <span class="slot-badge" :class="sl.slot_type">{{ slotBadge(sl.slot_type) }}</span>
              <span class="slot-label">{{ sl.label }}</span>
            </div>
            <span class="slot-meta">{{ sl.turn_range }} · {{ sl.location || sl.slot_id }}</span>
          </button>
        </div>
        <div v-else class="empty-hint">暂无存档槽位</div>
      </div>
    </section>

    <!-- Handoff Memory Disclosure -->
    <section class="panel-section">
      <button class="ios-card accordion-trigger" @click="memoryOpen = !memoryOpen">
        <span class="title-with-icon">
          <BookOpen :size="14" :stroke-width="1.75" aria-hidden="true" />
          交接记忆 ({{ volumes.length }} 卷)
        </span>
        <ChevronDown v-if="memoryOpen" :size="15" :stroke-width="1.75" aria-hidden="true" />
        <ChevronRight v-else :size="15" :stroke-width="1.75" aria-hidden="true" />
      </button>
      <div v-if="memoryOpen" class="ios-card section-card mt-6">
        <div v-if="handoffSummary" class="handoff-preview">
          <div class="hp-title">上卷：第{{ handoffSummary.episode }}卷 · {{ handoffSummary.title }}</div>
          <p v-if="handoffSummary.scene_end_snapshot" class="hp-snap">
            {{ handoffSummary.scene_end_snapshot }}
          </p>
          <ul v-if="handoffSummary.open_promises.length" class="hp-list">
            <li v-for="(p, i) in handoffSummary.open_promises" :key="i">{{ p }}</li>
          </ul>
        </div>
        <div v-else class="empty-hint">第 1 卷进行中，尚无交接纪要</div>
        <button class="ios-btn ios-btn-soft full-btn" @click="emit('open-handoff-edit')">
          编辑卷纲与交接纪要
        </button>
      </div>
    </section>

    <!-- Sanitized Diagnostics & Tasks -->
    <section class="panel-section">
      <button class="ios-card accordion-trigger" @click="diagOpen = !diagOpen">
        <span class="title-with-icon">
          <Activity :size="14" :stroke-width="1.75" aria-hidden="true" />
          切片命中与任务
        </span>
        <ChevronDown v-if="diagOpen" :size="15" :stroke-width="1.75" aria-hidden="true" />
        <ChevronRight v-else :size="15" :stroke-width="1.75" aria-hidden="true" />
      </button>
      <div v-if="diagOpen" class="ios-card section-card mt-6">
        <div class="sub-label">本轮索引切片</div>
        <div v-if="lastSliceHits.length" class="slice-tags">
          <span v-for="hit in lastSliceHits" :key="hit" class="slice-tag">{{ hit }}</span>
        </div>
        <div v-else class="empty-hint left">本轮未触发设定切片</div>
      </div>
    </section>

    <!-- Character Right-Click Context Menu -->
    <Teleport to="body">
      <div
        v-if="charMenu.open"
        class="char-ctx-menu"
        :style="{ left: `${charMenu.x}px`, top: `${charMenu.y}px` }"
        @click.stop
      >
        <button type="button" class="char-ctx-item" @click="openCharImageModal(charMenu.name)">
          <ImagePlus :size="14" :stroke-width="1.8" aria-hidden="true" />
          <span>出图</span>
        </button>
        <button
          type="button"
          class="char-ctx-item"
          @click="inspectCharacter(charMenu.name); closeCharMenu()"
        >
          <Eye :size="14" :stroke-width="1.8" aria-hidden="true" />
          <span>查看档案</span>
        </button>
      </div>

      <!-- Character Image Prompt Modal -->
      <div
        v-if="charImageModal.open"
        class="ios-modal-backdrop"
        @click.self="closeCharImageModal"
      >
        <div class="ios-modal-sheet char-img-modal" role="dialog" aria-modal="true">
          <header class="ios-modal-header">
            <div class="char-img-title">
              <span class="char-pill-avatar">
                <img
                  v-if="portraitUrl(charImageModal.name)"
                  :src="portraitUrl(charImageModal.name)!"
                  :alt="charImageModal.name"
                />
                <span v-else>{{ charImageModal.name.slice(0, 1) }}</span>
              </span>
              <h2>为「{{ charImageModal.name }}」出图</h2>
            </div>
            <button
              type="button"
              class="char-img-close"
              aria-label="关闭"
              @click="closeCharImageModal"
            >
              <X :size="16" :stroke-width="1.8" />
            </button>
          </header>

          <div class="ios-modal-body char-img-body">
            <div v-if="save?.location || save?.time_label" class="char-img-scene-tag">
              <Compass :size="13" :stroke-width="1.8" aria-hidden="true" />
              <span>当前场景：{{ save?.location || '未知地点' }} · {{ save?.time_label || '未知时间' }}</span>
            </div>

            <label class="char-img-label" for="char-image-prompt-input">
              描述提示词（可选）
            </label>
            <textarea
              id="char-image-prompt-input"
              ref="charPromptInputRef"
              v-model="charImageModal.prompt"
              class="char-img-textarea"
              rows="4"
              placeholder="输入想生成的画面描述（如：神态、动作、服饰细节、构图视角等）。留空则直接结合当前场景与角色设定生成。"
              @keydown="handleCharPromptKeydown"
            />

            <div class="char-img-hint">
              <Sparkles :size="13" :stroke-width="1.8" aria-hidden="true" />
              <span>将通过独立 LLM 会话结合当前剧情场景与角色设定，优化为 ComfyUI 正向提示词后自动出图（不占用主对话上下文）。</span>
            </div>
          </div>

          <footer class="ios-modal-footer">
            <button
              type="button"
              class="ios-btn ios-btn-soft"
              :disabled="charImageModal.submitting"
              @click="closeCharImageModal"
            >
              取消
            </button>
            <button
              type="button"
              class="ios-btn ios-btn-primary"
              :disabled="charImageModal.submitting"
              @click="submitCharImage"
            >
              {{ charImageModal.submitting ? '提交中…' : '优化并出图' }}
            </button>
          </footer>
        </div>
      </div>
    </Teleport>
  </aside>
</template>

<style scoped>
.right-panel {
  height: 100%;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  border-left: 1px solid var(--ios-separator);
  background: var(--ios-bg-grouped);
}
.panel-section {
  display: flex;
  flex-direction: column;
}
.title-with-icon {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.text-link {
  border: none;
  background: transparent;
  color: var(--ios-accent);
  font-size: 12px;
  font-weight: 500;
  padding: 0;
}
.section-card {
  padding: 12px;
}
.mt-6 {
  margin-top: 6px;
}
.mt-10 {
  margin-top: 10px;
}
.quest-list,
.slot-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.quest-row {
  padding-top: 8px;
  border-top: 1px solid var(--ios-separator);
}
.quest-row:first-child {
  border-top: none;
  padding-top: 0;
}
.quest-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 6px;
}
.quest-name {
  font-size: 13px;
  font-weight: 500;
}
.q-status {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: var(--radius-pill);
  white-space: nowrap;
}
.q-status.active {
  background: var(--ios-accent-soft);
  color: var(--ios-accent);
}
.q-status.done {
  background: var(--ios-green-soft);
  color: var(--ios-green);
}
.quest-note {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--ios-label-secondary);
}
.slot-item {
  border: none;
  background: var(--ios-bg-grouped);
  border-radius: var(--radius-sm);
  padding: 8px 10px;
  text-align: left;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.slot-item:hover {
  background: var(--ios-fill-hover);
}
.slot-top {
  display: flex;
  align-items: center;
  gap: 6px;
}
.slot-badge {
  font-size: 10px;
  font-weight: 600;
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--ios-fill-primary);
  color: var(--ios-label-secondary);
}
.slot-badge.auto_episode {
  background: var(--ios-accent-soft);
  color: var(--ios-accent);
}
.slot-badge.auto_before_load {
  background: var(--ios-orange-soft);
  color: var(--ios-orange);
}
.slot-label {
  font-size: 12px;
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.slot-meta {
  font-size: 11px;
  color: var(--ios-label-secondary);
}
.accordion-trigger {
  width: 100%;
  padding: 11px 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13px;
  font-weight: 600;
}
.handoff-preview {
  margin-bottom: 10px;
}
.hp-title {
  font-size: 13px;
  font-weight: 600;
  margin-bottom: 4px;
}
.hp-snap {
  margin: 0 0 6px;
  font-size: 12px;
  color: var(--ios-label-secondary);
}
.hp-list {
  margin: 0;
  padding-left: 16px;
  font-size: 12px;
}
.full-btn {
  width: 100%;
}
.sub-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--ios-label-secondary);
  margin-bottom: 6px;
}
.slice-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}
.slice-tag {
  font-family: var(--font-mono);
  font-size: 11px;
  padding: 2px 6px;
  border-radius: 6px;
  background: var(--ios-bg-grouped);
  border: 1px solid var(--ios-separator);
}
.task-list {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.task-row-wrap {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.task-row {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
}
.task-thumb-link {
  display: block;
  border-radius: 8px;
  overflow: hidden;
  border: 1px solid var(--ios-separator);
}
.task-thumb {
  display: block;
  width: 100%;
  max-height: 160px;
  object-fit: cover;
}
.task-err {
  font-size: 11px;
  color: #dc2626;
  line-height: 1.4;
  word-break: break-word;
}
.t-status {
  color: var(--ios-label-secondary);
  font-family: var(--font-mono);
}
.empty-hint {
  font-size: 12px;
  color: var(--ios-label-secondary);
  text-align: center;
  padding: 8px 4px;
}
.empty-hint.left {
  text-align: left;
  padding: 2px 0;
}
.situation-card {
  background: var(--ios-surface);
}
.situation-text {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--ios-label-primary);
}
.count-pill {
  font-family: var(--font-mono);
  font-size: 11px;
  padding: 1px 7px;
  border-radius: var(--radius-pill);
  background: var(--ios-fill-secondary);
  color: var(--ios-label-secondary);
}
.char-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.char-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px 4px 5px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--ios-separator);
  background: var(--ios-bg-grouped);
  font-size: 12px;
  font-weight: 500;
  transition: border-color var(--transition-fast), background var(--transition-fast);
}
.party-card {
  position: relative;
}
.char-pill:hover {
  border-color: var(--ios-accent);
  background: var(--ios-accent-soft);
  transform: translateY(-1px);
}
.char-pill-avatar {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  overflow: hidden;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--ios-accent-soft);
  border: 1.5px solid var(--ios-separator-strong);
  color: var(--ios-accent);
  font-size: 11px;
  font-weight: 700;
}
.char-pill-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.wardrobe-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.wardrobe-item {
  width: 100%;
  text-align: left;
  padding: 8px 10px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--ios-separator);
  background: var(--ios-bg-grouped);
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.wardrobe-item:hover {
  border-color: var(--ios-accent);
  background: var(--ios-accent-soft);
}
.w-label {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ios-label-primary);
}
.w-desc {
  font-size: 11.5px;
  color: var(--ios-label-secondary);
}
.char-ctx-menu {
  position: fixed;
  z-index: 220;
  min-width: 144px;
  padding: 5px;
  border-radius: 12px;
  background: var(--ios-surface);
  border: 1px solid var(--ios-separator-strong);
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.2);
  backdrop-filter: blur(12px);
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.char-ctx-item {
  width: 100%;
  border: none;
  background: transparent;
  color: var(--ios-label-primary);
  font-size: 13px;
  font-weight: 500;
  padding: 7px 10px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  gap: 8px;
  text-align: left;
  cursor: pointer;
}
.char-ctx-item:hover {
  background: var(--ios-accent-soft);
  color: var(--ios-accent);
}
.char-img-modal {
  max-width: 480px;
}
.char-img-title {
  display: flex;
  align-items: center;
  gap: 8px;
}
.char-img-close {
  border: none;
  background: transparent;
  color: var(--ios-label-secondary);
  width: 28px;
  height: 28px;
  border-radius: 8px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.char-img-close:hover {
  background: var(--ios-fill-hover);
  color: var(--ios-label-primary);
}
.char-img-body {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.char-img-scene-tag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border-radius: 8px;
  background: var(--ios-bg-grouped);
  border: 1px solid var(--ios-separator);
  color: var(--ios-label-secondary);
  font-size: 12px;
}
.char-img-label {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ios-label-primary);
}
.char-img-textarea {
  width: 100%;
  box-sizing: border-box;
  resize: vertical;
  min-height: 92px;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid var(--ios-separator-strong);
  background: var(--ios-bg-grouped);
  color: var(--ios-label-primary);
  font-family: inherit;
  font-size: 13px;
  line-height: 1.5;
  outline: none;
}
.char-img-textarea:focus {
  border-color: var(--ios-accent);
  box-shadow: 0 0 0 3px var(--ios-accent-soft);
}
.char-img-hint {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  font-size: 11.5px;
  line-height: 1.45;
  color: var(--ios-label-secondary);
}
.char-img-hint svg {
  flex-shrink: 0;
  margin-top: 2px;
  color: var(--ios-accent);
}
</style>
