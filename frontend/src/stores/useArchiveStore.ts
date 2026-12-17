import { defineStore } from 'pinia'
import { ref } from 'vue'
import { apiRequest } from '../api/client'
import type {
  InventoryItem,
  InventoryCategory,
  QuestItem,
  SaveParsed,
  WardrobeData,
} from '../types'

export const useArchiveStore = defineStore('archive', () => {
  const archiveExists = ref(true)
  const archiveRoot = ref('')
  const save = ref<SaveParsed | null>(null)
  const quests = ref<QuestItem[]>([])
  const inventory = ref<InventoryItem[]>([])
  const portraits = ref<Record<string, string>>({})
  const wardrobe = ref<WardrobeData>({ wardrobe_markdown: '', menu_markdown: '', options: [] })
  const conflicts = ref<string[]>([])

  function hydrate(data: any) {
    archiveExists.value = Boolean(data.archive_exists)
    archiveRoot.value = data.archive_root || ''
    save.value = data.save || null
    quests.value = data.quests || []
    inventory.value = data.inventory || []
    portraits.value = data.portraits || {}
    wardrobe.value = data.wardrobe || { wardrobe_markdown: '', menu_markdown: '', options: [] }
    conflicts.value = data.conflicts || []
  }

  async function addItem(payload: {
    name: string
    category: InventoryCategory
    quantity: number
    equipped: boolean
    usable: boolean
    summary: string
    effect_hint: string
  }) {
    const res = await apiRequest('/api/inventory', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
    if (res.item) inventory.value.push(res.item)
  }

  async function updateItem(itemId: string, payload: Partial<InventoryItem>) {
    const res = await apiRequest(`/api/inventory/${itemId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    })
    const idx = inventory.value.findIndex((i) => i.id === itemId)
    if (idx !== -1 && res.item) inventory.value[idx] = res.item
  }

  async function deleteItem(itemId: string) {
    await apiRequest(`/api/inventory/${itemId}`, { method: 'DELETE' })
    inventory.value = inventory.value.filter((i) => i.id !== itemId)
  }

  async function resolveConflict(strategy: 'reload' | 'overwrite') {
    await apiRequest('/api/archive/reload', {
      method: 'POST',
      body: JSON.stringify({ strategy }),
    })
    conflicts.value = []
  }

  return {
    archiveExists,
    archiveRoot,
    save,
    quests,
    inventory,
    portraits,
    wardrobe,
    conflicts,
    hydrate,
    addItem,
    updateItem,
    deleteItem,
    resolveConflict,
  }
})
