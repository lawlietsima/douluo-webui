<script setup lang="ts">
import { computed, ref } from 'vue'
import { storeToRefs } from 'pinia'
import {
  Archive,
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

const props = defineProps<{
  rightOpen: boolean
}>()

const emit = defineEmits<{
  (e: 'open-slots'): void
  (e: 'open-search'): void
  (e: 'open-settings'): void
  (e: 'toggle-right'): void
  (e: 'trigger-compact'): void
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

async function onSwitchBranch(ev: Event) {
  const bid = (ev.target as HTMLSelectElement).value
  if (!bid || bid === active.value?.branch_id) return
  try {
    await slotStore.switchBranch(bid)
    await sessionStore.refreshAllState()
    taskStore.notify('已切换分支', 'info')
  } catch (err: any) {
    taskStore.notify(err.message || '切换分支失败', 'error')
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
  const ok = window.confirm(
    '确认清空当前分支的全部对话历史、分卷与背包并重置回 T0 吗？（重置前会自动保留一份保护备份槽位）',
  )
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
      <div class="branch-box">
        <GitBranch :size="14" :stroke-width="1.75" aria-hidden="true" class="muted-icon" />
        <select
          class="branch-select"
          :value="active?.branch_id || 'main'"
          aria-label="当前分支"
          @change="onSwitchBranch"
        >
          <option v-for="b in branches" :key="b.branch_id" :value="b.branch_id">
            {{ b.name }}
          </option>
          <option v-if="branches.length === 0" value="main">主线</option>
        </select>
      </div>

      <span class="episode-pill" :class="{ highlight: turnRatio.isSoft }">
        第{{ active?.episode ?? 1 }}卷 · {{ turnRatio.cur }}/{{ turnRatio.soft }} 轮
      </span>

      <button
        class="ios-btn ios-btn-soft"
        :disabled="compacting"
        @click="emit('trigger-compact')"
      >
        <Archive :size="14" :stroke-width="1.75" aria-hidden="true" />
        <span>{{ compacting ? '归档中…' : '归档并开新会话' }}</span>
      </button>
    </div>

    <div class="topbar-center">
      <div class="loc-group" :title="save?.location || ''">
        <MapPin :size="14" :stroke-width="1.75" aria-hidden="true" class="muted-icon" />
        <span class="loc-text">{{ save?.location || '未加载存档' }}</span>
        <span v-if="save?.time_label" class="time-text">{{ save.time_label }}</span>
      </div>

      <div class="center-actions">
        <button class="ios-btn" title="快速存档 (Ctrl+S)" @click="onQuickSave">
          <Save :size="14" :stroke-width="1.75" aria-hidden="true" />
          <span>存盘</span>
        </button>
        <button class="ios-btn" @click="emit('open-slots')">
          <FolderOpen :size="14" :stroke-width="1.75" aria-hidden="true" />
          <span>存读档</span>
        </button>
        <button class="ios-btn" @click="emit('open-search')">
          <Search :size="14" :stroke-width="1.75" aria-hidden="true" />
          <span>往卷检索</span>
        </button>
        <button
          v-if="showClearHistory"
          class="ios-btn ios-btn-danger"
          title="清空当前分支所有历史并重置至 T0（调试用）"
          :disabled="clearing || streaming"
          @click="onClearHistory"
        >
          <Trash2 :size="14" :stroke-width="1.75" aria-hidden="true" />
          <span>{{ clearing ? '清空中…' : '清空历史' }}</span>
        </button>
      </div>
    </div>

    <div class="topbar-right">
      <div class="status-dots">
        <span class="status-chip" :title="services.llm.message">
          <i class="dot" :class="dotClass(services.llm.status)" />
          <span>LLM</span>
        </span>
        <span class="status-chip" :title="services.media.message">
          <i class="dot" :class="dotClass(services.media.status)" />
          <span>出图</span>
        </span>
        <span class="status-chip" :title="services.tts.message">
          <i class="dot" :class="dotClass(services.tts.status)" />
          <span>配音</span>
        </span>
      </div>

      <div class="token-meter" :title="tokenTooltip">
        <div class="token-track">
          <div class="token-fill" :style="{ width: `${tokenPercent}%` }" />
        </div>
        <span class="token-label">
          {{ ((lastUsage?.prompt_tokens || tokenEstimate.total_estimated_tokens) / 1000).toFixed(1) }}k
        </span>
      </div>

      <button class="ios-btn ios-btn-icon" aria-label="设置" @click="emit('open-settings')">
        <Settings :size="16" :stroke-width="1.75" aria-hidden="true" />
      </button>

      <button
        class="ios-btn ios-btn-icon"
        :class="{ 'ios-btn-soft': props.rightOpen }"
        aria-label="切换右侧栏"
        @click="emit('toggle-right')"
      >
        <PanelRight :size="16" :stroke-width="1.75" aria-hidden="true" />
      </button>
    </div>
  </header>
</template>

<style scoped>
.topbar {
  height: 52px;
  padding: 0 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  background: var(--ios-surface-elevated);
  backdrop-filter: saturate(180%) blur(20px);
  border-bottom: 1px solid var(--ios-separator);
  flex-shrink: 0;
  z-index: 20;
}
.topbar-left,
.topbar-center,
.topbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.branch-box {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  background: var(--ios-fill-secondary);
  border-radius: var(--radius-sm);
  padding: 0 8px;
  height: 32px;
}
.branch-select {
  border: none;
  background: transparent;
  font-size: 13px;
  font-weight: 500;
  outline: none;
  max-width: 120px;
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
@media (max-width: 1180px) {
  .status-dots,
  .token-meter {
    display: none;
  }
}
</style>
