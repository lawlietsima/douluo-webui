import { defineStore } from 'pinia'
import { ref } from 'vue'
import { apiRequest } from '../api/client'
import type { BranchMeta, EpisodeSummary, SlotMeta, VolumeEntry } from '../types'

export const useSlotStore = defineStore('slot', () => {
  const branches = ref<BranchMeta[]>([])
  const slots = ref<SlotMeta[]>([])
  const allSlots = ref<SlotMeta[]>([])
  const volumes = ref<VolumeEntry[]>([])
  const handoffSummary = ref<EpisodeSummary | null>(null)
  const pendingCompaction = ref<EpisodeSummary | null>(null)
  const compacting = ref(false)
  const compactionError = ref('')

  function hydrate(data: any) {
    branches.value = data.branches || []
    slots.value = data.slots || []
    volumes.value = data.volumes || []
    handoffSummary.value = data.handoff_summary || null
  }

  async function fetchAllSlots() {
    const res = await apiRequest('/api/slots?all=true')
    if (Array.isArray(res.branches)) {
      branches.value = res.branches
    }
    allSlots.value = res.slots || []
    return allSlots.value
  }

  async function saveManualSlot(label?: string, note = '') {
    const res = await apiRequest('/api/slots/save', {
      method: 'POST',
      body: JSON.stringify({ label, note }),
    })
    if (res.slot) {
      slots.value = [res.slot, ...slots.value.filter((s) => s.slot_id !== res.slot.slot_id)]
      allSlots.value = [
        res.slot,
        ...allSlots.value.filter(
          (s) => !(s.slot_id === res.slot.slot_id && s.branch_id === res.slot.branch_id),
        ),
      ]
    }
    return res.slot as SlotMeta
  }

  async function loadSlot(
    slotId: string,
    mode: 'fork' | 'overwrite',
    branchName?: string,
    branchId?: string,
  ) {
    return await apiRequest(`/api/slots/${slotId}/load`, {
      method: 'POST',
      body: JSON.stringify({ mode, branch_name: branchName, branch_id: branchId }),
    })
  }

  async function deleteSlot(slotId: string, branchId?: string, force = false) {
    const params = new URLSearchParams()
    if (branchId) params.set('branch_id', branchId)
    if (force) params.set('force', 'true')
    const qs = params.toString()
    const q = qs ? `?${qs}` : ''
    await apiRequest(`/api/slots/${slotId}${q}`, { method: 'DELETE' })
    if (!branchId) {
      slots.value = slots.value.filter((s) => s.slot_id !== slotId)
    } else {
      slots.value = slots.value.filter((s) => !(s.slot_id === slotId && s.branch_id === branchId))
    }
    allSlots.value = allSlots.value.filter(
      (s) => !(s.slot_id === slotId && (!branchId || s.branch_id === branchId)),
    )
  }

  async function startNewGame(mode: 'new_branch' | 'reset_current', branchName?: string) {
    return await apiRequest('/api/slots/new-game', {
      method: 'POST',
      body: JSON.stringify({ mode, branch_name: branchName }),
    })
  }

  async function switchBranch(branchId: string) {
    return await apiRequest(`/api/branches/${encodeURIComponent(branchId)}/switch`, { method: 'POST' })
  }

  async function deleteBranch(branchId: string) {
    return await apiRequest(`/api/branches/${encodeURIComponent(branchId)}`, { method: 'DELETE' })
  }

  async function requestCompaction() {
    compacting.value = true
    compactionError.value = ''
    try {
      const res = await apiRequest('/api/episode/compact', { method: 'POST' })
      pendingCompaction.value = res.summary
      return res.summary as EpisodeSummary
    } catch (err: any) {
      compactionError.value = err.message || '结卷压缩失败'
      throw err
    } finally {
      compacting.value = false
    }
  }

  async function commitCompaction(summary: EpisodeSummary) {
    const res = await apiRequest('/api/episode/commit', {
      method: 'POST',
      body: JSON.stringify({ summary }),
    })
    pendingCompaction.value = null
    return res
  }

  async function updateHandoff(epSummary: EpisodeSummary | null, vols?: VolumeEntry[]) {
    await apiRequest('/api/handoff', {
      method: 'PUT',
      body: JSON.stringify({ ep_summary: epSummary, volumes: vols }),
    })
    if (epSummary) handoffSummary.value = epSummary
    if (vols) volumes.value = vols
  }

  async function importBranchZip(file: File, name?: string) {
    const form = new FormData()
    form.append('file', file)
    const q = name ? `?name=${encodeURIComponent(name)}` : ''
    return await apiRequest(`/api/import/branch${q}`, {
      method: 'POST',
      body: form,
    })
  }

  return {
    branches,
    slots,
    allSlots,
    volumes,
    handoffSummary,
    pendingCompaction,
    compacting,
    compactionError,
    hydrate,
    fetchAllSlots,
    saveManualSlot,
    loadSlot,
    deleteSlot,
    startNewGame,
    switchBranch,
    deleteBranch,
    requestCompaction,
    commitCompaction,
    updateHandoff,
    importBranchZip,
  }
})
