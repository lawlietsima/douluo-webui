<script setup lang="ts">
import { ref } from 'vue'
import { storeToRefs } from 'pinia'
import {
  Activity,
  BookOpen,
  ChevronDown,
  ChevronRight,
  // Compass,
  HardDrive,
} from 'lucide-vue-next'
// import { useArchiveStore } from '../stores/useArchiveStore'
import { useSessionStore } from '../stores/useSessionStore'
import { useSlotStore } from '../stores/useSlotStore'
import { useTaskStore } from '../stores/useTaskStore'

const emit = defineEmits<{
  (e: 'open-slots'): void
  (e: 'open-handoff-edit'): void
}>()

// const archiveStore = useArchiveStore()
const sessionStore = useSessionStore()
const slotStore = useSlotStore()
const taskStore = useTaskStore()

// const { quests } = storeToRefs(archiveStore)
const { lastSliceHits } = storeToRefs(sessionStore)
const { slots, volumes, handoffSummary } = storeToRefs(slotStore)
const { tasks } = storeToRefs(taskStore)

const memoryOpen = ref(false)
const diagOpen = ref(true)

function slotBadge(type: string) {
  if (type === 'auto_episode') return '结卷'
  if (type === 'auto_before_load') return '保护'
  return '手动'
}
</script>

<template>
  <aside class="right-panel">
    <!-- 支线台账模块暂已注释
    <section class="panel-section">
      <div class="ios-section-title">
        <span class="title-with-icon">
          <Compass :size="13" :stroke-width="1.75" aria-hidden="true" />
          支线台账
        </span>
        <span>{{ quests.length }}</span>
      </div>
      <div class="ios-card section-card">
        <div v-if="quests.length" class="quest-list">
          <div v-for="(q, idx) in quests" :key="idx" class="quest-row">
            <div class="quest-head">
              <span class="quest-name">{{ q.name }}</span>
              <span
                class="q-status"
                :class="q.status.includes('完成') ? 'done' : 'active'"
              >
                {{ q.status }}
              </span>
            </div>
            <p v-if="q.note" class="quest-note">{{ q.note }}</p>
          </div>
        </div>
        <div v-else class="empty-hint">暂无支线记录</div>
      </div>
    </section>
    -->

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
</style>
