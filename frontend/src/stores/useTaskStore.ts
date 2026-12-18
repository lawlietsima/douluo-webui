import { defineStore } from 'pinia'
import { ref } from 'vue'
import { apiRequest } from '../api/client'
import type { TaskInfo } from '../types'
import { useSessionStore } from './useSessionStore'

export interface ConfirmDialogOptions {
  title: string
  message: string
  confirmText?: string
  cancelText?: string
  danger?: boolean
}

export const useTaskStore = defineStore('task', () => {
  const tasks = ref<TaskInfo[]>([])
  const pendingMediaMap = ref<Record<string, string>>({})
  const replacingMediaMap = ref<Record<string, string>>({})
  const toastMessage = ref('')
  const toastLevel = ref<'info' | 'warning' | 'error'>('info')
  const confirmDialog = ref<ConfirmDialogOptions | null>(null)
  let confirmResolver: ((ok: boolean) => void) | null = null
  let toastTimer: number | null = null
  let pollTimer: number | null = null
  const activeMediaIds = new Map<string, { msgId: string; replaceIndex?: number }>()

  function confirm(options: ConfirmDialogOptions): Promise<boolean> {
    if (confirmResolver) {
      confirmResolver(false)
      confirmResolver = null
    }
    confirmDialog.value = options
    return new Promise<boolean>((resolve) => {
      confirmResolver = resolve
    })
  }

  function resolveConfirm(ok: boolean) {
    const resolver = confirmResolver
    confirmResolver = null
    confirmDialog.value = null
    if (resolver) resolver(ok)
  }

  function notify(msg: string, level: 'info' | 'warning' | 'error' = 'info') {
    toastMessage.value = msg
    toastLevel.value = level
    if (toastTimer) window.clearTimeout(toastTimer)
    toastTimer = window.setTimeout(() => {
      toastMessage.value = ''
    }, 3600)
  }

  function _syncPolling() {
    const hasActive = tasks.value.some((t) => t.status === 'queued' || t.status === 'running')
    if (hasActive && !pollTimer) {
      pollTimer = window.setInterval(() => {
        void refreshTasks()
      }, 2000)
    } else if (!hasActive && pollTimer) {
      window.clearInterval(pollTimer)
      pollTimer = null
    }
  }

  async function refreshTasks() {
    try {
      const res = await apiRequest('/api/tasks')
      const nextTasks: TaskInfo[] = res.tasks || []
      let shouldRefreshSession = false

      for (const t of nextTasks) {
        if (t.kind === 'media') {
          if (t.status === 'queued' || t.status === 'running') {
            if (!activeMediaIds.has(t.task_id)) {
              activeMediaIds.set(t.task_id, { msgId: '' })
            }
          } else if (activeMediaIds.has(t.task_id)) {
            const meta = activeMediaIds.get(t.task_id)
            activeMediaIds.delete(t.task_id)
            if (meta) {
              if (meta.replaceIndex !== undefined) {
                const key = `${meta.msgId}:${meta.replaceIndex}`
                if (replacingMediaMap.value[key]) {
                  const nextMap = { ...replacingMediaMap.value }
                  delete nextMap[key]
                  replacingMediaMap.value = nextMap
                }
              } else if (meta.msgId && pendingMediaMap.value[meta.msgId]) {
                const nextMap = { ...pendingMediaMap.value }
                delete nextMap[meta.msgId]
                pendingMediaMap.value = nextMap
              }
            }
            if (t.result?.status === 'done') {
              shouldRefreshSession = true
              notify('记忆画卷已绘就', 'info')
            } else if (t.result?.status === 'error' || t.status === 'error') {
              notify(t.result?.message || t.error || '画卷凝绘受阻', 'error')
            }
          }
        }
      }

      const nextIds = new Set(nextTasks.map((t) => t.task_id))
      for (const id of Array.from(activeMediaIds.keys())) {
        if (!nextIds.has(id)) activeMediaIds.delete(id)
      }

      tasks.value = nextTasks
      _syncPolling()
      if (shouldRefreshSession) {
        await useSessionStore().refreshAllState({ preserveScroll: true })
      }
    } catch {
      // ignore
    }
  }

  function clearLocalTasks() {
    activeMediaIds.clear()
    pendingMediaMap.value = {}
    replacingMediaMap.value = {}
    tasks.value = []
    _syncPolling()
  }

  async function cancelTask(taskId: string) {
    await apiRequest(`/api/tasks/${taskId}/cancel`, { method: 'POST' })
    await refreshTasks()
  }

  async function triggerMedia(
    kind: string,
    characters: string[],
    sceneSummary = '',
    msgId?: string,
    promptHint = '',
    optimizePrompt = false,
    replaceIndex?: number,
    replaceAssetPath?: string,
  ) {
    const res = await apiRequest('/api/media/trigger', {
      method: 'POST',
      body: JSON.stringify({
        kind,
        characters,
        scene_summary: sceneSummary,
        msg_id: msgId,
        prompt_hint: promptHint,
        optimize_prompt: optimizePrompt,
        replace_index: replaceIndex,
        replace_asset_path: replaceAssetPath,
      }),
    })
    if (res.status === 'disabled') {
      notify(res.message || '灵影绘卷服务尚未配置', 'info')
    } else {
      if (res.task?.task_id && msgId) {
        const loadingText =
          kind === 'short_video'
            ? '正在凝练魂影，演映此幕记忆…'
            : optimizePrompt
              ? '正在感悟此间意境，凝绘记忆画卷…'
              : '正在凝绘此间场景画卷…'
        activeMediaIds.set(res.task.task_id, { msgId, replaceIndex })
        if (replaceIndex !== undefined) {
          replacingMediaMap.value = {
            ...replacingMediaMap.value,
            [`${msgId}:${replaceIndex}`]: loadingText,
          }
        } else {
          pendingMediaMap.value = {
            ...pendingMediaMap.value,
            [msgId]: loadingText,
          }
        }
      }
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

  async function deleteMedia(msgId: string, index?: number, assetPath?: string) {
    await apiRequest('/api/media/delete', {
      method: 'POST',
      body: JSON.stringify({
        msg_id: msgId,
        index,
        asset_path: assetPath,
      }),
    })
    await useSessionStore().refreshAllState({ preserveScroll: true })
    notify('已删除图片', 'info')
  }

  return {
    tasks,
    pendingMediaMap,
    replacingMediaMap,
    toastMessage,
    toastLevel,
    confirmDialog,
    confirm,
    resolveConfirm,
    notify,
    refreshTasks,
    clearLocalTasks,
    cancelTask,
    triggerMedia,
    speakDialogue,
    deleteMedia,
  }
})
