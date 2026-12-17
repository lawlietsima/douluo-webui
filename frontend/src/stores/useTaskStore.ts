import { defineStore } from 'pinia'
import { ref } from 'vue'
import { apiRequest } from '../api/client'
import type { TaskInfo } from '../types'

export const useTaskStore = defineStore('task', () => {
  const tasks = ref<TaskInfo[]>([])
  const toastMessage = ref('')
  const toastLevel = ref<'info' | 'warning' | 'error'>('info')
  let toastTimer: number | null = null

  function notify(msg: string, level: 'info' | 'warning' | 'error' = 'info') {
    toastMessage.value = msg
    toastLevel.value = level
    if (toastTimer) window.clearTimeout(toastTimer)
    toastTimer = window.setTimeout(() => {
      toastMessage.value = ''
    }, 3600)
  }

  async function refreshTasks() {
    try {
      const res = await apiRequest('/api/tasks')
      tasks.value = res.tasks || []
    } catch {
      // ignore
    }
  }

  async function cancelTask(taskId: string) {
    await apiRequest(`/api/tasks/${taskId}/cancel`, { method: 'POST' })
    await refreshTasks()
  }

  async function triggerMedia(kind: string, characters: string[], sceneSummary = '') {
    const res = await apiRequest('/api/media/trigger', {
      method: 'POST',
      body: JSON.stringify({ kind, characters, scene_summary: sceneSummary }),
    })
    if (res.status === 'disabled') {
      notify(res.message || '出图/出片服务未配置', 'info')
    } else {
      notify(res.message || '已提交媒体任务', 'info')
      await refreshTasks()
    }
    return res
  }

  async function speakDialogue(character: string, text: string, emotion?: string | null) {
    const res = await apiRequest('/api/tts/speak', {
      method: 'POST',
      body: JSON.stringify({ character, text, emotion: emotion || undefined }),
    })
    if (res.status === 'disabled') {
      notify(res.message || '配音服务未配置', 'info')
    }
    return res
  }

  return {
    tasks,
    toastMessage,
    toastLevel,
    notify,
    refreshTasks,
    cancelTask,
    triggerMedia,
    speakDialogue,
  }
})
