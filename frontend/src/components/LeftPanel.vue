<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import {
  Flame,
  Package,
  Pencil,
  Plus,
  Sparkles,
  Trash2,
  User,
  Zap,
} from 'lucide-vue-next'
import { useArchiveStore } from '../stores/useArchiveStore'
import { useSessionStore } from '../stores/useSessionStore'
import { useSlotStore } from '../stores/useSlotStore'
import { useTaskStore } from '../stores/useTaskStore'
import SvgGameOrnament from './SvgGameOrnament.vue'
import type { InventoryCategory, InventoryItem } from '../types'

const emit = defineEmits<{
  (e: 'open-slots'): void
  (e: 'open-handoff-edit'): void
}>()

const archiveStore = useArchiveStore()
const sessionStore = useSessionStore()
const slotStore = useSlotStore()
const taskStore = useTaskStore()

const { save, inventory, portraits } = storeToRefs(archiveStore)
const { active, streaming } = storeToRefs(sessionStore)

const invFilter = ref<'all' | InventoryCategory>('all')
const expandedItemId = ref<string | null>(null)
const showItemEditor = ref(false)
const editingItemId = ref<string | null>(null)

watch(
  () => active.value?.branch_id,
  () => {
    expandedItemId.value = null
    showItemEditor.value = false
    editingItemId.value = null
  },
)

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
const STRUCTURED_PC_KEYS = new Set(['武魂', '魂力', '魂环', '属性偏向', '金钱', '出身', '性别'])

const pcAttrs = computed(() => save.value?.pc?.attributes || {})

const pcPortraitUrl = computed(() => {
  const name = save.value?.pc?.name
  return name ? portraits.value[name] || '' : ''
})

const pcMartialSoul = computed(() => {
  const raw = String(pcAttrs.value['武魂'] ?? '').trim()
  if (!raw) return null
  const m = raw.match(/^(.+?)\s*[（(](.+?)[）)]$/)
  return m ? { name: m[1].trim(), tag: m[2].trim() } : { name: raw, tag: '' }
})

const pcSoulPower = computed(() => {
  const raw = String(pcAttrs.value['魂力'] ?? '').trim()
  if (!raw) return null
  const m = raw.match(/^(.+?)\s*[（(](.+?)[）)]$/)
  return m ? { main: m[1].trim(), note: m[2].trim() } : { main: raw, note: '' }
})

const pcBias = computed(() => String(pcAttrs.value['属性偏向'] ?? '').trim())
const pcGender = computed(() => String(pcAttrs.value['性别'] ?? '').trim())
const pcOrigin = computed(() => String(pcAttrs.value['出身'] ?? '').trim())

interface ParsedSpiritRing {
  indexLabel: string
  name: string
  tierText: string
  tier: 'white' | 'yellow' | 'purple' | 'black' | 'red' | 'empty'
}

const pcSpiritRings = computed<ParsedSpiritRing[]>(() => {
  const raw = String(pcAttrs.value['魂环'] ?? '').trim()
  if (!raw || raw === '无') return []
  const parts = raw.split(/\s*[·、]\s*/).filter(Boolean)
  return parts.map((part, idx) => {
    const isEmpty = /未取|空缺|暂无/.test(part)
    let tier: ParsedSpiritRing['tier'] = 'white'
    if (isEmpty) tier = 'empty'
    else if (/十万年|红/.test(part)) tier = 'red'
    else if (/万年|黑/.test(part)) tier = 'black'
    else if (/千年|紫/.test(part)) tier = 'purple'
    else if (/百年|黄/.test(part)) tier = 'yellow'
    else if (/十年|白/.test(part)) tier = 'white'

    const m = part.match(/^(第?[一二三四五六七八九十百\d]+环)?\s*(.+?)\s*(?:[（(](.+?)[）)])?$/)
    const indexLabel = m?.[1] || `${idx + 1}环`
    let name = (m?.[2] || part).trim()
    let tierText = (m?.[3] || (isEmpty ? '未吸收' : '')).trim()
    if (isEmpty && /^(未取|空缺|暂无)$/.test(name)) {
      name = `${indexLabel}空位`
      tierText = '未吸收'
    }
    return { indexLabel, name, tierText, tier }
  })
})

function cnNumToArabic(text: string): string {
  if (!/^[零一二两三四五六七八九十百千万]+$/.test(text)) return text
  const digits: Record<string, number> = {
    零: 0, 一: 1, 二: 2, 两: 2, 三: 3, 四: 4,
    五: 5, 六: 6, 七: 7, 八: 8, 九: 9,
  }
  const units: Record<string, number> = { 十: 10, 百: 100, 千: 1000, 万: 10000 }
  let total = 0
  let section = 0
  let num = 0
  for (const ch of text) {
    if (ch in digits) {
      num = digits[ch]
    } else if (ch in units) {
      const u = units[ch]
      if (u === 10000) {
        section = (section + num) * u
        total += section
        section = 0
      } else {
        section += (num === 0 && u === 10 ? 1 : num) * u
      }
      num = 0
    }
  }
  return String(total + section + num)
}

const pcCurrencyParts = computed(() => {
  const raw = String(pcAttrs.value['金钱'] ?? '').trim()
  if (!raw) return []
  const parts = raw.split(/[、，,]/).map((s) => s.trim()).filter(Boolean)
  return parts.map((text) => {
    let coin: 'gold' | 'silver' | 'copper' | 'other' = 'other'
    let label = ''
    if (/金/.test(text)) {
      coin = 'gold'
      label = '金'
    } else if (/银/.test(text)) {
      coin = 'silver'
      label = '银'
    } else if (/铜/.test(text)) {
      coin = 'copper'
      label = '铜'
    }
    const stripped = text
      .replace(/^(金魂币|银魂币|铜魂币|金币|银币|铜币)/, '')
      .replace(/(枚|个)$/, '')
      .trim()
    const amount = cnNumToArabic(stripped || text)
    return { raw: text, label, amount, coin }
  })
})

const pcExtraAttributeEntries = computed(() => {
  return Object.entries(pcAttrs.value).filter(
    ([k, v]) =>
      !HIDDEN_PC_KEYS.has(k.trim().toLowerCase()) &&
      !STRUCTURED_PC_KEYS.has(k.trim()) &&
      String(v ?? '').trim().length > 0,
  )
})

function slotBadge(type: string) {
  if (type === 'auto_episode') return '结卷'
  if (type === 'auto_before_load') return '保护'
  return '手动'
}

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
    <div class="left-scroll-body">
      <!-- Protagonist Card -->
      <section class="panel-section">
      <div class="ios-section-title">
        <span class="title-with-icon">
          <User :size="13" :stroke-width="1.75" aria-hidden="true" />
          主角面板
        </span>
        <span v-if="save?.turn" class="turn-tag">T{{ save.turn }}</span>
      </div>
      <div class="ios-card pc-card game-frame-card">
        <SvgGameOrnament variant="corners" :active="true" />
        <SvgGameOrnament variant="flame-border" :active="false" />
        <!-- Hero Header -->
        <div class="pc-hero">
          <div class="pc-avatar-wrap">
            <SvgGameOrnament variant="halo" />
            <div class="pc-avatar">
              <img v-if="pcPortraitUrl" :src="pcPortraitUrl" :alt="save?.pc.name || '主角'" />
              <span v-else>{{ (save?.pc.name || '主').slice(0, 1) }}</span>
            </div>
          </div>
          <div class="pc-identity">
            <div class="pc-name-row">
              <span class="pc-name">{{ save?.pc.name || '主角' }}</span>
              <span v-if="pcGender || pcBias" class="pc-meta-chip">
                {{ [pcGender, pcBias].filter(Boolean).join(' · ') }}
              </span>
            </div>
            <div v-if="pcOrigin" class="pc-origin" :title="pcOrigin">{{ pcOrigin }}</div>
          </div>
        </div>

        <!-- Status Buff/Debuff Strip -->
        <div class="pc-status-bar">
          <span v-for="st in save?.pc.status || []" :key="st" class="mini-pill">{{ st }}</span>
          <span v-if="!save?.pc.status?.length" class="mini-pill neutral">状态正常</span>
        </div>

        <!-- Core Combat HUD: 武魂 + 魂力 -->
        <div v-if="pcMartialSoul || pcSoulPower" class="pc-combat-grid">
          <div v-if="pcMartialSoul" class="hud-tile soul">
            <div class="hud-label">
              <Flame :size="12" :stroke-width="2" aria-hidden="true" />
              <span>武魂</span>
            </div>
            <div class="hud-value">{{ pcMartialSoul.name }}</div>
            <div v-if="pcMartialSoul.tag" class="hud-sub">{{ pcMartialSoul.tag }}</div>
          </div>
          <div v-if="pcSoulPower" class="hud-tile power">
            <div class="hud-label">
              <Zap :size="12" :stroke-width="2" aria-hidden="true" />
              <span>魂力</span>
            </div>
            <div class="hud-value">{{ pcSoulPower.main }}</div>
            <div v-if="pcSoulPower.note" class="hud-sub warn">{{ pcSoulPower.note }}</div>
          </div>
        </div>

        <!-- Spirit Rings Array -->
        <div v-if="pcSpiritRings.length" class="pc-rings-box">
          <div class="hud-block-title">
            <Sparkles :size="12" :stroke-width="2" aria-hidden="true" />
            <span>魂环配置</span>
          </div>
          <div class="rings-list">
            <div
              v-for="(ring, idx) in pcSpiritRings"
              :key="`${ring.indexLabel}-${idx}`"
              class="ring-chip"
              :class="`tier-${ring.tier}`"
            >
              <svg class="ring-orb-svg" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <circle cx="12" cy="12" r="9" class="ring-outer" stroke-width="2" />
                <circle cx="12" cy="12" r="5.5" class="ring-inner" stroke-width="1.2" stroke-dasharray="4 3" />
                <circle cx="12" cy="12" r="2" class="ring-core" />
              </svg>
              <div class="ring-info">
                <span class="ring-name">{{ ring.name }}</span>
                <span v-if="ring.tierText" class="ring-tier">{{ ring.tierText }}</span>
              </div>
            </div>
          </div>
        </div>

        <!-- Currency Bar -->
        <div v-if="pcCurrencyParts.length" class="pc-currency-bar">
          <div class="currency-chips">
            <span
              v-for="c in pcCurrencyParts"
              :key="c.raw"
              class="currency-chip"
              :class="`coin-${c.coin}`"
              :title="c.raw"
            >
              <i class="coin-badge" aria-hidden="true">{{ c.label || '币' }}</i>
              <span class="coin-amt">{{ c.amount }}</span>
            </span>
          </div>
        </div>

        <!-- Extra/Custom Attributes -->
        <div v-if="pcExtraAttributeEntries.length" class="attr-grid pc-extra-attrs">
          <div
            v-for="[key, val] in pcExtraAttributeEntries"
            :key="key"
            class="attr-row"
            :class="{ stacked: isLongAttrValue(val) }"
          >
            <span class="attr-k">{{ key }}</span>
            <span class="attr-v">{{ val }}</span>
          </div>
        </div>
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
    </div>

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
  overflow: hidden;
  display: flex;
  flex-direction: column;
  border-right: 1px solid var(--ios-separator);
  background: var(--ios-bg-grouped);
}
.left-scroll-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 14px;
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
.pc-card {
  position: relative;
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.card-trace-svg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  z-index: 1;
}
.trace-rect {
  fill: none;
  stroke: var(--ios-accent);
  stroke-width: 1.25;
  stroke-dasharray: 48 192;
  stroke-linecap: round;
  opacity: 0.45;
  animation: borderTrace 8s linear infinite;
}
.pc-hero {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 4px 2px;
  position: relative;
  z-index: 2;
}
.pc-avatar-wrap {
  position: relative;
  width: 50px;
  height: 50px;
  margin-left: 4px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}
.pc-avatar {
  width: 46px;
  height: 46px;
  border-radius: 50%;
  flex-shrink: 0;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, var(--ios-accent) 0%, #8a5a18 100%);
  color: var(--ios-on-accent);
  font-size: 18px;
  font-weight: 700;
  border: 1.5px solid var(--ios-separator-strong);
  box-shadow: 0 3px 10px rgba(0, 0, 0, 0.25);
}
.pc-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.pc-identity {
  min-width: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.pc-name-row {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.pc-name {
  font-size: 16px;
  font-weight: 700;
  color: var(--ios-label-primary);
  white-space: nowrap;
  flex-shrink: 0;
  letter-spacing: -0.01em;
}
.pc-meta-chip {
  font-size: 11px;
  font-weight: 600;
  padding: 1px 7px;
  border-radius: var(--radius-pill);
  background: var(--ios-accent-soft);
  color: var(--ios-accent);
  white-space: nowrap;
}
.pc-origin {
  font-size: 11.5px;
  color: var(--ios-label-secondary);
  line-height: 1.35;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.pc-status-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  padding-bottom: 2px;
}
.mini-pill {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: var(--radius-pill);
  background: var(--ios-orange-soft);
  color: var(--ios-orange);
  font-weight: 600;
  line-height: 1.3;
}
.mini-pill.neutral {
  background: var(--ios-green-soft);
  color: var(--ios-green);
}
.pc-combat-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}
.hud-tile {
  background: var(--ios-bg-grouped);
  border: 1px solid var(--ios-separator);
  border-radius: var(--radius-md);
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}
.hud-tile.soul {
  border-left: 3px solid #f97316;
}
.hud-tile.power {
  border-left: 3px solid var(--ios-accent);
}
.hud-label {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  font-weight: 600;
  color: var(--ios-label-secondary);
}
.hud-value {
  font-size: 13px;
  font-weight: 700;
  color: var(--ios-label-primary);
  line-height: 1.3;
  word-break: break-word;
}
.hud-sub {
  font-size: 11px;
  color: var(--ios-label-secondary);
  line-height: 1.3;
}
.hud-sub.warn {
  color: var(--ios-orange);
}
.pc-rings-box {
  background: var(--ios-bg-grouped);
  border: 1px solid var(--ios-separator);
  border-radius: var(--radius-md);
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.hud-block-title {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11px;
  font-weight: 600;
  color: var(--ios-label-secondary);
}
.rings-list {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.ring-chip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 5px 9px;
  border-radius: 9px;
  background: var(--ios-surface);
  border: 1px solid var(--ios-separator);
  min-width: 0;
}
.ring-orb-svg {
  width: 18px;
  height: 18px;
  flex-shrink: 0;
  color: #94a3b8;
}
.ring-orb-svg .ring-outer {
  stroke: currentColor;
  opacity: 0.9;
}
.ring-orb-svg .ring-inner {
  stroke: currentColor;
  opacity: 0.72;
  transform-origin: 12px 12px;
  animation: soulSpinSlow 10s linear infinite;
}
.ring-orb-svg .ring-core {
  fill: currentColor;
  opacity: 0.85;
}
.ring-chip.tier-white .ring-orb-svg {
  color: #94a3b8;
}
.ring-chip.tier-yellow .ring-orb-svg {
  color: #eab308;
  filter: drop-shadow(0 0 4px rgba(234, 179, 8, 0.45));
}
.ring-chip.tier-purple .ring-orb-svg {
  color: #a855f7;
  filter: drop-shadow(0 0 4px rgba(168, 85, 247, 0.45));
}
.ring-chip.tier-black .ring-orb-svg {
  color: #475569;
  filter: drop-shadow(0 0 4px rgba(71, 85, 105, 0.45));
}
.ring-chip.tier-red .ring-orb-svg {
  color: #ef4444;
  filter: drop-shadow(0 0 5px rgba(239, 68, 68, 0.55));
}
.ring-chip.tier-empty {
  border-style: dashed;
  opacity: 0.72;
}
.ring-chip.tier-empty .ring-orb-svg {
  color: #94a3b8;
  opacity: 0.45;
}
.ring-info {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-width: 0;
  flex: 1;
}
.ring-name {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ios-label-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.ring-tier {
  font-size: 11px;
  color: var(--ios-label-secondary);
  white-space: nowrap;
  flex-shrink: 0;
}
.pc-currency-bar {
  display: flex;
  align-items: center;
  padding: 6px 8px;
  border-radius: var(--radius-md);
  background: var(--ios-bg-grouped);
  border: 1px solid var(--ios-separator);
}
.currency-chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  width: 100%;
}
.currency-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  font-weight: 600;
  color: var(--ios-label-primary);
  white-space: nowrap;
}
.coin-badge {
  width: 17px;
  height: 17px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-style: normal;
  font-size: 10px;
  font-weight: 700;
  color: #ffffff;
  background: #94a3b8;
  flex-shrink: 0;
}
.currency-chip.coin-gold .coin-badge {
  background: linear-gradient(135deg, #fbbf24 0%, #d97706 100%);
  box-shadow: 0 1px 4px rgba(217, 119, 6, 0.3);
}
.currency-chip.coin-silver .coin-badge {
  background: linear-gradient(135deg, #cbd5e1 0%, #64748b 100%);
}
.currency-chip.coin-copper .coin-badge {
  background: linear-gradient(135deg, #d97706 0%, #92400e 100%);
}
.coin-amt {
  font-variant-numeric: tabular-nums;
}
.pc-extra-attrs {
  padding-top: 2px;
}
.left-tabs-bar {
  flex-shrink: 0;
  padding: 12px 12px 10px;
  background: var(--ios-bg-grouped);
  border-bottom: 1px solid var(--ios-separator);
}
.left-tabs {
  width: 100%;
  display: grid;
  grid-template-columns: repeat(3, 1fr);
}
.left-tabs button {
  white-space: nowrap;
  padding: 5px 6px;
}
.attr-grid {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.attr-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  font-size: 13px;
  padding-top: 6px;
  border-top: 1px solid var(--ios-separator);
}
.attr-row:first-child {
  padding-top: 0;
  border-top: none;
}
.attr-row.stacked {
  flex-direction: column;
  align-items: stretch;
  gap: 3px;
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
  padding: 4px 10px 4px 4px;
  border-radius: 9999px;
  border: 1px solid var(--ios-separator);
  background: var(--ios-bg-grouped);
  font-size: 12px;
  font-weight: 500;
  transition: border-color var(--transition-fast), background var(--transition-fast);
}
.char-pill:hover {
  border-color: var(--ios-accent);
  background: var(--ios-accent-soft);
}
.char-pill-avatar {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  overflow: hidden;
  background: var(--ios-accent-soft);
  color: var(--ios-accent);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 700;
}
.char-pill-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.char-pill-name {
  max-width: 120px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.slot-list { display: flex; flex-direction: column; gap: 6px; }
.slot-item {
  width: 100%;
  text-align: left;
  border: 1px solid var(--ios-separator);
  background: var(--ios-bg-grouped);
  border-radius: var(--radius-sm);
  padding: 7px 9px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.slot-item:hover { border-color: var(--ios-accent); }
.slot-top { display: flex; align-items: center; gap: 6px; }
.slot-badge { font-size: 10px; font-weight: 600; padding: 1px 6px; border-radius: var(--radius-pill); background: var(--ios-accent-soft); color: var(--ios-accent); }
.slot-label { font-size: 12px; font-weight: 600; color: var(--ios-label-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.slot-meta { font-size: 11px; color: var(--ios-label-secondary); font-family: var(--font-mono); }
.text-link { border: none; background: transparent; color: var(--ios-accent); font-size: 12px; font-weight: 500; padding: 0; }
.slice-tags { display: flex; flex-wrap: wrap; gap: 5px; }
.slice-tag { font-size: 11px; font-family: var(--font-mono); padding: 2px 7px; border-radius: 6px; background: var(--ios-bg-grouped); border: 1px solid var(--ios-separator); color: var(--ios-label-secondary); }
.handoff-preview { display: flex; flex-direction: column; gap: 4px; }
.hp-title { font-size: 12.5px; font-weight: 600; }
.hp-snap { margin: 0; font-size: 12px; color: var(--ios-label-secondary); }
.full-btn { width: 100%; }
.mt-6 { margin-top: 8px; }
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
