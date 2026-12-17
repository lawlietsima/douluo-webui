<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { X } from 'lucide-vue-next'
import type { EpisodeSummary } from '../types'

const props = defineProps<{
  mode: 'compact' | 'edit'
  initialSummary: EpisodeSummary
  compacting?: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'confirm', summary: EpisodeSummary): void
  (e: 'regenerate'): void
}>()

const form = reactive({
  episode: props.initialSummary.episode,
  turn_range: props.initialSummary.turn_range,
  title: props.initialSummary.title,
  digestText: props.initialSummary.volume_digest.join('\n'),
  scene_end_snapshot: props.initialSummary.scene_end_snapshot,
  promisesText: props.initialSummary.open_promises.join('\n'),
  hooksText: props.initialSummary.clues_hooks.join('\n'),
  nuanceText: props.initialSummary.relationship_nuance.join('\n'),
  tone_anchor: props.initialSummary.tone_anchor,
})

const submitting = ref(false)

watch(
  () => props.initialSummary,
  (s) => {
    form.episode = s.episode
    form.turn_range = s.turn_range
    form.title = s.title
    form.digestText = s.volume_digest.join('\n')
    form.scene_end_snapshot = s.scene_end_snapshot
    form.promisesText = s.open_promises.join('\n')
    form.hooksText = s.clues_hooks.join('\n')
    form.nuanceText = s.relationship_nuance.join('\n')
    form.tone_anchor = s.tone_anchor
  },
)

function toLines(text: string): string[] {
  return text
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean)
}

function submit() {
  submitting.value = true
  emit('confirm', {
    episode: form.episode,
    turn_range: form.turn_range,
    title: form.title.trim() || `第${form.episode}卷`,
    volume_digest: toLines(form.digestText),
    scene_end_snapshot: form.scene_end_snapshot.trim(),
    events: props.initialSummary.events || [],
    open_promises: toLines(form.promisesText),
    clues_hooks: toLines(form.hooksText),
    relationship_nuance: toLines(form.nuanceText),
    tone_anchor: form.tone_anchor.trim(),
  })
}
</script>

<template>
  <div class="ios-modal-backdrop" @click.self="emit('close')">
    <div class="ios-modal-sheet">
      <div class="ios-modal-header">
        <h2>
          {{ mode === 'compact' ? `第 ${form.episode} 卷结卷摘要确认` : `编辑第 ${form.episode} 卷交接纪要` }}
        </h2>
        <button class="ios-btn ios-btn-icon" aria-label="关闭" @click="emit('close')">
          <X :size="16" :stroke-width="1.75" aria-hidden="true" />
        </button>
      </div>

      <div class="ios-modal-body form-body">
        <div class="row">
          <label class="field">
            <span>本卷标题</span>
            <input v-model="form.title" class="ios-input" />
          </label>
          <label class="field" style="max-width: 140px">
            <span>回合区间</span>
            <input v-model="form.turn_range" class="ios-input" />
          </label>
        </div>

        <label class="field">
          <span>历史卷纲定稿（每行一条，3–6 行，写入后不再反复重写）</span>
          <textarea v-model="form.digestText" rows="4" class="ios-textarea" />
        </label>

        <label class="field">
          <span>场景结尾定格</span>
          <textarea v-model="form.scene_end_snapshot" rows="2" class="ios-textarea" />
        </label>

        <div class="row">
          <label class="field">
            <span>未兑现承诺（每行一条）</span>
            <textarea v-model="form.promisesText" rows="3" class="ios-textarea" />
          </label>
          <label class="field">
            <span>线索与伏笔（每行一条）</span>
            <textarea v-model="form.hooksText" rows="3" class="ios-textarea" />
          </label>
        </div>

        <label class="field">
          <span>关系微妙变化（每行一条）</span>
          <textarea v-model="form.nuanceText" rows="2" class="ios-textarea" />
        </label>

        <label class="field">
          <span>语气与节奏锚点</span>
          <input v-model="form.tone_anchor" class="ios-input" />
        </label>
      </div>

      <div class="ios-modal-footer">
        <button v-if="mode === 'compact'" class="ios-btn" :disabled="compacting" @click="emit('regenerate')">
          {{ compacting ? '重新生成中…' : '重新生成摘要' }}
        </button>
        <button class="ios-btn" @click="emit('close')">取消</button>
        <button class="ios-btn ios-btn-primary" :disabled="submitting" @click="submit">
          {{ mode === 'compact' ? `确认开启第 ${form.episode + 1} 卷` : '保存修改' }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.form-body { display: flex; flex-direction: column; gap: 12px; }
.row { display: flex; gap: 10px; }
.field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--ios-label-secondary); flex: 1; }
</style>
