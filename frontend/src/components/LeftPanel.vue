<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { storeToRefs } from 'pinia'
import {
  ChevronDown,
  ChevronRight,
  Package,
  Pencil,
  Plus,
  Shirt,
  Trash2,
  User,
  Users,
} from 'lucide-vue-next'
import { useArchiveStore } from '../stores/useArchiveStore'
import { useSessionStore } from '../stores/useSessionStore'
import { useTaskStore } from '../stores/useTaskStore'
import type { InventoryCategory, InventoryItem } from '../types'

const archiveStore = useArchiveStore()
const sessionStore = useSessionStore()
const taskStore = useTaskStore()

const { save, inventory, portraits, wardrobe } = storeToRefs(archiveStore)
const { streaming } = storeToRefs(sessionStore)

const invFilter = ref<'all' | InventoryCategory>('all')
const expandedItemId = ref<string | null>(null)
const wardrobeOpen = ref(false)
const showItemEditor = ref(false)
const editingItemId = ref<string | null>(null)

const itemForm = reactive({
  name: '',
  category: 'key_item' as InventoryCategory,
  quantity: 1,
  equipped: false,
  usable: true,
  summary: '',
  effect_hint: '',
})

const categories: Array<{ key: 'all' | InventoryCategory; label: string }> = [
  { key: 'all', label: '全部' },
  { key: 'equipment', label: '装备' },
  { key: 'consumable', label: '消耗' },
  { key: 'key_item', label: '关键' },
  { key: 'clue', label: '线索' },
]

const filteredInventory = computed(() => {
  if (invFilter.value === 'all') return inventory.value
  return inventory.value.filter((it) => it.category === invFilter.value)
})

const presentCharacters = computed(() => save.value?.present_characters || [])

const HIDDEN_PC_KEYS = new Set(['name', 'pc_name', 'character_name', '姓名', '主角', '主控'])

const pcAttributeEntries = computed(() => {
  const attrs = save.value?.pc?.attributes || {}
  return Object.entries(attrs).filter(
    ([k, v]) => !HIDDEN_PC_KEYS.has(k.trim().toLowerCase()) && String(v ?? '').trim().length > 0,
  )
})

function isLongAttrValue(val: string): boolean {
  return String(val || '').trim().length > 12
}

function portraitUrl(name: string): string | null {
  const rel = portraits.value[name]
  if (!rel) return null
  return `/api/assets/file?ref=${encodeURIComponent(rel)}`
}

function inspectCharacter(name: string) {
  sessionStore.runLocalCommand('查看', name)
}

function useItem(item: InventoryItem) {
  const prefix = item.category === 'equipment' ? '装备' : '使用物品'
  sessionStore.draftInput = `[${prefix}：${item.name}]`
  taskStore.notify(`已填入输入框：[${prefix}：${item.name}]`, 'info')
}

function triggerOutfit(label: string) {
  sessionStore.draftInput = `换衣 ${label}`
  taskStore.notify(`已填入换衣指令：${label}`, 'info')
}

function openCreateItem() {
  editingItemId.value = null
  itemForm.name = ''
  itemForm.category = 'key_item'
  itemForm.quantity = 1
  itemForm.equipped = false
  itemForm.usable = true
  itemForm.summary = ''
  itemForm.effect_hint = ''
  showItemEditor.value = true
}

function openEditItem(item: InventoryItem) {
  editingItemId.value = item.id
  itemForm.name = item.name
  itemForm.category = item.category
  itemForm.quantity = item.quantity
  itemForm.equipped = item.equipped
  itemForm.usable = item.usable
  itemForm.summary = item.summary
  itemForm.effect_hint = item.effect_hint
  showItemEditor.value = true
}

async function saveItemForm() {
  if (!itemForm.name.trim()) return
  try {
    if (editingItemId.value) {
      await archiveStore.updateItem(editingItemId.value, { ...itemForm })
      taskStore.notify('物品已更新', 'info')
    } else {
      await archiveStore.addItem({ ...itemForm })
      taskStore.notify('物品已添加', 'info')
    }
    showItemEditor.value = false
  } catch (err: any) {
    taskStore.notify(err.message || '保存物品失败', 'error')
  }
}

async function requestDropItem(item: InventoryItem) {
  if (streaming.value) {
    taskStore.notify('当前正在推演中，请稍候再操作', 'warning')
    return
  }
  const qtyText = item.quantity > 1 ? `（共 ${item.quantity} 件）` : ''
  const actionText = `[丢弃物品：${item.name}${item.quantity > 1 ? ` x${item.quantity}` : ''}] 我决定丢弃背包中的「${item.name}」${qtyText}。`
  expandedItemId.value = null
  taskStore.notify(`已发起丢弃「${item.name}」行动，交由 GM 结算`, 'info')
  await sessionStore.sendMessage(actionText, 'ic')
}
</script>

<template>
  <aside class="left-panel">
    <!-- Protagonist Card -->
    <section class="panel-section">
      <div class="ios-section-title">
        <span class="title-with-icon">
          <User :size="13" :stroke-width="1.75" aria-hidden="true" />
          主角面板
        </span>
        <span v-if="save?.turn" class="turn-tag">T{{ save.turn }}</span>
      </div>
      <div class="ios-card pc-card">
        <div class="pc-header">
          <span class="pc-name">{{ save?.pc.name || '主角' }}</span>
          <div class="status-pills">
            <span v-for="st in save?.pc.status || []" :key="st" class="mini-pill">{{ st }}</span>
            <span v-if="!save?.pc.status?.length" class="mini-pill neutral">正常</span>
          </div>
        </div>
        <div v-if="pcAttributeEntries.length" class="attr-grid">
          <div
            v-for="[key, val] in pcAttributeEntries"
            :key="key"
            class="attr-row"
            :class="{ stacked: isLongAttrValue(val) }"
          >
            <span class="attr-k">{{ key }}</span>
            <span class="attr-v">{{ val }}</span>
          </div>
        </div>
        <div v-else class="empty-hint">暂无属性条目</div>
      </div>
    </section>

    <!-- Present Characters Portraits -->
    <section class="panel-section">
      <div class="ios-section-title">
        <span class="title-with-icon">
          <Users :size="13" :stroke-width="1.75" aria-hidden="true" />
          在场角色
        </span>
        <span>{{ presentCharacters.length }}</span>
      </div>
      <div class="ios-card chars-card">
        <div v-if="presentCharacters.length" class="char-grid">
          <button
            v-for="name in presentCharacters"
            :key="name"
            class="char-tile"
            :title="`查看 ${name}（0 Token）`"
            @click="inspectCharacter(name)"
          >
            <div class="char-avatar">
              <img v-if="portraitUrl(name)" :src="portraitUrl(name)!" :alt="name" loading="lazy" />
              <span v-else class="char-initial">{{ name.slice(0, 1) }}</span>
            </div>
            <span class="char-name">{{ name }}</span>
          </button>
        </div>
        <div v-else class="empty-hint">当前场景无在场同行角色</div>
      </div>
    </section>

    <!-- Inventory Panel -->
    <section class="panel-section">
      <div class="ios-section-title">
        <span class="title-with-icon">
          <Package :size="13" :stroke-width="1.75" aria-hidden="true" />
          背包 ({{ inventory.length }})
        </span>
        <button class="icon-mini-btn" aria-label="新增物品" @click="openCreateItem">
          <Plus :size="14" :stroke-width="2" aria-hidden="true" />
        </button>
      </div>
      <div class="ios-card inv-card">
        <div class="ios-segmented inv-tabs" role="tablist">
          <button
            v-for="cat in categories"
            :key="cat.key"
            role="tab"
            :aria-selected="invFilter === cat.key"
            :class="{ active: invFilter === cat.key }"
            @click="invFilter = cat.key"
          >
            {{ cat.label }}
          </button>
        </div>

        <div v-if="filteredInventory.length" class="inv-list">
          <div v-for="item in filteredInventory" :key="item.id" class="inv-row">
            <div
              class="inv-main"
              @click="expandedItemId = expandedItemId === item.id ? null : item.id"
            >
              <div class="inv-title-group">
                <span class="inv-name">{{ item.name }}</span>
                <span v-if="item.equipped" class="eq-tag">已装备</span>
              </div>
              <span class="inv-qty">×{{ item.quantity }}</span>
            </div>

            <div v-if="expandedItemId === item.id" class="inv-detail">
              <p v-if="item.summary" class="inv-summary">{{ item.summary }}</p>
              <p v-if="item.effect_hint" class="inv-hint">{{ item.effect_hint }}</p>
              <div class="inv-actions">
                <button v-if="item.usable" class="ios-btn ios-btn-soft sm-btn" @click="useItem(item)">
                  {{ item.category === 'equipment' ? '装备' : '使用' }}
                </button>
                <button class="ios-btn sm-btn" aria-label="编辑物品" @click="openEditItem(item)">
                  <Pencil :size="12" :stroke-width="1.75" aria-hidden="true" />
                </button>
                <button
                  class="ios-btn ios-btn-danger sm-btn"
                  title="发起丢弃行动（由 GM 剧情与状态补丁处理）"
                  aria-label="丢弃物品"
                  :disabled="streaming"
                  @click="requestDropItem(item)"
                >
                  <Trash2 :size="12" :stroke-width="1.75" aria-hidden="true" />
                </button>
              </div>
            </div>
          </div>
        </div>
        <div v-else class="empty-hint">暂无物品</div>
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
      <div v-if="wardrobeOpen" class="ios-card wardrobe-body">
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

    <!-- Manual Item Editor Modal -->
    <div v-if="showItemEditor" class="ios-modal-backdrop" @click.self="showItemEditor = false">
      <div class="ios-modal-sheet" style="max-width: 440px">
        <div class="ios-modal-header">
          <h2>{{ editingItemId ? '编辑物品' : '新增物品' }}</h2>
          <button class="ios-btn" @click="showItemEditor = false">取消</button>
        </div>
        <div class="ios-modal-body form-stack">
          <label class="field">
            <span>名称</span>
            <input v-model="itemForm.name" class="ios-input" placeholder="如：火漆密信" />
          </label>
          <div class="field-row">
            <label class="field">
              <span>分类</span>
              <select v-model="itemForm.category" class="ios-select">
                <option value="equipment">装备</option>
                <option value="consumable">消耗品</option>
                <option value="key_item">关键道具</option>
                <option value="clue">线索</option>
              </select>
            </label>
            <label class="field">
              <span>数量</span>
              <input v-model.number="itemForm.quantity" type="number" min="1" class="ios-input" />
            </label>
          </div>
          <label class="field">
            <span>简介</span>
            <textarea v-model="itemForm.summary" rows="2" class="ios-textarea" />
          </label>
          <label class="field">
            <span>用途提示</span>
            <input v-model="itemForm.effect_hint" class="ios-input" />
          </label>
          <div class="check-row">
            <label><input v-model="itemForm.equipped" type="checkbox" /> 已装备</label>
            <label><input v-model="itemForm.usable" type="checkbox" /> 可直接使用</label>
          </div>
        </div>
        <div class="ios-modal-footer">
          <button class="ios-btn ios-btn-primary" @click="saveItemForm">保存</button>
        </div>
      </div>
    </div>
  </aside>
</template>

<style scoped>
.left-panel {
  height: 100%;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  border-right: 1px solid var(--ios-separator);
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
.turn-tag {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--ios-label-secondary);
}
.pc-card,
.chars-card,
.inv-card,
.wardrobe-body {
  padding: 12px;
}
.pc-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}
.pc-name {
  font-size: 15px;
  font-weight: 600;
}
.status-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
.mini-pill {
  font-size: 11px;
  padding: 2px 7px;
  border-radius: var(--radius-pill);
  background: var(--ios-orange-soft);
  color: var(--ios-orange);
  font-weight: 500;
}
.mini-pill.neutral {
  background: var(--ios-green-soft);
  color: var(--ios-green);
}
.attr-grid {
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.attr-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  font-size: 13px;
  padding-top: 7px;
  border-top: 1px solid var(--ios-separator);
}
.attr-row.stacked {
  flex-direction: column;
  align-items: stretch;
  gap: 3px;
}
.attr-k {
  color: var(--ios-label-secondary);
  font-size: 12px;
  white-space: nowrap;
  flex-shrink: 0;
}
.attr-v {
  font-weight: 500;
  text-align: right;
  min-width: 0;
  line-height: 1.45;
  word-break: break-word;
  color: var(--ios-label-primary);
}
.attr-row.stacked .attr-v {
  text-align: left;
  font-size: 12.5px;
}
.char-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(66px, 1fr));
  gap: 8px;
}
.char-tile {
  border: 1px solid var(--ios-separator);
  background: var(--ios-bg-grouped);
  border-radius: var(--radius-md);
  padding: 6px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 5px;
  transition: background var(--transition-fast);
}
.char-tile:hover {
  background: var(--ios-fill-hover);
}
.char-avatar {
  width: 48px;
  height: 48px;
  border-radius: 10px;
  overflow: hidden;
  background: var(--ios-surface);
  display: flex;
  align-items: center;
  justify-content: center;
}
.char-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.char-initial {
  font-size: 16px;
  font-weight: 600;
  color: var(--ios-accent);
}
.char-name {
  font-size: 12px;
  font-weight: 500;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.icon-mini-btn {
  width: 24px;
  height: 24px;
  border-radius: 6px;
  border: none;
  background: var(--ios-fill-primary);
  color: var(--ios-accent);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.icon-mini-btn:hover {
  background: var(--ios-accent-soft);
}
.inv-tabs {
  width: 100%;
  margin-bottom: 10px;
}
.inv-tabs button {
  flex: 1;
  padding: 4px 4px;
}
.inv-list {
  display: flex;
  flex-direction: column;
}
.inv-row {
  border-top: 1px solid var(--ios-separator);
  padding: 8px 0;
}
.inv-row:first-child {
  border-top: none;
  padding-top: 2px;
}
.inv-main {
  display: flex;
  align-items: center;
  justify-content: space-between;
  cursor: pointer;
}
.inv-title-group {
  display: flex;
  align-items: center;
  gap: 6px;
}
.inv-name {
  font-size: 13px;
  font-weight: 500;
}
.eq-tag {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: var(--radius-pill);
  background: var(--ios-accent-soft);
  color: var(--ios-accent);
  font-weight: 600;
}
.inv-qty {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--ios-label-secondary);
}
.inv-detail {
  margin-top: 6px;
  padding: 8px;
  border-radius: var(--radius-sm);
  background: var(--ios-bg-grouped);
}
.inv-summary {
  margin: 0 0 4px;
  font-size: 12px;
  color: var(--ios-label-primary);
}
.inv-hint {
  margin: 0 0 8px;
  font-size: 12px;
  color: var(--ios-label-secondary);
}
.inv-actions {
  display: flex;
  gap: 6px;
}
.sm-btn {
  height: 26px;
  padding: 0 8px;
  font-size: 12px;
}
.accordion-trigger {
  width: 100%;
  padding: 11px 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13px;
  font-weight: 600;
  color: var(--ios-label-primary);
}
.wardrobe-body {
  margin-top: 6px;
}
.wardrobe-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.wardrobe-item {
  text-align: left;
  border: none;
  background: var(--ios-bg-grouped);
  border-radius: var(--radius-sm);
  padding: 7px 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.wardrobe-item:hover {
  background: var(--ios-fill-hover);
}
.w-label {
  font-size: 13px;
  font-weight: 500;
}
.w-desc {
  font-size: 12px;
  color: var(--ios-label-secondary);
}
.empty-hint {
  font-size: 12px;
  color: var(--ios-label-secondary);
  text-align: center;
  padding: 10px 4px;
}
.form-stack {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--ios-label-secondary);
  flex: 1;
}
.field-row {
  display: flex;
  gap: 10px;
}
.check-row {
  display: flex;
  gap: 16px;
  font-size: 13px;
}
</style>
