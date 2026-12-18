<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { Check, ChevronRight, CornerDownLeft, Send } from 'lucide-vue-next'
import type { UIBlockData } from '../types'

const props = defineProps<{
  block: UIBlockData
  disabled?: boolean
  readonly?: boolean
  flush?: boolean
}>()

const emit = defineEmits<{
  (e: 'send', text: string): void
  (e: 'fill', text: string): void
}>()

const inputValues = reactive<Record<string, string>>({})
const selectedChoices = reactive<Record<string, string>>({})
const customChoices = reactive<Record<string, string>>({})

const isLocked = computed(() => Boolean(props.disabled || props.readonly))

// Normalize inputs & choice_groups so missing/duplicate keys in legacy or malformed LLM outputs
// can never collapse multiple choice groups into a single shared radio group.
const normalizedInputs = computed(() => {
  const used = new Set<string>()
  return (props.block.inputs || []).map((inp, idx) => {
    const rawKey = (inp.key || inp.label || `input_${idx + 1}`).trim()
    let key = rawKey
    let n = 2
    while (used.has(key)) {
      key = `${rawKey}_${n++}`
    }
    used.add(key)
    return { ...inp, key }
  })
})

const normalizedGroups = computed(() => {
  const used = new Set<string>()
  return (props.block.choice_groups || []).map((grp, idx) => {
    const derived = (grp.title || '').trim().replace(/^[一二三四五六七八九十\d]+[、.．:：\s]+/, '')
    const rawKey = (grp.key || derived || `group_${idx + 1}`).trim()
    let key = rawKey
    let n = 2
    while (used.has(key)) {
      key = `${rawKey}_${n++}`
    }
    used.add(key)
    const options = (grp.options || []).map((opt, oIdx) => ({
      ...opt,
      id: (opt.id || `opt_${oIdx + 1}`).trim(),
    }))
    return { ...grp, key, options }
  })
})

// Initialize defaults
for (const inp of normalizedInputs.value) {
  if (inp.default_value && !inputValues[inp.key]) {
    inputValues[inp.key] = inp.default_value
  }
}

const hasForm = computed(
  () => normalizedInputs.value.length > 0 || normalizedGroups.value.length > 0,
)

const showStats = computed(() => hasForm.value && (props.block.stats?.length || 0) > 0)

const isCompactForm = computed(
  () => normalizedGroups.value.length >= 2 || Boolean(props.flush),
)

const CN_NUMERALS = ['一', '二', '三', '四', '五', '六', '七', '八', '九', '十']
const freeActionInput = ref('')

function isFreeActionItem(act: { label: string; detail?: string }): boolean {
  return /^(?:[一二三四五六七八九十\d]+[、.．]\s*)?(?:自由|自由行动|自定义|其他行动|自己说)/.test(
    (act.label || '').trim(),
  )
}

function isRedundantFormSubmitAction(act: { label: string; detail?: string }): boolean {
  return /^(?:[一二三四五六七八九十\d]+[、.．]\s*)?(?:确认设定|确认选择|确认开局|确认并开始|开始第一幕|进入第一幕)/.test(
    (act.label || '').trim(),
  )
}

const concreteActions = computed(() =>
  (props.block.actions || []).filter((a) => !isFreeActionItem(a)),
)

const visibleActions = computed(() => {
  const list = props.block.actions || []
  if (hasForm.value) {
    return list.filter((a) => !isRedundantFormSubmitAction(a))
  }
  return concreteActions.value
})

const freeActionPlaceholder = computed(() => {
  const hit = (props.block.actions || []).find((a) => isFreeActionItem(a))
  return hit?.detail?.trim() || '你想做什么，直接输入并回车发送'
})

const freeActionPrefix = computed(() => {
  const idx = concreteActions.value.length
  return `${CN_NUMERALS[idx] || String(idx + 1)}、自由`
})

function submitFreeAction() {
  if (isLocked.value) return
  const text = freeActionInput.value.trim()
  if (!text) return
  freeActionInput.value = ''
  emit('send', text)
}

function handleFreeKeydown(ev: KeyboardEvent) {
  if (ev.key === 'Enter' && !ev.isComposing) {
    ev.preventDefault()
    submitFreeAction()
  }
}

const choiceProgress = computed(() => {
  const total = normalizedGroups.value.length
  if (!total) return null
  const picked = normalizedGroups.value.filter((g) => Boolean(selectedChoices[g.key])).length
  return { picked, total }
})

function isCustomOption(label: string): boolean {
  return /别的|别处|自由|自定义|自定|你说/.test(label)
}

function selectOption(groupKey: string, label: string) {
  if (isLocked.value) return
  selectedChoices[groupKey] = label
}

function buildComposedText(): string {
  const parts: string[] = []
  for (const inp of normalizedInputs.value) {
    const val = (inputValues[inp.key] ?? inp.default_value ?? '').trim()
    if (val) parts.push(`${inp.label || inp.key}：${val}`)
  }
  for (const grp of normalizedGroups.value) {
    const picked = selectedChoices[grp.key]
    if (!picked) continue
    if (isCustomOption(picked) && customChoices[grp.key]?.trim()) {
      parts.push(`${grp.key}：${customChoices[grp.key].trim()}`)
    } else {
      parts.push(`${grp.key}：${picked}`)
    }
  }
  return parts.join('；')
}

const canSubmitForm = computed(() => buildComposedText().length > 0)

function submitForm() {
  if (isLocked.value) return
  const text = buildComposedText()
  if (text) emit('send', text)
}

function fillForm() {
  if (isLocked.value) return
  const text = buildComposedText()
  if (text) emit('fill', text)
}
</script>

<template>
  <div class="ui-block-card" :class="{ compact: isCompactForm, flush: props.flush, 'is-readonly': props.readonly }">
    <div v-if="block.title || block.notice" class="ub-head">
      <div v-if="block.title || block.subtitle" class="ub-title-row">
        <span v-if="block.title" class="ub-title">{{ block.title }}</span>
        <span v-if="block.subtitle" class="ub-sub">{{ block.subtitle }}</span>
      </div>
      <div v-if="block.notice" class="ub-notice">{{ block.notice }}</div>
    </div>

    <div v-if="showStats || normalizedInputs.length" class="ub-meta-row">
      <div v-if="showStats" class="ub-stats">
        <div v-for="(st, i) in block.stats" :key="i" class="stat-pill">
          <span class="st-k">{{ st.label }}</span>
          <span class="st-v">{{ st.value }}</span>
        </div>
      </div>

      <div v-if="normalizedInputs.length" class="ub-inputs">
        <label v-for="inp in normalizedInputs" :key="inp.key" class="ub-field">
          <span class="ub-field-label">{{ inp.label }}</span>
          <input
            v-model="inputValues[inp.key]"
            class="ios-input ub-input-el"
            :placeholder="inp.placeholder || ''"
            :disabled="isLocked"
            :readonly="props.readonly"
          />
        </label>
      </div>
    </div>

    <div v-for="grp in normalizedGroups" :key="grp.key" class="ub-group">
      <div class="ub-group-head">
        <span class="ub-group-title">{{ grp.title }}</span>
        <span v-if="grp.description" class="ub-group-desc" :title="grp.description">{{ grp.description }}</span>
      </div>
      <div class="ub-options">
        <button
          v-for="opt in grp.options"
          :key="opt.id + opt.label"
          type="button"
          class="opt-card"
          :class="{ selected: selectedChoices[grp.key] === opt.label }"
          :title="opt.detail || opt.label"
          :disabled="isLocked"
          @click="selectOption(grp.key, opt.label)"
        >
          <div class="opt-top">
            <span class="opt-label">{{ opt.label }}</span>
            <span class="opt-check" aria-hidden="true">
              <Check v-if="selectedChoices[grp.key] === opt.label" :size="12" :stroke-width="2.4" />
            </span>
          </div>
          <p v-if="opt.detail" class="opt-detail">{{ opt.detail }}</p>
        </button>
      </div>
      <input
        v-if="!props.readonly && selectedChoices[grp.key] && isCustomOption(selectedChoices[grp.key])"
        v-model="customChoices[grp.key]"
        class="ios-input mt-6"
        :placeholder="`输入自定义的${grp.title}…`"
        :disabled="isLocked"
      />
    </div>

    <div v-if="hasForm && !props.readonly" class="ub-submit-bar">
      <span v-if="choiceProgress" class="ub-progress">
        已选 {{ choiceProgress.picked }} / {{ choiceProgress.total }} 项
      </span>
      <div class="ub-submit-btns">
        <button
          type="button"
          class="ios-btn"
          :disabled="isLocked || !canSubmitForm"
          @click="fillForm"
        >
          <CornerDownLeft :size="13" :stroke-width="1.75" aria-hidden="true" />
          <span>填入输入框</span>
        </button>
        <button
          type="button"
          class="ios-btn ios-btn-primary"
          :disabled="isLocked || !canSubmitForm"
          @click="submitForm"
        >
          <Send :size="13" :stroke-width="1.75" aria-hidden="true" />
          <span>确认选择并发送</span>
        </button>
      </div>
    </div>

    <div v-if="visibleActions.length || (!hasForm && !props.readonly)" class="ub-actions">
      <div
        v-for="(act, idx) in visibleActions"
        :key="idx"
        class="act-row"
      >
        <button
          type="button"
          class="act-main"
          :disabled="isLocked"
          @click="!isLocked && emit('send', act.label)"
        >
          <svg class="act-diamond" viewBox="0 0 18 18" fill="none" aria-hidden="true">
            <path
              d="M9 1.5 C11.2 5, 13.5 6.8, 13 10.5 C12.5 13.5, 9 16.5, 9 16.5 C9 16.5, 5.5 13.5, 5 10.5 C4.5 6.8, 6.8 5, 9 1.5 Z"
              stroke="currentColor"
              stroke-width="1.25"
              fill="currentColor"
              fill-opacity="0.22"
            />
            <path
              d="M9 5.5 C10.2 7.8, 10.8 9.2, 9 12.5 C7.2 9.2, 7.8 7.8, 9 5.5 Z"
              fill="currentColor"
              opacity="0.85"
            />
          </svg>
          <div class="act-texts">
            <span class="act-label">{{ act.label }}</span>
            <span v-if="act.detail" class="act-detail">{{ act.detail }}</span>
          </div>
          <ChevronRight v-if="!props.readonly" :size="15" :stroke-width="1.75" aria-hidden="true" class="act-arrow" />
        </button>
      </div>

      <div v-if="!hasForm && !props.readonly" class="act-row act-free-row">
        <span class="act-free-label">{{ freeActionPrefix }}</span>
        <input
          v-model="freeActionInput"
          type="text"
          class="ios-input act-free-input"
          :placeholder="freeActionPlaceholder"
          :disabled="isLocked"
          @keydown="handleFreeKeydown"
        />
        <button
          type="button"
          class="ios-btn ios-btn-primary act-free-send"
          :disabled="isLocked || !freeActionInput.trim()"
          title="发送自由指令"
          aria-label="发送自由指令"
          @click="submitFreeAction"
        >
          <Send :size="13" :stroke-width="1.8" aria-hidden="true" />
          <span>发送</span>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ui-block-card {
  margin-top: 12px;
  background: var(--ios-surface);
  border: 1px solid var(--ios-separator);
  border-radius: 14px;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.ui-block-card.flush {
  margin-top: 0;
  border: none;
  background: transparent;
  padding: 0;
}
.ui-block-card.compact {
  gap: 8px;
}
.ui-block-card.compact:not(.flush) {
  padding: 10px 12px;
}
.ub-head { display: flex; flex-direction: column; gap: 2px; }
.ub-title-row { display: flex; align-items: baseline; flex-wrap: wrap; gap: 8px; }
.ub-title { font-size: 14px; font-weight: 600; color: var(--ios-label-primary); }
.ub-sub { font-size: 12px; color: var(--ios-label-secondary); }
.ub-notice { font-size: 11.5px; color: var(--ios-accent); line-height: 1.35; }
.ub-meta-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.ub-stats { display: flex; flex-wrap: wrap; gap: 5px; }
.stat-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 9px;
  border-radius: var(--radius-pill);
  background: var(--ios-surface);
  border: 1px solid var(--ios-separator);
  font-size: 11.5px;
}
.st-k { color: var(--ios-label-secondary); }
.st-v { font-weight: 600; color: var(--ios-label-primary); }
.ub-inputs { display: flex; flex-wrap: wrap; gap: 8px; flex: 1; min-width: 180px; }
.ub-field { display: flex; align-items: center; gap: 6px; flex: 1; }
.ub-field-label { font-size: 12px; font-weight: 600; color: var(--ios-label-secondary); white-space: nowrap; }
.ub-input-el { height: 30px; padding: 4px 9px; font-size: 12.5px; min-width: 120px; }
.ub-group { display: flex; flex-direction: column; gap: 5px; }
.ub-group-head { display: flex; align-items: baseline; gap: 8px; min-width: 0; }
.ub-group-title { font-size: 12.5px; font-weight: 600; color: var(--ios-label-primary); white-space: nowrap; }
.ub-group-desc { font-size: 11.5px; color: var(--ios-label-secondary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ub-options { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
.opt-card {
  text-align: left;
  cursor: pointer;
  border: 1px solid var(--ios-separator-strong);
  background: var(--ios-surface);
  box-shadow: var(--shadow-card);
  border-radius: 10px;
  padding: 7px 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  transition: border-color var(--transition-fast), background var(--transition-fast), box-shadow var(--transition-fast);
}
.opt-card:hover:not(:disabled) {
  border-color: var(--opt-hover-border);
  background: var(--opt-hover-bg);
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.08);
}
.opt-card.selected {
  border-color: var(--ios-accent);
  background: var(--opt-selected-bg);
  box-shadow: 0 0 0 1px var(--ios-accent);
}
.opt-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.opt-label { font-size: 12.5px; font-weight: 600; color: var(--ios-label-primary); }
.opt-check {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  border: 1.5px solid var(--ios-separator-strong);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.opt-card.selected .opt-check {
  background: var(--ios-accent);
  border-color: var(--ios-accent);
  color: var(--ios-on-accent);
}
.opt-detail {
  margin: 0;
  font-size: 11.5px;
  color: var(--ios-label-secondary);
  line-height: 1.35;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.mt-6 { margin-top: 6px; }
.ub-submit-bar { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding-top: 6px; border-top: 1px solid var(--ios-separator); }
.ub-progress { font-size: 11.5px; color: var(--ios-label-secondary); font-family: var(--font-mono); }
.ub-submit-btns { display: flex; align-items: center; gap: 8px; margin-left: auto; }
.ub-actions { display: flex; flex-direction: column; gap: 6px; border-top: 1px solid var(--ios-separator); padding-top: 10px; }
.act-row + .act-row { border-top: none; }
.act-main {
  width: 100%;
  border: 1px solid var(--ios-separator);
  background: var(--ios-bg-grouped);
  padding: 10px 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  text-align: left;
  border-radius: 10px;
  transition: border-color var(--transition-fast), background var(--transition-fast), transform var(--transition-fast);
}
.act-main:hover:not(:disabled) {
  background: var(--opt-hover-bg);
  border-color: var(--opt-hover-border);
  transform: translateX(2px);
}
.act-diamond {
  width: 15px;
  height: 15px;
  color: var(--ios-accent);
  flex-shrink: 0;
  opacity: 0.72;
  transition: transform var(--transition-fast), opacity var(--transition-fast), filter var(--transition-fast);
}
.act-main:hover:not(:disabled) .act-diamond {
  opacity: 1;
  transform: scale(1.18) translateY(-1px);
  filter: drop-shadow(0 0 5px rgba(245, 158, 11, 0.55));
}
.act-texts { display: flex; flex-direction: column; gap: 2px; min-width: 0; flex: 1; }
.act-label { font-size: 13px; font-weight: 500; color: var(--ios-accent); }
.act-detail { font-size: 12px; color: var(--ios-label-secondary); }
.act-arrow { color: var(--ios-label-tertiary); flex-shrink: 0; }
.act-free-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 4px 2px;
}
.act-free-label {
  font-size: 13px;
  font-weight: 500;
  color: var(--ios-accent);
  white-space: nowrap;
  flex-shrink: 0;
}
.act-free-input {
  flex: 1;
  min-width: 0;
  height: 32px;
  padding: 4px 10px;
  font-size: 13px;
  background: var(--ios-bg-grouped);
  border-color: var(--ios-separator-strong);
}
.act-free-input:focus {
  background: var(--ios-surface);
}
.act-free-send {
  height: 32px;
  padding: 0 11px;
  flex-shrink: 0;
}
.ui-block-card.is-readonly {
  opacity: 0.72;
}
.ui-block-card.is-readonly .opt-card,
.ui-block-card.is-readonly .act-main,
.ui-block-card.is-readonly .ub-input-el {
  pointer-events: none;
  cursor: default;
  box-shadow: none;
}
.opt-card:disabled,
.act-main:disabled,
.ub-input-el:disabled,
.act-free-input:disabled {
  cursor: not-allowed;
}
.ui-block-card.is-readonly .act-label {
  color: var(--ios-label-secondary);
}
</style>
