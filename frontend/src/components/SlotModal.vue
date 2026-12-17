<script setup lang="ts">
import { computed, ref } from 'vue'
import { storeToRefs } from 'pinia'
import { Download, FilePlus2, GitFork, RotateCcw, Save, Trash2, Upload, X } from 'lucide-vue-next'
import { useSessionStore } from '../stores/useSessionStore'
import { useSlotStore } from '../stores/useSlotStore'
import { useTaskStore } from '../stores/useTaskStore'
import type { SlotMeta } from '../types'

const emit = defineEmits<{ (e: 'close'): void }>()

const sessionStore = useSessionStore()
const slotStore = useSlotStore()
const taskStore = useTaskStore()

const { active } = storeToRefs(sessionStore)
const { slots } = storeToRefs(slotStore)

const filterType = ref<'all' | 'auto_episode' | 'manual'>('all')
const newLabel = ref('')
const newNote = ref('')
const confirmLoadSlot = ref<SlotMeta | null>(null)
const forkBranchName = ref('')
const showNewGameConfirm = ref(false)
const newBranchName = ref('')
const autoStartOpening = ref(true)
const fileInput = ref<HTMLInputElement | null>(null)

const filteredSlots = computed(() => {
  if (filterType.value === 'all') return slots.value
  return slots.value.filter((s) => s.slot_type === filterType.value)
})

async function createManualSave() {
  try {
    const meta = await slotStore.saveManualSlot(newLabel.value.trim() || undefined, newNote.value.trim())
    newLabel.value = ''
    newNote.value = ''
    taskStore.notify(`已创建存档：${meta.slot_id}`, 'info')
  } catch (err: any) {
    taskStore.notify(err.message || '保存失败', 'error')
  }
}

function openLoadConfirm(slot: SlotMeta) {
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
    showNewGameConfirm.value = false
    emit('close')
    taskStore.notify(mode === 'new_branch' ? '已新建空白分支开新档' : '已清空当前分支重开', 'info')
    if (autoStartOpening.value) {
      await sessionStore.sendMessage('开始游戏', 'ic')
    }
  } catch (err: any) {
    taskStore.notify(err.message || '开新档失败', 'error')
  }
}

async function removeSlot(slotId: string) {
  try {
    await slotStore.deleteSlot(slotId)
    taskStore.notify('已删除槽位', 'info')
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
  <div class="ios-modal-backdrop" @click.self="emit('close')">
    <div class="ios-modal-sheet" style="max-width: 720px">
      <div class="ios-modal-header">
        <h2>存档与读档管理</h2>
        <div class="hdr-actions">
          <button class="ios-btn ios-btn-danger" @click="showNewGameConfirm = !showNewGameConfirm">
            <FilePlus2 :size="14" :stroke-width="1.75" aria-hidden="true" /><span>开新档</span>
          </button>
          <button class="ios-btn" @click="exportBranch">
            <Download :size="14" :stroke-width="1.75" aria-hidden="true" /><span>导出分支</span>
          </button>
          <button class="ios-btn" @click="fileInput?.click()">
            <Upload :size="14" :stroke-width="1.75" aria-hidden="true" /><span>导入分支</span>
          </button>
          <input ref="fileInput" type="file" accept=".zip" hidden @change="onImportFile" />
          <button class="ios-btn ios-btn-icon" aria-label="关闭" @click="emit('close')">
            <X :size="16" :stroke-width="1.75" aria-hidden="true" />
          </button>
        </div>
      </div>

      <div class="ios-modal-body">
        <!-- Quick Manual Save Row -->
        <div class="save-box ios-card">
          <input v-model="newLabel" class="ios-input" placeholder="槽位名称（可选）" />
          <input v-model="newNote" class="ios-input" placeholder="备注（如：进森林前）" />
          <button class="ios-btn ios-btn-primary" @click="createManualSave">
            <Save :size="14" :stroke-width="1.75" aria-hidden="true" /><span>新建手动档</span>
          </button>
        </div>

        <div class="filter-bar">
          <div class="ios-segmented">
            <button :class="{ active: filterType === 'all' }" @click="filterType = 'all'">全部 ({{ slots.length }})</button>
            <button :class="{ active: filterType === 'auto_episode' }" @click="filterType = 'auto_episode'">自动结卷</button>
            <button :class="{ active: filterType === 'manual' }" @click="filterType = 'manual'">手动档</button>
          </div>
        </div>

        <!-- New Game Confirmation Banner -->
        <div v-if="showNewGameConfirm" class="confirm-box new-game-box">
          <div class="cb-title">开新档（重置为第 1 卷 T0 空白档案）</div>
          <div class="cb-note">重置前会自动将当前进度备份至 auto_before_load；新开局会自动加载《01_主控与世界观.txt》引导起名与选开局。</div>
          <input v-model="newBranchName" class="ios-input" placeholder="新分支名称（可选，仅新建分支模式生效）" />
          <label class="chk-inline">
            <input v-model="autoStartOpening" type="checkbox" />
            <span>开新档后立即按设定集引导起名与选择开局</span>
          </label>
          <div class="cb-actions">
            <button class="ios-btn ios-btn-primary" @click="executeNewGame('new_branch')">
              <GitFork :size="14" :stroke-width="1.75" aria-hidden="true" /><span>新建空白分支开新档（推荐）</span>
            </button>
            <button class="ios-btn ios-btn-danger" @click="executeNewGame('reset_current')">
              <RotateCcw :size="14" :stroke-width="1.75" aria-hidden="true" /><span>清空当前分支重开</span>
            </button>
            <button class="ios-btn" @click="showNewGameConfirm = false">取消</button>
          </div>
        </div>

        <!-- Load Mode Confirmation Banner -->
        <div v-if="confirmLoadSlot" class="confirm-box">
          <div class="cb-title">读取槽位：{{ confirmLoadSlot.label }}（{{ confirmLoadSlot.turn_range }}）</div>
          <div class="cb-note">读档前将自动备份当前状态至 auto_before_load。</div>
          <input v-model="forkBranchName" class="ios-input" placeholder="新分支名称" />
          <div class="cb-actions">
            <button class="ios-btn ios-btn-primary" @click="executeLoad('fork')">
              <GitFork :size="14" :stroke-width="1.75" aria-hidden="true" /><span>开启新分支继续（推荐）</span>
            </button>
            <button class="ios-btn ios-btn-danger" @click="executeLoad('overwrite')">
              <RotateCcw :size="14" :stroke-width="1.75" aria-hidden="true" /><span>当前分支回滚覆盖</span>
            </button>
            <button class="ios-btn" @click="confirmLoadSlot = null">取消</button>
          </div>
        </div>

        <!-- Slots List -->
        <div class="slots-grid">
          <div v-for="sl in filteredSlots" :key="sl.slot_id" class="slot-card ios-card">
            <div class="sc-head">
              <div>
                <span class="sc-badge" :class="sl.slot_type">{{ sl.slot_type }}</span>
                <strong class="sc-label">{{ sl.label }}</strong>
              </div>
              <span class="sc-time">{{ sl.created_at.slice(0, 16).replace('T', ' ') }}</span>
            </div>
            <div class="sc-meta">
              <span>第{{ sl.episode }}卷 · {{ sl.turn_range }}</span>
              <span>{{ sl.location || '未知地点' }}</span>
              <span>在场 {{ sl.present_characters.length }} 人</span>
              <span>物品 {{ sl.inventory_count }} 件</span>
            </div>
            <p v-if="sl.note" class="sc-note">备注：{{ sl.note }}</p>
            <p v-if="sl.last_summary_line" class="sc-quote">{{ sl.last_summary_line }}</p>
            <div class="sc-actions">
              <button class="ios-btn ios-btn-soft" @click="openLoadConfirm(sl)">读档</button>
              <button
                v-if="sl.slot_type !== 'auto_before_load'"
                class="ios-btn ios-btn-danger"
                aria-label="删除槽位"
                @click="removeSlot(sl.slot_id)"
              >
                <Trash2 :size="13" :stroke-width="1.75" aria-hidden="true" />
              </button>
            </div>
          </div>
          <div v-if="filteredSlots.length === 0" class="empty-msg">暂无匹配槽位</div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.hdr-actions { display: flex; align-items: center; gap: 6px; }
.save-box { padding: 10px; display: grid; grid-template-columns: 1fr 1fr auto; gap: 8px; margin-bottom: 12px; background: var(--ios-bg-grouped); }
.filter-bar { margin-bottom: 12px; }
.confirm-box { background: var(--ios-accent-soft); border: 1px solid rgba(212, 168, 79, 0.3); border-radius: var(--radius-md); padding: 12px; margin-bottom: 12px; display: flex; flex-direction: column; gap: 8px; }
.new-game-box { background: var(--ios-orange-soft); border-color: rgba(245, 158, 11, 0.35); }
.chk-inline { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--ios-label-primary); }
.cb-title { font-size: 13px; font-weight: 600; }
.cb-note { font-size: 12px; color: var(--ios-label-secondary); }
.cb-actions { display: flex; gap: 8px; flex-wrap: wrap; }
.slots-grid { display: flex; flex-direction: column; gap: 10px; }
.slot-card { padding: 12px; display: flex; flex-direction: column; gap: 6px; }
.sc-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.sc-badge { font-size: 10px; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: var(--ios-fill-primary); color: var(--ios-label-secondary); margin-right: 6px; }
.sc-badge.auto_episode { background: var(--ios-accent-soft); color: var(--ios-accent); }
.sc-badge.auto_before_load { background: var(--ios-orange-soft); color: var(--ios-orange); }
.sc-label { font-size: 14px; }
.sc-time { font-size: 11px; color: var(--ios-label-secondary); font-family: var(--font-mono); }
.sc-meta { display: flex; flex-wrap: wrap; gap: 10px; font-size: 12px; color: var(--ios-label-secondary); }
.sc-note { margin: 0; font-size: 12px; color: var(--ios-accent); }
.sc-quote { margin: 0; font-size: 12px; color: var(--ios-label-primary); background: var(--ios-bg-grouped); padding: 6px 8px; border-radius: 6px; }
.sc-actions { display: flex; justify-content: flex-end; gap: 6px; margin-top: 2px; }
.empty-msg { text-align: center; padding: 24px; color: var(--ios-label-secondary); }
</style>
