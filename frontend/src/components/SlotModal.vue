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

const { active, streaming } = storeToRefs(sessionStore)
const { branches, slots, allSlots } = storeToRefs(slotStore)

const selectedBranchId = ref<string>('all')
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
const busyAction = ref<'' | 'fork' | 'overwrite' | 'new_branch' | 'reset_current' | 'switch'>('')

const displayBranches = computed(() => {
  if (branches.value.length > 0) return branches.value
  return [{ branch_id: active.value?.branch_id || 'main', name: '主线', created_at: '' }]
})

const selectedBranchObj = computed(() =>
  displayBranches.value.find((b) => b.branch_id === selectedBranchId.value) || null,
)

const baseSlots = computed(() => (allSlots.value.length > 0 ? allSlots.value : slots.value))

const branchFilteredSlots = computed(() => {
  if (selectedBranchId.value === 'all') return baseSlots.value
  return baseSlots.value.filter((s) => s.branch_id === selectedBranchId.value)
})

const filteredSlots = computed(() => {
  if (filterType.value === 'all') return branchFilteredSlots.value
  return branchFilteredSlots.value.filter((s) => s.slot_type === filterType.value)
})

function branchNameOf(branchId: string) {
  return displayBranches.value.find((b) => b.branch_id === branchId)?.name || branchId
}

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
  slotStore.fetchAllSlots().catch(() => {})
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
  forkBranchName.value = `新周目 · ${slot.label.slice(0, 14)}`
}

async function executeLoad(mode: 'fork' | 'overwrite') {
  if (!confirmLoadSlot.value || busyAction.value) return
  busyAction.value = mode
  try {
    await slotStore.loadSlot(
      confirmLoadSlot.value.slot_id,
      mode,
      mode === 'fork' ? forkBranchName.value.trim() || undefined : undefined,
      confirmLoadSlot.value.branch_id,
    )
    await sessionStore.refreshAllState()
    confirmLoadSlot.value = null
    taskStore.notify(mode === 'fork' ? '已基于该存档开启新周目' : '已读取存档并切换至该时间线', 'info')
    emit('game-loaded')
    emit('close')
  } catch (err: any) {
    taskStore.notify(err.message || '读档失败', 'error')
  } finally {
    busyAction.value = ''
  }
}

async function executeNewGame(mode: 'new_branch' | 'reset_current') {
  if (busyAction.value) return
  busyAction.value = mode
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
    taskStore.notify(mode === 'new_branch' ? '已开启新周目' : '已清空当前周目重开', 'info')
  } catch (err: any) {
    taskStore.notify(err.message || '开新档失败', 'error')
  } finally {
    busyAction.value = ''
  }
}

async function switchToWorldline(branchId: string) {
  if (!branchId || branchId === active.value?.branch_id || busyAction.value) return
  if (streaming.value) {
    taskStore.notify('当前正在推演中，请先停止生成后再切换周目', 'warning')
    return
  }
  busyAction.value = 'switch'
  try {
    await slotStore.switchBranch(branchId)
    await sessionStore.refreshAllState()
    taskStore.notify(`已切换至「${branchNameOf(branchId)}」`, 'info')
    emit('game-loaded')
    emit('close')
  } catch (err: any) {
    taskStore.notify(err.message || '切换周目失败', 'error')
  } finally {
    busyAction.value = ''
  }
}

async function removeWorldline(branch: { branch_id: string; name: string }) {
  if (branch.branch_id === 'main') return
  if (streaming.value) {
    taskStore.notify('当前正在推演中，请先停止生成后再删除周目', 'warning')
    return
  }
  const isCurrent = branch.branch_id === active.value?.branch_id
  const msg = isCurrent
    ? `确认彻底删除当前周目「${branch.name}」吗？\n该周目下的对话历史、背包与存档都会被移除，并自动切回主线。`
    : `确认彻底删除周目「${branch.name}」吗？\n该周目下的对话历史、背包与存档都会被移除且无法恢复。`
  const ok = await taskStore.confirm({
    title: '删除周目存档',
    message: msg,
    confirmText: '彻底删除',
    cancelText: '取消',
    danger: true,
  })
  if (!ok) return
  try {
    await slotStore.deleteBranch(branch.branch_id)
    if (selectedBranchId.value === branch.branch_id) {
      selectedBranchId.value = 'all'
    }
    await sessionStore.refreshAllState()
    await slotStore.fetchAllSlots()
    taskStore.notify(`已删除周目「${branch.name}」`, 'info')
  } catch (err: any) {
    taskStore.notify(err.message || '删除周目失败', 'error')
  }
}

async function removeSlot(slot: SlotMeta) {
  const isProtected = slot.slot_type === 'auto_before_load'
  if (isProtected) {
    const ok = await taskStore.confirm({
      title: '删除自动备份存档',
      message: `确认删除「${branchNameOf(slot.branch_id)}」下的「${slot.label}」吗？删除后该保护备份将无法恢复。`,
      confirmText: '确认删除',
      cancelText: '取消',
      danger: true,
    })
    if (!ok) return
  }
  try {
    await slotStore.deleteSlot(slot.slot_id, slot.branch_id, isProtected)
    if (confirmLoadSlot.value?.slot_id === slot.slot_id && confirmLoadSlot.value?.branch_id === slot.branch_id) {
      confirmLoadSlot.value = null
    }
    taskStore.notify('已移除该存档', 'info')
  } catch (err: any) {
    taskStore.notify(err.message || '删除失败', 'error')
  }
}

function exportBranch() {
  const bid = selectedBranchId.value !== 'all' ? selectedBranchId.value : active.value?.branch_id || 'main'
  window.open(`/api/export/branch?branch_id=${encodeURIComponent(bid)}`, '_blank')
}

async function onImportFile(ev: Event) {
  const files = (ev.target as HTMLInputElement).files
  if (!files || !files[0]) return
  try {
    const res = await slotStore.importBranchZip(files[0])
    await sessionStore.refreshAllState()
    await slotStore.fetchAllSlots()
    taskStore.notify(`已导入周目：${res.branch?.name || ''}`, 'info')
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
            <h2 id="archive-modal-title" class="header-title">时空卷宗 · 存档与新游戏</h2>
            <p class="header-subtitle">统一管理所有周目与存档记录，随时继续旅程或开启新局</p>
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
            <span>新游戏</span>
          </button>
          <button type="button" class="arch-btn" title="导出存档包" @click="exportBranch">
            <Download :size="14" :stroke-width="1.85" aria-hidden="true" />
            <span>导出</span>
          </button>
          <button type="button" class="arch-btn" title="导入存档压缩包" @click="fileInput?.click()">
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
          <div class="panel-title">开启新游戏（重置为第 1 卷 · T0）</div>
          <div class="panel-desc">
            重开前会自动将当前进度备份至「读档前保护」槽位，不会丢失既有探索。
          </div>
          <input
            v-model="newBranchName"
            class="ios-input"
            placeholder="新周目名称（可选，仅新建周目模式生效）"
          />
          <label class="chk-inline">
            <input v-model="autoStartOpening" type="checkbox" />
            <span>开新档后立即进入武魂觉醒开篇生成</span>
          </label>
          <div class="panel-actions">
            <button type="button" class="arch-btn arch-btn-gold" :disabled="Boolean(busyAction)" @click="executeNewGame('new_branch')">
              <GitFork :size="14" :stroke-width="1.9" aria-hidden="true" />
              <span>{{ busyAction === 'new_branch' ? '正在开启新周目…' : '新建空白周目（推荐）' }}</span>
            </button>
            <button type="button" class="arch-btn arch-btn-danger" :disabled="Boolean(busyAction)" @click="executeNewGame('reset_current')">
              <RotateCcw :size="14" :stroke-width="1.9" aria-hidden="true" />
              <span>{{ busyAction === 'reset_current' ? '正在重置周目…' : '清空当前周目重开' }}</span>
            </button>
            <button type="button" class="arch-btn" :disabled="Boolean(busyAction)" @click="showNewGameConfirm = false">取消</button>
          </div>
        </div>

        <!-- Load Mode Confirmation Banner -->
        <div v-if="confirmLoadSlot" class="panel-box load-confirm-panel">
          <div class="panel-title">
            读取存档：{{ confirmLoadSlot.label }}（{{ branchNameOf(confirmLoadSlot.branch_id) }} · 第 {{ confirmLoadSlot.episode }} 卷 · {{ confirmLoadSlot.turn_range }}）
          </div>
          <div class="panel-desc">读档前将自动备份当前状态，可选择基于此档开启新周目，或直接恢复该周目进度。</div>
          <input v-model="forkBranchName" class="ios-input" :disabled="Boolean(busyAction)" placeholder="新周目名称" />
          <div class="panel-actions">
            <button type="button" class="arch-btn arch-btn-gold" :disabled="Boolean(busyAction)" @click="executeLoad('fork')">
              <GitFork :size="14" :stroke-width="1.9" aria-hidden="true" />
              <span>{{ busyAction === 'fork' ? '正在开启新周目…' : '开启新周目继续（推荐）' }}</span>
            </button>
            <button type="button" class="arch-btn arch-btn-danger" :disabled="Boolean(busyAction)" @click="executeLoad('overwrite')">
              <RotateCcw :size="14" :stroke-width="1.9" aria-hidden="true" />
              <span>{{ busyAction === 'overwrite' ? '正在读取存档…' : '恢复并覆盖该周目' }}</span>
            </button>
            <button type="button" class="arch-btn" :disabled="Boolean(busyAction)" @click="confirmLoadSlot = null">取消</button>
          </div>
        </div>

        <!-- Worldline / Playthrough Selector -->
        <div v-if="displayBranches.length > 1" class="worldline-bar">
          <div class="worldline-chips">
            <button
              type="button"
              class="wl-chip"
              :class="{ active: selectedBranchId === 'all' }"
              @click="selectedBranchId = 'all'"
            >
              全部周目 ({{ baseSlots.length }})
            </button>
            <button
              v-for="b in displayBranches"
              :key="b.branch_id"
              type="button"
              class="wl-chip"
              :class="{ active: selectedBranchId === b.branch_id }"
              @click="selectedBranchId = b.branch_id"
            >
              <span>{{ b.name }}</span>
              <span v-if="b.branch_id === (active?.branch_id || 'main')" class="wl-cur-tag">当前</span>
            </button>
          </div>
          <div
            v-if="selectedBranchObj"
            class="worldline-actions"
          >
            <button
              v-if="selectedBranchObj.branch_id !== (active?.branch_id || 'main')"
              type="button"
              class="arch-btn arch-btn-gold"
              :disabled="Boolean(busyAction)"
              @click="switchToWorldline(selectedBranchObj.branch_id)"
            >
              <Play :size="12" :stroke-width="2" fill="currentColor" aria-hidden="true" />
              <span>{{ busyAction === 'switch' ? '切换中…' : '继续此周目' }}</span>
            </button>
            <button
              v-if="selectedBranchObj.branch_id !== 'main'"
              type="button"
              class="arch-btn arch-btn-icon-danger"
              title="删除该周目"
              aria-label="删除该周目"
              @click="removeWorldline(selectedBranchObj)"
            >
              <Trash2 :size="14" :stroke-width="1.8" aria-hidden="true" />
            </button>
          </div>
        </div>

        <!-- Filter Tabs -->
        <div class="filter-bar">
          <div class="ios-segmented">
            <button type="button" :class="{ active: filterType === 'all' }" @click="filterType = 'all'">
              全部存档 ({{ branchFilteredSlots.length }})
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
            :key="`${sl.branch_id}:${sl.slot_id}`"
            class="tablet-card"
            :class="{ selected: confirmLoadSlot?.slot_id === sl.slot_id && confirmLoadSlot?.branch_id === sl.branch_id }"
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
                <span v-if="displayBranches.length > 1" class="branch-badge" :title="branchNameOf(sl.branch_id)">
                  {{ branchNameOf(sl.branch_id) }}
                </span>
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
                type="button"
                class="arch-btn arch-btn-icon-danger"
                title="删除此存档"
                aria-label="删除槽位"
                @click="removeSlot(sl)"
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
  background: rgba(12, 10, 8, 0.62);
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

.worldline-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--ios-surface);
  border: 1px solid var(--ios-separator);
}

.worldline-chips {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  flex: 1;
  min-width: 0;
}

.wl-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 10px;
  border-radius: 999px;
  border: 1px solid var(--ios-separator);
  background: var(--ios-fill-secondary);
  color: var(--ios-label-secondary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: background var(--transition-fast), color var(--transition-fast), border-color var(--transition-fast);
}

.wl-chip:hover {
  color: var(--ios-label-primary);
  border-color: var(--ios-separator-strong);
}

.wl-chip.active {
  background: var(--ios-accent-soft);
  color: var(--ios-accent);
  border-color: var(--ios-accent);
}

.wl-cur-tag {
  padding: 1px 5px;
  border-radius: 999px;
  background: var(--ios-accent);
  color: #fff;
  font-size: 10px;
  line-height: 1.3;
}

.worldline-actions {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.branch-badge {
  padding: 2px 7px;
  border-radius: 999px;
  background: var(--ios-fill-secondary);
  color: var(--ios-label-secondary);
  font-size: 11px;
  font-weight: 600;
  max-width: 120px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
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
