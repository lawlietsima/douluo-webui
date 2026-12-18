<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { storeToRefs } from 'pinia'
import {
  Archive,
  Check,
  ChevronDown,
  FolderOpen,
  GitBranch,
  MapPin,
  PanelRight,
  Save,
  Search,
  Settings,
  Trash2,
} from 'lucide-vue-next'
import { useArchiveStore } from '../stores/useArchiveStore'
import { useSessionStore } from '../stores/useSessionStore'
import { useSettingsStore } from '../stores/useSettingsStore'
import { useSlotStore } from '../stores/useSlotStore'
import { useTaskStore } from '../stores/useTaskStore'

const emit = defineEmits<{
  (e: 'open-slots'): void
  (e: 'open-search'): void
  (e: 'open-settings'): void
  (e: 'trigger-compact'): void
  (e: 'toggle-right-panel'): void
}>()

defineProps<{
  rightPanelOpen?: boolean
  preGame?: boolean
}>()

const archiveStore = useArchiveStore()
const sessionStore = useSessionStore()
const slotStore = useSlotStore()
const settingsStore = useSettingsStore()
const taskStore = useTaskStore()

const { save } = storeToRefs(archiveStore)
const { active, episodeSettings, tokenEstimate, lastUsage, episodeHint, streaming } = storeToRefs(sessionStore)
const { branches, compacting } = storeToRefs(slotStore)
const { services, showClearHistory } = storeToRefs(settingsStore)
const clearing = ref(false)
const branchMenuOpen = ref(false)
const branchBoxRef = ref<HTMLElement | null>(null)

const activeBranchName = computed(() => {
  const curId = active.value?.branch_id || 'main'
  const found = branches.value.find((b) => b.branch_id === curId)
  return found?.name || '主线'
})

const displayBranches = computed(() => {
  if (branches.value.length > 0) return branches.value
  return [{ branch_id: 'main', name: '主线', created_at: '' }]
})

const turnRatio = computed(() => {
  const cur = active.value?.episode_turn ?? 0
  const soft = episodeSettings.value.soft_turn_limit || 20
  return { cur, soft, isSoft: cur >= soft || episodeHint.value !== 'none' }
})

const tokenPercent = computed(() => {
  const total = lastUsage.value?.prompt_tokens || tokenEstimate.value.total_estimated_tokens || 0
  return Math.min(100, Math.round((total / 32000) * 100))
})

const tokenTooltip = computed(() => {
  const total = lastUsage.value?.prompt_tokens || tokenEstimate.value.total_estimated_tokens || 0
  const cached = lastUsage.value?.cached_tokens || tokenEstimate.value.stable_prefix_tokens || 0
  return `输入估算: ${total.toLocaleString()} tokens · 前缀缓存/稳定区: ${cached.toLocaleString()} tokens`
})

function toggleBranchMenu() {
  branchMenuOpen.value = !branchMenuOpen.value
}

function closeBranchMenu() {
  branchMenuOpen.value = false
}

function onDocClick(ev: MouseEvent) {
  if (!branchMenuOpen.value) return
  if (branchBoxRef.value && !branchBoxRef.value.contains(ev.target as Node)) {
    branchMenuOpen.value = false
  }
}

function onDocKeydown(ev: KeyboardEvent) {
  if (ev.key === 'Escape' && branchMenuOpen.value) {
    branchMenuOpen.value = false
  }
}

onMounted(() => {
  document.addEventListener('click', onDocClick)
  document.addEventListener('keydown', onDocKeydown)
})

onUnmounted(() => {
  document.removeEventListener('click', onDocClick)
  document.removeEventListener('keydown', onDocKeydown)
})

async function onSelectBranch(bid: string) {
  closeBranchMenu()
  if (!bid || bid === active.value?.branch_id) return
  if (streaming.value) {
    taskStore.notify('当前正在推演中，请先停止生成后再切换分支', 'warning')
    return
  }
  try {
    await slotStore.switchBranch(bid)
    await sessionStore.refreshAllState()
    taskStore.notify('已切换分支', 'info')
  } catch (err: any) {
    taskStore.notify(err.message || '切换分支失败', 'error')
  }
}

async function onDeleteBranch(branch: { branch_id: string; name: string }) {
  if (branch.branch_id === 'main') return
  closeBranchMenu()
  if (streaming.value) {
    taskStore.notify('当前正在推演中，请先停止生成后再删除分支', 'warning')
    return
  }
  const isCurrent = branch.branch_id === active.value?.branch_id
  const msg = isCurrent
    ? `确认彻底删除当前分支「${branch.name}」吗？\n该分支下的对话历史、背包与存档槽位都会被移除，并自动切回主线。`
    : `确认彻底删除分支「${branch.name}」吗？\n该分支下的对话历史、背包与存档槽位都会被移除且无法恢复。`
  const ok = await taskStore.confirm({
    title: '删除分支',
    message: msg,
    confirmText: '彻底删除',
    cancelText: '取消',
    danger: true,
  })
  if (!ok) return

  try {
    await slotStore.deleteBranch(branch.branch_id)
    await sessionStore.refreshAllState()
    taskStore.notify(`已删除分支「${branch.name}」`, 'info')
  } catch (err: any) {
    taskStore.notify(err.message || '删除分支失败', 'error')
  }
}

async function onQuickSave() {
  try {
    const meta = await slotStore.saveManualSlot()
    taskStore.notify(`已保存槽位：${meta.slot_id}`, 'info')
  } catch (err: any) {
    taskStore.notify(err.message || '保存失败', 'error')
  }
}

async function onClearHistory() {
  if (streaming.value) {
    taskStore.notify('当前正在推演中，请先停止生成后再清空', 'warning')
    return
  }
  const ok = await taskStore.confirm({
    title: '清空当前分支历史',
    message: '确认清空当前分支的全部对话历史、分卷与背包并重置回 T0 吗？\n（重置前会自动保留一份保护备份槽位）',
    confirmText: '确认清空',
    cancelText: '取消',
    danger: true,
  })
  if (!ok) return
  clearing.value = true
  try {
    await slotStore.startNewGame('reset_current')
    taskStore.clearLocalTasks()
    await sessionStore.refreshAllState()
    await taskStore.refreshTasks()
    taskStore.notify('已清空所有历史并重置回第 1 卷 · T0', 'info')
  } catch (err: any) {
    taskStore.notify(err.message || '清空历史失败', 'error')
  } finally {
    clearing.value = false
  }
}

function dotClass(status: string) {
  if (status === 'online') return 'dot-online'
  if (status === 'error') return 'dot-error'
  if (status === 'offline') return 'dot-warn'
  return 'dot-disabled'
}
</script>

<template>
  <header class="topbar">
    <div class="topbar-left">
      <div ref="branchBoxRef" class="branch-dropdown">
        <button
          type="button"
          class="branch-trigger"
          :aria-expanded="branchMenuOpen"
          aria-haspopup="listbox"
          aria-label="当前分支"
          @click="toggleBranchMenu"
        >
          <GitBranch :size="14" :stroke-width="1.75" aria-hidden="true" class="muted-icon" />
          <span class="branch-label">{{ activeBranchName }}</span>
          <ChevronDown
            :size="14"
            :stroke-width="1.75"
            aria-hidden="true"
            class="muted-icon branch-chevron"
            :class="{ open: branchMenuOpen }"
          />
        </button>

        <div v-if="branchMenuOpen" class="branch-menu" role="listbox" aria-label="分支列表">
          <div
            v-for="b in displayBranches"
            :key="b.branch_id"
            class="branch-option"
            :class="{ active: b.branch_id === (active?.branch_id || 'main') }"
            role="option"
            :aria-selected="b.branch_id === (active?.branch_id || 'main')"
            @click="onSelectBranch(b.branch_id)"
          >
            <span class="branch-option-main">
              <Check
                v-if="b.branch_id === (active?.branch_id || 'main')"
                :size="13"
                :stroke-width="2.2"
                aria-hidden="true"
                class="branch-check"
              />
              <span v-else class="branch-check-spacer" aria-hidden="true" />
              <span class="branch-option-name" :title="b.name">{{ b.name }}</span>
            </span>
            <button
              v-if="b.branch_id !== 'main'"
              type="button"
              class="branch-del-btn"
              title="删除该分支"
              :aria-label="`删除分支 ${b.name}`"
              @click.stop="onDeleteBranch(b)"
            >
              <Trash2 :size="13" :stroke-width="1.75" aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>

      <span v-if="!preGame" class="episode-pill" :class="{ highlight: turnRatio.isSoft }">
        第{{ active?.episode ?? 1 }}卷 · {{ turnRatio.cur }}/{{ turnRatio.soft }} 轮
      </span>

      <button
        v-if="!preGame"
        class="ios-btn ios-btn-soft compact-btn"
        :disabled="compacting"
        title="归档本卷并开启新会话"
        @click="emit('trigger-compact')"
      >
        <Archive :size="14" :stroke-width="1.75" aria-hidden="true" />
        <span>{{ compacting ? '归档中…' : '结卷' }}</span>
      </button>
    </div>

    <div v-if="!preGame" class="topbar-center">
      <div class="scene-compass" :title="`${save?.location || '未加载存档'} ${save?.time_label ? '· ' + save.time_label : ''}`">
        <svg class="compass-star" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <polygon points="8,1 10,6 15,8 10,10 8,15 6,10 1,8 6,6" stroke="currentColor" stroke-width="1.2" fill="currentColor" fill-opacity="0.25" />
        </svg>
        <MapPin :size="13" :stroke-width="2" aria-hidden="true" class="compass-pin" />
        <span class="loc-text">{{ save?.location || '未加载存档' }}</span>
        <span v-if="save?.time_label" class="time-sep" aria-hidden="true">·</span>
        <span v-if="save?.time_label" class="time-text">{{ save.time_label }}</span>
        <svg class="compass-star" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <polygon points="8,1 10,6 15,8 10,10 8,15 6,10 1,8 6,6" stroke="currentColor" stroke-width="1.2" fill="currentColor" fill-opacity="0.25" />
        </svg>
      </div>
    </div>

    <div class="topbar-right">
      <div v-if="!preGame || showClearHistory" class="center-actions">
        <button v-if="!preGame" class="ios-btn icon-label-btn" title="快速存档 (Ctrl+S)" @click="onQuickSave">
          <Save :size="14" :stroke-width="1.75" aria-hidden="true" />
          <span class="btn-text">存盘</span>
        </button>
        <button v-if="!preGame" class="ios-btn icon-label-btn" title="存读档管理" @click="emit('open-slots')">
          <FolderOpen :size="14" :stroke-width="1.75" aria-hidden="true" />
          <span class="btn-text">存读档</span>
        </button>
        <button v-if="!preGame" class="ios-btn icon-label-btn" title="往卷检索" @click="emit('open-search')">
          <Search :size="14" :stroke-width="1.75" aria-hidden="true" />
          <span class="btn-text">往卷</span>
        </button>
        <button
          v-if="showClearHistory"
          class="ios-btn ios-btn-danger icon-label-btn"
          title="清空当前分支所有历史并重置至 T0（调试用）"
          :disabled="clearing || streaming"
          @click="onClearHistory"
        >
          <Trash2 :size="14" :stroke-width="1.75" aria-hidden="true" />
          <span class="btn-text">{{ clearing ? '清空中…' : '清空' }}</span>
        </button>
      </div>

      <div v-if="!preGame" class="hud-divider" aria-hidden="true" />

      <div class="status-dots">
        <span class="status-chip" :title="`LLM: ${services.llm.message}`">
          <i class="dot" :class="dotClass(services.llm.status)" />
          <span>LLM</span>
        </span>
        <span class="status-chip" :title="`出图: ${services.media.message}`">
          <i class="dot" :class="dotClass(services.media.status)" />
          <span>图</span>
        </span>
        <span class="status-chip" :title="`配音: ${services.tts.message}`">
          <i class="dot" :class="dotClass(services.tts.status)" />
          <span>音</span>
        </span>
      </div>

      <div v-if="!preGame" class="token-meter" :title="tokenTooltip">
        <div class="token-track">
          <div class="token-fill" :style="{ width: `${tokenPercent}%` }" />
        </div>
        <span class="token-label">
          {{ ((lastUsage?.prompt_tokens || tokenEstimate.total_estimated_tokens) / 1000).toFixed(1) }}k
        </span>
      </div>

      <button
        v-if="!preGame"
        class="ios-btn ios-btn-icon right-toggle-btn"
        :class="{ active: rightPanelOpen }"
        title="切换世界态势与在场人物面板"
        aria-label="切换右侧面板"
        @click="emit('toggle-right-panel')"
      >
        <PanelRight :size="15" :stroke-width="1.8" aria-hidden="true" />
      </button>

      <button class="ios-btn ios-btn-icon" title="设置" aria-label="设置" @click="emit('open-settings')">
        <Settings :size="15" :stroke-width="1.8" aria-hidden="true" />
      </button>
    </div>
  </header>
</template>

<style scoped>
.topbar {
  height: 50px;
  padding: 0 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  background: var(--ios-surface);
  border-bottom: 1px solid var(--ios-separator);
  flex-shrink: 0;
  z-index: 20;
}
.topbar-left,
.topbar-right {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-shrink: 0;
}
.topbar-center {
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 1 1 auto;
  min-width: 0;
}
.scene-compass {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 30px;
  padding: 0 12px;
  border-radius: var(--radius-pill);
  background: var(--ios-accent-soft);
  border: 1px solid var(--ios-separator-strong);
  box-shadow: inset 0 0 12px rgba(212, 168, 79, 0.08);
  max-width: 100%;
  min-width: 0;
  overflow: hidden;
}
.compass-star {
  width: 11px;
  height: 11px;
  color: var(--ios-accent);
  flex-shrink: 0;
  animation: soulPulse 3.6s ease-in-out infinite;
}
.compass-pin {
  color: var(--ios-accent);
  flex-shrink: 0;
}
.time-sep {
  color: var(--ios-label-tertiary);
  font-weight: 600;
}
.hud-divider {
  width: 1px;
  height: 18px;
  background: var(--ios-separator);
  flex-shrink: 0;
}
.right-toggle-btn {
  display: none;
}
.right-toggle-btn.active {
  background: var(--ios-accent-soft);
  border-color: var(--ios-separator-strong);
  color: var(--ios-accent);
}
.branch-dropdown {
  position: relative;
}
.branch-trigger {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: var(--ios-fill-secondary);
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  padding: 0 9px;
  height: 32px;
  font-size: 13px;
  font-weight: 500;
  color: var(--ios-label-primary);
  cursor: pointer;
  transition: background var(--transition-fast), border-color var(--transition-fast);
}
.branch-trigger:hover {
  background: var(--ios-fill-primary);
}
.branch-label {
  max-width: 112px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.branch-chevron {
  transition: transform var(--transition-fast);
}
.branch-chevron.open {
  transform: rotate(180deg);
}
.branch-menu {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  min-width: 196px;
  max-width: 260px;
  max-height: 300px;
  overflow-y: auto;
  padding: 5px;
  border-radius: var(--radius-md);
  background: var(--ios-surface);
  border: 1px solid var(--ios-separator);
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.14);
  z-index: 60;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.branch-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  padding: 6px 8px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  font-size: 13px;
  color: var(--ios-label-primary);
  transition: background var(--transition-fast);
}
.branch-option:hover {
  background: var(--ios-fill-secondary);
}
.branch-option.active {
  background: var(--ios-accent-soft);
  color: var(--ios-accent);
  font-weight: 600;
}
.branch-option-main {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  flex: 1;
}
.branch-check {
  flex-shrink: 0;
  color: var(--ios-accent);
}
.branch-check-spacer {
  width: 13px;
  flex-shrink: 0;
}
.branch-option-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.branch-del-btn {
  flex-shrink: 0;
  width: 24px;
  height: 24px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--ios-label-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background var(--transition-fast), color var(--transition-fast);
}
.branch-del-btn:hover {
  background: rgba(255, 59, 48, 0.12);
  color: var(--ios-red);
}
.muted-icon {
  color: var(--ios-label-secondary);
  flex-shrink: 0;
}
.episode-pill {
  height: 28px;
  padding: 0 10px;
  border-radius: var(--radius-pill);
  background: var(--ios-fill-secondary);
  color: var(--ios-label-primary);
  font-size: 12px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  white-space: nowrap;
}
.episode-pill.highlight {
  background: var(--ios-orange-soft);
  color: var(--ios-orange);
}
.loc-group {
  display: flex;
  align-items: center;
  gap: 6px;
  max-width: 260px;
  overflow: hidden;
  padding: 0 8px;
}
.loc-text {
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.time-text {
  font-size: 12px;
  color: var(--ios-label-secondary);
  white-space: nowrap;
}
.center-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}
.status-dots {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 6px;
}
.status-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: var(--ios-label-secondary);
  white-space: nowrap;
}
.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  display: inline-block;
}
.dot-online {
  background: var(--ios-green-dot);
}
.dot-warn {
  background: var(--ios-orange-dot);
}
.dot-error {
  background: var(--ios-red-dot);
}
.dot-disabled {
  background: var(--ios-gray-dot);
}
.token-meter {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 0 4px;
}
.token-track {
  width: 48px;
  height: 5px;
  border-radius: 9999px;
  background: var(--ios-fill-primary);
  overflow: hidden;
}
.token-fill {
  height: 100%;
  background: var(--ios-accent);
  border-radius: 9999px;
  transition: width var(--transition-normal);
}
.token-label {
  font-size: 11px;
  font-family: var(--font-mono);
  color: var(--ios-label-secondary);
}
@media (max-width: 1240px) {
  .right-toggle-btn {
    display: inline-flex;
  }
  .status-dots,
  .token-meter,
  .hud-divider {
    display: none;
  }
}
@media (max-width: 980px) {
  .icon-label-btn .btn-text {
    display: none;
  }
  .icon-label-btn {
    width: 32px;
    padding: 0;
  }
}
</style>
