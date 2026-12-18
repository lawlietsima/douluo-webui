<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { storeToRefs } from 'pinia'
import {
  BookMarked,
  Clock,
  Download,
  FilePlus2,
  GitFork,
  MapPin,
  Package,
  Play,
  Plus,
  RotateCcw,
  Save,
  Trash2,
  Upload,
  Users,
  X,
} from 'lucide-vue-next'
import SvgGameOrnament from './SvgGameOrnament.vue'
import { useSessionStore } from '../stores/useSessionStore'
import { useSlotStore } from '../stores/useSlotStore'
import { useTaskStore } from '../stores/useTaskStore'
import type { SlotMeta } from '../types'

const props = defineProps<{
  inGame?: boolean
  initialNewGame?: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'game-loaded'): void
  (e: 'new-game-started', autoOpening: boolean): void
}>()

const sessionStore = useSessionStore()
const slotStore = useSlotStore()
const taskStore = useTaskStore()

const { active } = storeToRefs(sessionStore)
const { slots } = storeToRefs(slotStore)

const filterType = ref<'all' | 'auto_episode' | 'manual'>('all')
const showCreateSave = ref(false)
const newLabel = ref('')
const newNote = ref('')
const confirmLoadSlot = ref<SlotMeta | null>(null)
const forkBranchName = ref('')
const showNewGameConfirm = ref(Boolean(props.initialNewGame))
const newBranchName = ref('')
const autoStartOpening = ref(true)
const fileInput = ref<HTMLInputElement | null>(null)

const filteredSlots = computed(() => {
  if (filterType.value === 'all') return slots.value
  return slots.value.filter((s) => s.slot_type === filterType.value)
})

function slotTypeLabel(t: string) {
  if (t === 'manual') return '手动存档'
  if (t === 'auto_episode') return '自动结卷'
  if (t === 'auto_before_load') return '读档前保护'
  return t
}

function handleKeydown(ev: KeyboardEvent) {
  if (ev.key !== 'Escape') return
  ev.preventDefault()
  if (confirmLoadSlot.value) {
    confirmLoadSlot.value = null
    return
  }
  if (showNewGameConfirm.value) {
    showNewGameConfirm.value = false
    return
  }
  emit('close')
}

onMounted(() => {
  window.addEventListener('keydown', handleKeydown)
})

onUnmounted(() => {
  window.removeEventListener('keydown', handleKeydown)
})

async function createManualSave() {
  try {
    const meta = await slotStore.saveManualSlot(newLabel.value.trim() || undefined, newNote.value.trim())
    newLabel.value = ''
    newNote.value = ''
    showCreateSave.value = false
    taskStore.notify(`已刻录存档：${meta.label || meta.slot_id}`, 'info')
  } catch (err: any) {
    taskStore.notify(err.message || '保存失败', 'error')
  }
}

function openLoadConfirm(slot: SlotMeta) {
  showNewGameConfirm.value = false
  confirmLoadSlot.value = slot
  forkBranchName.value = `分支 · ${slot.label.slice(0, 14)}`
}

async function executeLoad(mode: 'fork' | 'overwrite') {
  if (!confirmLoadSlot.value) return
  try {
    await slotStore.loadSlot(
      confirmLoadSlot.value.slot_id,
      mode,
      mode === 'fork' ? forkBranchName.value.trim() || undefined : undefined,
    )
    await sessionStore.refreshAllState()
    confirmLoadSlot.value = null
    taskStore.notify(mode === 'fork' ? '已基于该存档开启新分支' : '已在当前分支读档覆盖', 'info')
    emit('game-loaded')
    emit('close')
  } catch (err: any) {
    taskStore.notify(err.message || '读档失败', 'error')
  }
}

async function executeNewGame(mode: 'new_branch' | 'reset_current') {
  try {
    await slotStore.startNewGame(
      mode,
      mode === 'new_branch' ? newBranchName.value.trim() || undefined : undefined,
    )
    taskStore.clearLocalTasks()
    await sessionStore.refreshAllState()
    await taskStore.refreshTasks()
    const shouldAutoOpen = autoStartOpening.value
    showNewGameConfirm.value = false
    emit('new-game-started', shouldAutoOpen)
    emit('close')
    taskStore.notify(mode === 'new_branch' ? '已新建空白分支开新档' : '已清空当前分支重开', 'info')
  } catch (err: any) {
    taskStore.notify(err.message || '开新档失败', 'error')
  }
}

async function removeSlot(slotId: string) {
  try {
    await slotStore.deleteSlot(slotId)
    if (confirmLoadSlot.value?.slot_id === slotId) confirmLoadSlot.value = null
    taskStore.notify('已移除该存档', 'info')
  } catch (err: any) {
    taskStore.notify(err.message || '删除失败', 'error')
  }
}

function exportBranch() {
  const bid = active.value?.branch_id || 'main'
  window.open(`/api/export/branch?branch_id=${encodeURIComponent(bid)}`, '_blank')
}

async function onImportFile(ev: Event) {
  const files = (ev.target as HTMLInputElement).files
  if (!files || !files[0]) return
  try {
    const res = await slotStore.importBranchZip(files[0])
    await sessionStore.refreshAllState()
    taskStore.notify(`已导入分支：${res.branch?.name || ''}`, 'info')
  } catch (err: any) {
    taskStore.notify(err.message || '导入失败', 'error')
  } finally {
    if (fileInput.value) fileInput.value.value = ''
  }
}
</script>

<template>
  <div class="archive-backdrop" @click.self="emit('close')">
    <div class="archive-shell" role="dialog" aria-modal="true" aria-labelledby="archive-modal-title">
      <SvgGameOrnament variant="corners" class="shell-ornament" />

      <!-- Header -->
      <header class="archive-header">
        <div class="header-title-group">
          <div class="header-emblem" aria-hidden="true">
            <BookMarked :size="17" :stroke-width="1.9" />
          </div>
          <div>
            <h2 id="archive-modal-title" class="header-title">时空卷宗 · 存读档</h2>
            <p class="header-subtitle">择一卷记忆石碑继续旅程，或开辟新的平行时间线</p>
          </div>
        </div>

        <div class="hdr-actions">
          <button
            v-if="inGame"
            type="button"
            class="arch-btn arch-btn-gold"
            @click="showCreateSave = !showCreateSave"
          >
            <Plus :size="14" :stroke-width="2.1" aria-hidden="true" />
            <span>记录此刻</span>
          </button>
          <button
            type="button"
            class="arch-btn arch-btn-warn"
            @click="confirmLoadSlot = null; showNewGameConfirm = !showNewGameConfirm"
          >
            <FilePlus2 :size="14" :stroke-width="1.85" aria-hidden="true" />
            <span>开新档</span>
          </button>
          <button type="button" class="arch-btn" title="导出当前分支" @click="exportBranch">
            <Download :size="14" :stroke-width="1.85" aria-hidden="true" />
            <span>导出</span>
          </button>
          <button type="button" class="arch-btn" title="导入分支压缩包" @click="fileInput?.click()">
            <Upload :size="14" :stroke-width="1.85" aria-hidden="true" />
            <span>导入</span>
          </button>
          <input ref="fileInput" type="file" accept=".zip" hidden @change="onImportFile" />
          <button
            type="button"
            class="ios-btn ios-btn-icon close-btn"
            title="关闭 (Esc)"
            aria-label="关闭"
            @click="emit('close')"
          >
            <X :size="16" :stroke-width="1.8" aria-hidden="true" />
          </button>
        </div>
      </header>

      <div class="archive-body">
        <!-- Collapsible Create Save Bar -->
        <div v-if="showCreateSave && inGame" class="panel-box save-creator">
          <div class="panel-title">
            <Save :size="14" :stroke-width="1.9" aria-hidden="true" />
            <span>刻录当前时刻为手动存档</span>
          </div>
          <div class="save-inputs">
            <input v-model="newLabel" class="ios-input" placeholder="存档名称（如：武魂觉醒前）" />
            <input v-model="newNote" class="ios-input" placeholder="备注（可选）" />
            <button type="button" class="arch-btn arch-btn-gold" @click="createManualSave">
              <Save :size="13" :stroke-width="2" aria-hidden="true" />
              <span>确认刻录</span>
            </button>
          </div>
        </div>

        <!-- New Game Confirmation Banner -->
        <div v-if="showNewGameConfirm" class="panel-box new-game-panel">
          <div class="panel-title">开辟新局（重置为第 1 卷 · T0）</div>
          <div class="panel-desc">
            重开前会自动将当前进度备份至「读档前保护」槽位，不会丢失既有探索。
          </div>
          <input
            v-model="newBranchName"
            class="ios-input"
            placeholder="新分支名称（可选，仅新建分支模式生效）"
          />
          <label class="chk-inline">
            <input v-model="autoStartOpening" type="checkbox" />
            <span>开新档后立即进入武魂觉醒开篇生成</span>
          </label>
          <div class="panel-actions">
            <button type="button" class="arch-btn arch-btn-gold" @click="executeNewGame('new_branch')">
              <GitFork :size="14" :stroke-width="1.9" aria-hidden="true" />
              <span>新建空白分支开新档（推荐）</span>
            </button>
            <button type="button" class="arch-btn arch-btn-danger" @click="executeNewGame('reset_current')">
              <RotateCcw :size="14" :stroke-width="1.9" aria-hidden="true" />
              <span>清空当前分支重开</span>
            </button>
            <button type="button" class="arch-btn" @click="showNewGameConfirm = false">取消</button>
          </div>
        </div>

        <!-- Load Mode Confirmation Banner -->
        <div v-if="confirmLoadSlot" class="panel-box load-confirm-panel">
          <div class="panel-title">
            读取档案：{{ confirmLoadSlot.label }}（第 {{ confirmLoadSlot.episode }} 卷 · {{ confirmLoadSlot.turn_range }}）
          </div>
          <div class="panel-desc">读档前将自动备份当前状态，可选择开辟新分支或直接覆盖当前分支。</div>
          <input v-model="forkBranchName" class="ios-input" placeholder="新分支名称" />
          <div class="panel-actions">
            <button type="button" class="arch-btn arch-btn-gold" @click="executeLoad('fork')">
              <GitFork :size="14" :stroke-width="1.9" aria-hidden="true" />
              <span>开启新分支继续（推荐）</span>
            </button>
            <button type="button" class="arch-btn arch-btn-danger" @click="executeLoad('overwrite')">
              <RotateCcw :size="14" :stroke-width="1.9" aria-hidden="true" />
              <span>覆盖当前分支</span>
            </button>
            <button type="button" class="arch-btn" @click="confirmLoadSlot = null">取消</button>
          </div>
        </div>

        <!-- Filter Tabs -->
        <div class="filter-bar">
          <div class="ios-segmented">
            <button type="button" :class="{ active: filterType === 'all' }" @click="filterType = 'all'">
              全部卷宗 ({{ slots.length }})
            </button>
            <button type="button" :class="{ active: filterType === 'auto_episode' }" @click="filterType = 'auto_episode'">
              自动结卷
            </button>
            <button type="button" :class="{ active: filterType === 'manual' }" @click="filterType = 'manual'">
              手动存档
            </button>
          </div>
        </div>

        <!-- Game-Styled Slot Tablets -->
        <div class="tablets-list">
          <article
            v-for="sl in filteredSlots"
            :key="sl.slot_id"
            class="tablet-card"
            :class="{ selected: confirmLoadSlot?.slot_id === sl.slot_id }"
          >
            <!-- Left Volume Medallion -->
            <div class="tablet-medallion" aria-hidden="true">
              <span class="med-ep">第{{ sl.episode }}卷</span>
              <span class="med-turn">{{ sl.turn_range }}</span>
            </div>

            <!-- Middle Info -->
            <div class="tablet-main">
              <div class="tablet-head">
                <span class="type-badge" :class="sl.slot_type">{{ slotTypeLabel(sl.slot_type) }}</span>
                <strong class="tablet-title">{{ sl.label }}</strong>
                <span class="tablet-time">
                  <Clock :size="11" :stroke-width="1.8" aria-hidden="true" />
                  <span>{{ sl.created_at.slice(0, 16).replace('T', ' ') }}</span>
                </span>
              </div>

              <div class="tablet-meta">
                <span class="meta-chip">
                  <MapPin :size="12" :stroke-width="1.8" aria-hidden="true" />
                  <span>{{ sl.location || '未知地点' }}</span>
                </span>
                <span class="meta-chip">
                  <Users :size="12" :stroke-width="1.8" aria-hidden="true" />
                  <span>在场 {{ sl.present_characters.length }} 人</span>
                </span>
                <span class="meta-chip">
                  <Package :size="12" :stroke-width="1.8" aria-hidden="true" />
                  <span>物品 {{ sl.inventory_count }} 件</span>
                </span>
              </div>

              <p v-if="sl.note" class="tablet-note">备注：{{ sl.note }}</p>
              <p v-if="sl.last_summary_line" class="tablet-quote">“{{ sl.last_summary_line }}”</p>
            </div>

            <!-- Right Game Actions -->
            <div class="tablet-actions">
              <button
                type="button"
                class="arch-btn arch-btn-gold load-btn"
                @click="openLoadConfirm(sl)"
              >
                <Play :size="13" :stroke-width="2.1" fill="currentColor" aria-hidden="true" />
                <span>读取此档</span>
              </button>
              <button
                v-if="sl.slot_type !== 'auto_before_load'"
                type="button"
                class="arch-btn arch-btn-icon-danger"
                title="删除此存档"
                aria-label="删除槽位"
                @click="removeSlot(sl.slot_id)"
              >
                <Trash2 :size="14" :stroke-width="1.8" aria-hidden="true" />
              </button>
            </div>
          </article>

          <div v-if="filteredSlots.length === 0" class="empty-msg">
            暂无匹配的记忆卷宗
          </div>
        </div>
      </div>

      <footer class="archive-footer">
        <span class="footer-hint">按 <kbd class="kbd-chip">Esc</kbd> 关闭卷宗</span>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.archive-backdrop {
  position: fixed;
  inset: 0;
  z-index: 120;
  background: rgba(12, 10, 8, 0.56);
  backdrop-filter: blur(8px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}

.archive-shell {
  position: relative;
  width: min(860px, 100%);
  max-height: min(86vh, 760px);
  display: flex;
  flex-direction: column;
  background: var(--ios-bg-elevated);
  border: 1px solid var(--ios-separator-strong);
  border-radius: 16px;
  box-shadow: var(--shadow-sheet);
  overflow: hidden;
}

.shell-ornament {
  pointer-events: none;
}

.archive-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 16px 22px;
  background: var(--ios-surface);
  border-bottom: 1px solid var(--ios-separator);
  flex-wrap: wrap;
}

.header-title-group {
  display: flex;
  align-items: center;
  gap: 12px;
}

.header-emblem {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--ios-accent-soft);
  color: var(--ios-accent);
  border: 1px solid var(--ios-separator-strong);
}

.header-title {
  margin: 0;
  font-family: var(--font-serif);
  font-size: 18px;
  font-weight: 800;
  letter-spacing: 0.08em;
  color: var(--ios-label-primary);
}

.header-subtitle {
  margin: 2px 0 0;
  font-size: 12px;
  color: var(--ios-label-secondary);
}

.hdr-actions {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
}

.archive-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 16px 22px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

/* Sculpted Game Buttons */
.arch-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 34px;
  padding: 0 12px;
  border-radius: 8px;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid var(--ios-separator-strong);
  background: var(--ios-surface);
  color: var(--ios-label-primary);
  transition: all var(--transition-fast);
}

.arch-btn:hover {
  border-color: var(--ios-accent);
  color: var(--ios-accent);
}

.arch-btn-gold {
  color: var(--ios-on-accent);
  border-color: rgba(255, 228, 168, 0.55);
  background: linear-gradient(180deg, var(--ios-accent) 0%, var(--ios-accent-hover) 100%);
  box-shadow: 0 3px 10px var(--ios-accent-soft);
}

.arch-btn-gold:hover {
  color: var(--ios-on-accent);
  filter: brightness(1.06);
}

.arch-btn-warn {
  color: var(--ios-orange);
  background: var(--ios-orange-soft);
  border-color: rgba(217, 119, 6, 0.35);
}

.arch-btn-danger {
  color: var(--ios-red);
  background: var(--ios-red-soft);
  border-color: rgba(220, 38, 38, 0.35);
}

.arch-btn-icon-danger {
  width: 34px;
  padding: 0;
  color: var(--ios-label-tertiary);
}

.arch-btn-icon-danger:hover {
  color: var(--ios-red);
  border-color: rgba(220, 38, 38, 0.4);
  background: var(--ios-red-soft);
}

/* Panels */
.panel-box {
  padding: 14px 16px;
  border-radius: 12px;
  background: var(--ios-surface);
  border: 1px solid var(--ios-separator-strong);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.load-confirm-panel {
  background: var(--ios-accent-soft);
  border-color: var(--ios-accent);
}

.new-game-panel {
  background: var(--ios-orange-soft);
  border-color: rgba(217, 119, 6, 0.42);
}

.panel-title {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 13.5px;
  font-weight: 700;
  color: var(--ios-label-primary);
}

.panel-desc {
  font-size: 12px;
  color: var(--ios-label-secondary);
}

.save-inputs {
  display: grid;
  grid-template-columns: 1fr 1fr auto;
  gap: 8px;
}

.panel-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.chk-inline {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: 12.5px;
  color: var(--ios-label-primary);
}

.filter-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

/* Tablet Cards */
.tablets-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.tablet-card {
  display: grid;
  grid-template-columns: 76px minmax(0, 1fr) auto;
  gap: 14px;
  align-items: center;
  padding: 13px 15px;
  border-radius: 12px;
  background: var(--ios-surface);
  border: 1px solid var(--ios-separator);
  box-shadow: var(--shadow-card);
  transition: border-color var(--transition-fast), transform var(--transition-fast), box-shadow var(--transition-fast);
}

.tablet-card:hover {
  border-color: var(--ios-separator-strong);
  transform: translateY(-1px);
}

.tablet-card.selected {
  border-color: var(--ios-accent);
  box-shadow: 0 0 0 2px var(--ios-accent-soft);
}

.tablet-medallion {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 64px;
  border-radius: 10px;
  background: var(--ios-bg-grouped);
  border: 1px solid var(--ios-separator-strong);
  text-align: center;
  padding: 4px;
}

.med-ep {
  font-family: var(--font-serif);
  font-size: 13px;
  font-weight: 800;
  color: var(--ios-accent);
}

.med-turn {
  margin-top: 2px;
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--ios-label-secondary);
}

.tablet-main {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.tablet-head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.type-badge {
  font-size: 10.5px;
  font-weight: 700;
  padding: 2px 7px;
  border-radius: 5px;
  background: var(--ios-fill-primary);
  color: var(--ios-label-secondary);
}

.type-badge.manual {
  background: var(--ios-accent-soft);
  color: var(--ios-accent);
}

.type-badge.auto_episode {
  background: var(--ios-green-soft);
  color: var(--ios-green);
}

.type-badge.auto_before_load {
  background: var(--ios-orange-soft);
  color: var(--ios-orange);
}

.tablet-title {
  font-size: 14.5px;
  color: var(--ios-label-primary);
}

.tablet-time {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  color: var(--ios-label-tertiary);
  font-family: var(--font-mono);
}

.tablet-meta {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.meta-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: var(--ios-label-secondary);
}

.tablet-note {
  margin: 0;
  font-size: 12px;
  color: var(--ios-accent);
}

.tablet-quote {
  margin: 0;
  font-size: 12px;
  color: var(--ios-label-secondary);
  background: var(--ios-bg-grouped);
  padding: 6px 10px;
  border-radius: 7px;
  border-left: 2px solid var(--ios-accent);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tablet-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.load-btn {
  min-width: 96px;
}

.empty-msg {
  text-align: center;
  padding: 36px 16px;
  color: var(--ios-label-tertiary);
  font-size: 13.5px;
}

.archive-footer {
  padding: 10px 22px;
  background: var(--ios-surface);
  border-top: 1px solid var(--ios-separator);
  display: flex;
  justify-content: flex-end;
}

.footer-hint {
  font-size: 11.5px;
  color: var(--ios-label-tertiary);
}

.kbd-chip {
  display: inline-flex;
  padding: 1px 6px;
  border-radius: 5px;
  border: 1px solid var(--ios-separator-strong);
  background: var(--ios-bg-grouped);
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: var(--ios-label-secondary);
}

@media (max-width: 680px) {
  .save-inputs {
    grid-template-columns: 1fr;
  }
  .tablet-card {
    grid-template-columns: 1fr;
  }
  .tablet-medallion {
    flex-direction: row;
    height: auto;
    gap: 8px;
    padding: 6px 10px;
    justify-content: flex-start;
  }
  .tablet-actions {
    justify-content: flex-end;
  }
}
</style>
