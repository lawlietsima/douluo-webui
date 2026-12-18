<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { storeToRefs } from 'pinia'
import TopBar from './components/TopBar.vue'
import LeftPanel from './components/LeftPanel.vue'
import ChatPane from './components/ChatPane.vue'
import RightPanel from './components/RightPanel.vue'
import GameStartScreen from './components/GameStartScreen.vue'
import OpeningLoadingScreen from './components/OpeningLoadingScreen.vue'
import SlotModal from './components/SlotModal.vue'
import HandoffConfirmModal from './components/HandoffConfirmModal.vue'
import SearchHistoryModal from './components/SearchHistoryModal.vue'
import SettingsModal from './components/SettingsModal.vue'
import ConflictModal from './components/ConflictModal.vue'
import ConfirmDialog from './components/ConfirmDialog.vue'
import { useArchiveStore } from './stores/useArchiveStore'
import { useSessionStore } from './stores/useSessionStore'
import { useSlotStore } from './stores/useSlotStore'
import { useTaskStore } from './stores/useTaskStore'
import type { EpisodeSummary } from './types'

const archiveStore = useArchiveStore()
const sessionStore = useSessionStore()
const slotStore = useSlotStore()
const taskStore = useTaskStore()

const { archiveExists, archiveRoot, conflicts } = storeToRefs(archiveStore)
const { active, messages, archivedEpisodes, episodeSettings, streaming } = storeToRefs(sessionStore)
const { branches, slots, handoffSummary, pendingCompaction, compacting } = storeToRefs(slotStore)
const { toastMessage, toastLevel } = storeToRefs(taskStore)

const SESSION_KEY = 'douluo_in_game_session'
const hasTabSession = typeof window !== 'undefined' && window.sessionStorage.getItem(SESSION_KEY) === '1'

const showMainMenu = ref(!hasTabSession)
const openingLoading = ref(false)
const slotModalNewGame = ref(false)
const showSlots = ref(false)
const showSearch = ref(false)
const showSettings = ref(false)
const showEditHandoff = ref(false)
const rightPanelOpen = ref(false)

const hasActiveGame = computed(
  () =>
    messages.value.length > 0 ||
    archivedEpisodes.value.length > 0 ||
    (active.value?.total_turn ?? 0) > 0,
)

const activeBranchName = computed(() => {
  const curId = active.value?.branch_id || 'main'
  const found = branches.value.find((b) => b.branch_id === curId)
  return found?.name || '主线'
})

function enterGameSession() {
  sessionStorage.setItem(SESSION_KEY, '1')
  showMainMenu.value = false
}

function returnToMainMenu() {
  showSettings.value = false
  sessionStorage.removeItem(SESSION_KEY)
  showMainMenu.value = true
}

async function startOpeningWithLoading() {
  enterGameSession()
  openingLoading.value = true
  try {
    await sessionStore.sendMessage('开始游戏', 'ic')
  } finally {
    openingLoading.value = false
  }
}

function onStartGameFromMenu() {
  if (hasActiveGame.value) {
    slotModalNewGame.value = true
    showSlots.value = true
    return
  }
  startOpeningWithLoading()
}

function onCancelOpeningLoading() {
  sessionStore.stopStreaming()
  openingLoading.value = false
  if (!hasActiveGame.value) {
    returnToMainMenu()
  }
}

async function triggerCompact() {
  try {
    const draft = await slotStore.requestCompaction()
    if (episodeSettings.value.handoff_mode === 'auto') {
      await slotStore.commitCompaction(draft)
      await sessionStore.refreshAllState()
      taskStore.notify('已完成结卷归档并开启新会话', 'info')
    }
  } catch (err: any) {
    taskStore.notify(err.message || '结卷压缩失败，当前会话已保留', 'error')
  }
}

async function onConfirmCompaction(summary: EpisodeSummary) {
  try {
    await slotStore.commitCompaction(summary)
    await sessionStore.refreshAllState()
    taskStore.notify(`已归档第 ${summary.episode} 卷并开启第 ${summary.episode + 1} 卷`, 'info')
  } catch (err: any) {
    taskStore.notify(err.message || '提交结卷失败', 'error')
  }
}

async function onSaveHandoffEdit(summary: EpisodeSummary) {
  try {
    await slotStore.updateHandoff(summary)
    showEditHandoff.value = false
    taskStore.notify('交接纪要已更新', 'info')
  } catch (err: any) {
    taskStore.notify(err.message || '更新失败', 'error')
  }
}

async function onResolveConflict(strategy: 'reload' | 'overwrite') {
  try {
    await archiveStore.resolveConflict(strategy)
    await sessionStore.refreshAllState()
    taskStore.notify(strategy === 'reload' ? '已重新载入外部修改' : '已保留 WebUI 状态', 'info')
  } catch (err: any) {
    taskStore.notify(err.message || '冲突处理失败', 'error')
  }
}

function onGlobalKeydown(ev: KeyboardEvent) {
  if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 's') {
    if (showMainMenu.value) return
    ev.preventDefault()
    slotStore
      .saveManualSlot()
      .then((m) => taskStore.notify(`已保存槽位：${m.slot_id}`, 'info'))
      .catch((e) => taskStore.notify(e.message || '保存失败', 'error'))
    return
  }

  if (ev.key === 'Escape' && !ev.defaultPrevented) {
    // 主菜单不通过 Esc 唤起设置；仅在游戏内且无其他弹窗时唤起
    if (showMainMenu.value || openingLoading.value) return
    if (
      !showSettings.value &&
      !showSlots.value &&
      !showSearch.value &&
      !showEditHandoff.value &&
      !pendingCompaction.value &&
      !conflicts.value.length
    ) {
      ev.preventDefault()
      showSettings.value = true
    }
  }
}

onMounted(async () => {
  window.addEventListener('keydown', onGlobalKeydown)
  try {
    await sessionStore.refreshAllState()
    await taskStore.refreshTasks()
    if (hasTabSession && !hasActiveGame.value) {
      sessionStorage.removeItem(SESSION_KEY)
      showMainMenu.value = true
    }
  } catch (err: any) {
    taskStore.notify(err.message || '初始化加载失败', 'error')
  }
})

onUnmounted(() => {
  window.removeEventListener('keydown', onGlobalKeydown)
})
</script>

<template>
  <div class="workbench">
    <TopBar
      v-if="!showMainMenu"
      :right-panel-open="rightPanelOpen"
      @open-slots="slotModalNewGame = false; showSlots = true"
      @open-search="showSearch = true"
      @open-settings="showSettings = true"
      @trigger-compact="triggerCompact"
      @toggle-right-panel="rightPanelOpen = !rightPanelOpen"
    />

    <div v-if="!archiveExists" class="missing-banner">
      <span>档案目录未找到：{{ archiveRoot }}</span>
      <button class="ios-btn ios-btn-primary" @click="showSettings = true">前往设置</button>
    </div>

    <GameStartScreen
      v-if="showMainMenu"
      :branch-name="activeBranchName"
      :slot-count="slots.length"
      :has-active-game="hasActiveGame"
      :active-episode="active?.episode ?? 1"
      :active-turn="active?.episode_turn ?? 0"
      :streaming="streaming"
      @continue-game="enterGameSession"
      @start-game="onStartGameFromMenu"
      @open-slots="slotModalNewGame = false; showSlots = true"
      @open-settings="showSettings = true"
    />

    <div v-else class="columns">
      <LeftPanel />
      <ChatPane
        @open-slots="slotModalNewGame = false; showSlots = true"
        @open-handoff-edit="showEditHandoff = true"
        @start-opening="startOpeningWithLoading"
      />
      <div
        v-if="rightPanelOpen"
        class="right-drawer-backdrop"
        aria-hidden="true"
        @click="rightPanelOpen = false"
      />
      <div class="right-panel-slot" :class="{ 'drawer-open': rightPanelOpen }">
        <RightPanel
          @open-slots="slotModalNewGame = false; showSlots = true; rightPanelOpen = false"
          @open-handoff-edit="showEditHandoff = true; rightPanelOpen = false"
        />
      </div>
    </div>

    <!-- Full-screen Opening Generation Loading Overlay -->
    <OpeningLoadingScreen v-if="openingLoading" @cancel="onCancelOpeningLoading" />

    <!-- Modals -->
    <SlotModal
      v-if="showSlots"
      :in-game="!showMainMenu"
      :initial-new-game="slotModalNewGame"
      @close="showSlots = false; slotModalNewGame = false"
      @game-loaded="enterGameSession"
      @new-game-started="(autoOpen) => autoOpen ? startOpeningWithLoading() : enterGameSession()"
    />
    <SearchHistoryModal v-if="showSearch" @close="showSearch = false" />
    <SettingsModal
      v-if="showSettings"
      :in-game="!showMainMenu"
      @close="showSettings = false"
      @return-to-title="returnToMainMenu"
    />

    <HandoffConfirmModal
      v-if="pendingCompaction"
      mode="compact"
      :initial-summary="pendingCompaction"
      :compacting="compacting"
      @close="slotStore.pendingCompaction = null"
      @confirm="onConfirmCompaction"
      @regenerate="triggerCompact"
    />

    <HandoffConfirmModal
      v-if="showEditHandoff"
      mode="edit"
      :initial-summary="
        handoffSummary || {
          episode: Math.max(1, (active?.episode || 1) - 1),
          turn_range: '',
          title: '',
          volume_digest: [],
          scene_end_snapshot: '',
          events: [],
          open_promises: [],
          clues_hooks: [],
          relationship_nuance: [],
          tone_anchor: '',
        }
      "
      @close="showEditHandoff = false"
      @confirm="onSaveHandoffEdit"
    />

    <ConflictModal
      v-if="conflicts.length"
      :changed-files="conflicts"
      @resolve="onResolveConflict"
    />

    <ConfirmDialog />

    <!-- Toast -->
    <div v-if="toastMessage" class="ios-toast" :class="toastLevel" role="status">
      {{ toastMessage }}
    </div>
  </div>
</template>

<style scoped>
.workbench {
  height: 100vh;
  width: 100vw;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.missing-banner {
  padding: 8px 16px;
  background: var(--ios-orange-soft);
  color: var(--ios-orange);
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13px;
  border-bottom: 1px solid var(--ios-separator);
}
.columns {
  flex: 1;
  min-height: 0;
  overflow: hidden;
  display: grid;
  grid-template-columns: 306px minmax(0, 1fr) 296px;
  grid-template-rows: minmax(0, 1fr);
  position: relative;
}
.columns.is-pregame {
  grid-template-columns: minmax(0, 1fr);
}
.right-panel-slot {
  min-height: 0;
  height: 100%;
  overflow: hidden;
}
.right-drawer-backdrop {
  display: none;
}
@media (max-width: 1240px) {
  .columns {
    grid-template-columns: 280px minmax(0, 1fr);
  }
  .columns.is-pregame {
    grid-template-columns: minmax(0, 1fr);
  }
  .right-drawer-backdrop {
    display: block;
    position: fixed;
    inset: 50px 0 0 0;
    background: rgba(0, 0, 0, 0.45);
    z-index: 35;
  }
  .right-panel-slot {
    position: fixed;
    top: 50px;
    right: 0;
    bottom: 0;
    width: 300px;
    z-index: 40;
    transform: translateX(100%);
    transition: transform var(--transition-normal);
    box-shadow: -8px 0 28px rgba(0, 0, 0, 0.35);
  }
  .right-panel-slot.drawer-open {
    transform: translateX(0);
  }
}
@media (max-width: 900px) {
  .columns {
    grid-template-columns: 248px minmax(0, 1fr);
  }
  .columns.is-pregame {
    grid-template-columns: minmax(0, 1fr);
  }
}
.ios-toast {
  position: fixed;
  bottom: 20px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 200;
  max-width: min(640px, 92vw);
  max-height: 160px;
  overflow-y: auto;
  padding: 9px 16px;
  border-radius: 14px;
  background: rgba(28, 28, 30, 0.92);
  color: #ffffff;
  font-size: 13px;
  line-height: 1.45;
  word-break: break-word;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.18);
}
.ios-toast.warning {
  background: #b25000;
}
.ios-toast.error {
  background: #d70015;
}
</style>
