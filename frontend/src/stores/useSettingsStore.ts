import { defineStore } from 'pinia'
import { ref } from 'vue'
import { apiRequest } from '../api/client'
import type { ServiceStatus } from '../types'

export const useSettingsStore = defineStore('settings', () => {
  const settings = ref<any>(null)
  const debugMode = ref(false)
  const showClearHistory = ref(false)
  const services = ref<{
    llm: ServiceStatus
    media: ServiceStatus
    tts: ServiceStatus
  }>({
    llm: { name: 'llm', status: 'offline', message: '' },
    media: { name: 'media', status: 'disabled', message: '出图/出片服务未配置' },
    tts: { name: 'tts', status: 'disabled', message: '配音服务未配置' },
  })

  function hydrateServices(data: any) {
    if (data?.services) {
      services.value = data.services
    }
    if (typeof data?.debug_mode === 'boolean') {
      debugMode.value = data.debug_mode
    }
    if (typeof data?.show_clear_history === 'boolean') {
      showClearHistory.value = data.show_clear_history
    }
  }

  async function loadSettings() {
    settings.value = await apiRequest('/api/settings')
    debugMode.value = Boolean(settings.value?.debug_mode)
    showClearHistory.value = Boolean(settings.value?.show_clear_history)
    return settings.value
  }

  async function saveSettings(payload: any) {
    const res = await apiRequest('/api/settings', {
      method: 'PUT',
      body: JSON.stringify(payload),
    })
    settings.value = res.settings
    debugMode.value = Boolean(res.settings?.debug_mode)
    showClearHistory.value = Boolean(res.settings?.show_clear_history)
    return res
  }

  async function testLLM(target: 'main' | 'compaction', override?: any): Promise<ServiceStatus> {
    return await apiRequest('/api/settings/test-llm', {
      method: 'POST',
      body: JSON.stringify({ target, override }),
    })
  }

  async function discoverModels(target: 'main' | 'compaction', baseUrl: string, apiKey = '') {
    return await apiRequest<{
      ok: boolean
      resolved_base_url: string
      models: string[]
      model_capabilities?: Record<
        string,
        { supports_reasoning: boolean; levels: string[]; hint: string }
      >
      latency_ms: number
      message: string
    }>('/api/settings/discover-models', {
      method: 'POST',
      body: JSON.stringify({ target, base_url: baseUrl, api_key: apiKey }),
    })
  }

  return {
    settings,
    debugMode,
    showClearHistory,
    services,
    hydrateServices,
    loadSettings,
    saveSettings,
    testLLM,
    discoverModels,
  }
})
