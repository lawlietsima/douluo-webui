<script setup lang="ts">
import { onMounted, onUnmounted } from 'vue'
import { storeToRefs } from 'pinia'
import { AlertTriangle } from 'lucide-vue-next'
import { useTaskStore } from '../stores/useTaskStore'

const taskStore = useTaskStore()
const { confirmDialog } = storeToRefs(taskStore)

function onKeydown(ev: KeyboardEvent) {
  if (!confirmDialog.value) return
  if (ev.key === 'Escape') {
    ev.preventDefault()
    taskStore.resolveConfirm(false)
  }
}

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div
    v-if="confirmDialog"
    class="confirm-backdrop"
    role="alertdialog"
    aria-modal="true"
    :aria-label="confirmDialog.title"
  >
    <div class="confirm-sheet">
      <div class="confirm-body">
        <div class="confirm-icon" :class="{ danger: confirmDialog.danger }">
          <AlertTriangle :size="20" :stroke-width="2" aria-hidden="true" />
        </div>
        <h3 class="confirm-title">{{ confirmDialog.title }}</h3>
        <p class="confirm-message">{{ confirmDialog.message }}</p>
      </div>
      <div class="confirm-actions">
        <button type="button" class="ios-btn confirm-btn" @click="taskStore.resolveConfirm(false)">
          {{ confirmDialog.cancelText || '取消' }}
        </button>
        <button
          type="button"
          class="ios-btn confirm-btn"
          :class="confirmDialog.danger ? 'confirm-danger-solid' : 'ios-btn-primary'"
          @click="taskStore.resolveConfirm(true)"
        >
          {{ confirmDialog.confirmText || '确定' }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.confirm-backdrop {
  position: fixed;
  inset: 0;
  z-index: 260;
  background: rgba(15, 23, 42, 0.36);
  backdrop-filter: blur(8px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}
.confirm-sheet {
  width: 100%;
  max-width: 360px;
  border-radius: 16px;
  background: var(--ios-surface);
  border: 1px solid var(--ios-separator);
  box-shadow: 0 20px 48px rgba(0, 0, 0, 0.22);
  overflow: hidden;
  animation: confirmPop 140ms ease-out;
}
@keyframes confirmPop {
  from {
    opacity: 0;
    transform: scale(0.95);
  }
  to {
    opacity: 1;
    transform: scale(1);
  }
}
.confirm-body {
  padding: 22px 22px 16px;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 8px;
}
.confirm-icon {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--ios-accent-soft);
  color: var(--ios-accent);
  margin-bottom: 2px;
}
.confirm-icon.danger {
  background: var(--ios-red-soft);
  color: var(--ios-red);
}
.confirm-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: var(--ios-label-primary);
  line-height: 1.35;
}
.confirm-message {
  margin: 0;
  font-size: 13px;
  color: var(--ios-label-secondary);
  line-height: 1.55;
  white-space: pre-line;
}
.confirm-actions {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  padding: 0 18px 18px;
}
.confirm-btn {
  height: 36px;
  border-radius: 10px;
  font-weight: 600;
}
.confirm-danger-solid {
  background: var(--ios-red);
  border-color: transparent;
  color: #ffffff;
}
.confirm-danger-solid:hover:not(:disabled) {
  opacity: 0.9;
  background: var(--ios-red);
}
</style>
