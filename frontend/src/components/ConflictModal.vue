<script setup lang="ts">
import { AlertTriangle } from 'lucide-vue-next'

defineProps<{ changedFiles: string[] }>()
const emit = defineEmits<{ (e: 'resolve', strategy: 'reload' | 'overwrite'): void }>()
</script>

<template>
  <div class="ios-modal-backdrop">
    <div class="ios-modal-sheet" style="max-width: 460px">
      <div class="ios-modal-header">
        <h2 class="warn-title">
          <AlertTriangle :size="16" :stroke-width="2" aria-hidden="true" class="warn-icon" />
          检测到外部修改冲突
        </h2>
      </div>
      <div class="ios-modal-body">
        <p class="desc">以下主档文件在外部被改动，请选择处理方式：</p>
        <ul class="file-list">
          <li v-for="f in changedFiles" :key="f">{{ f }}</li>
        </ul>
      </div>
      <div class="ios-modal-footer">
        <button class="ios-btn ios-btn-primary" @click="emit('resolve', 'reload')">重新载入外部修改</button>
        <button class="ios-btn ios-btn-danger" @click="emit('resolve', 'overwrite')">以 WebUI 状态覆盖</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.warn-title { display: inline-flex; align-items: center; gap: 6px; }
.warn-icon { color: var(--ios-orange-dot); }
.desc { margin: 0 0 8px; font-size: 13px; }
.file-list { margin: 0; padding-left: 18px; font-family: var(--font-mono); font-size: 13px; }
</style>
