<script setup lang="ts">
import { onMounted, onUnmounted, reactive, ref } from 'vue'
import { CheckCircle2, Radar, X } from 'lucide-vue-next'
import { useSessionStore } from '../stores/useSessionStore'
import { useSettingsStore } from '../stores/useSettingsStore'
import { useTaskStore } from '../stores/useTaskStore'

const emit = defineEmits<{ (e: 'close'): void }>()

const settingsStore = useSettingsStore()
const sessionStore = useSessionStore()
const taskStore = useTaskStore()

const activeTab = ref<'archive' | 'llm' | 'episode' | 'media' | 'tts'>('archive')
const saving = ref(false)
const testing = ref(false)
const discovering = ref<'main' | 'compaction' | null>(null)
const testResult = ref('')
const compactionDiscoverMsg = ref('')
const discoveredMainModels = ref<string[]>([])
const discoveredCompactionModels = ref<string[]>([])
const mainModelCaps = ref<Record<string, { supports_reasoning: boolean; levels: string[]; hint: string }>>({})
const compactionModelCaps = ref<Record<string, { supports_reasoning: boolean; levels: string[]; hint: string }>>({})
const diag = ref<Record<string, boolean>>({})

const REASONING_LABELS: Record<string, string> = {
  none: '关闭思考 (none)',
  minimal: '极低 (minimal)',
  low: '低 (low)',
  medium: '中 (medium)',
  high: '高 (high)',
  xhigh: '极高 (xhigh)',
}

const DEFAULT_REASONING_LEVELS = ['none', 'minimal', 'low', 'medium', 'high', 'xhigh']

function getReasoningOptions(target: 'main' | 'compaction'): string[] {
  const modelId = target === 'main' ? form.llm.model : form.compaction_llm.model
  const caps = target === 'main' ? mainModelCaps.value : compactionModelCaps.value
  const entry = caps[modelId]
  if (entry?.levels?.length) return entry.levels
  return DEFAULT_REASONING_LEVELS
}

function getReasoningCap(target: 'main' | 'compaction') {
  const modelId = target === 'main' ? form.llm.model : form.compaction_llm.model
  const caps = target === 'main' ? mainModelCaps.value : compactionModelCaps.value
  return caps[modelId] || null
}

const form = reactive({
  archive_root: '',
  detect_external_changes: true,
  debug_mode: false,
  show_clear_history: false,
  llm: { base_url: '', api_key: '', model: '', temperature: 0.8, max_tokens: 2048, timeout_sec: 120, reasoning_effort: '' },
  compaction_llm: { enabled: false, base_url: '', api_key: '', model: '', temperature: 0.2, max_tokens: 2048, timeout_sec: 120, reasoning_effort: '' },
  episode: { soft_turn_limit: 20, hard_turn_limit: 25, tail_turns: 3, handoff_mode: 'confirm', summary_max_volumes: 15 },
  media: { enabled: false, provider_type: 'noop', endpoint: '', extraJson: '{}' },
  tts: { enabled: false, auto_play: false, provider_type: 'noop', endpoint: '', voiceMapJson: '{}', extraJson: '{}' },
})

const mediaOpts = reactive({
  workflow_path: '',
  prompt_node_id: '6',
  negative_prompt_node_id: '7',
  sampler_node_id: '3',
  elastic_vram: false,
  strata_url: '',
  strata_api_key: '',
  reserve_mib: 11264,
  min_required_mib: 6500,
})

const uiTheme = ref<'dark' | 'light' | 'jade'>(
  (localStorage.getItem('douluo_theme') as 'dark' | 'light' | 'jade') || 'dark',
)

const themeSkins: Array<{
  id: 'dark' | 'light' | 'jade'
  name: string
  badge: string
  desc: string
  bg: string
  card: string
  accent: string
  text: string
}> = [
  {
    id: 'dark',
    name: '玄墨魂金',
    badge: '默认',
    desc: '深邃墨蓝夜桌搭配魂导鎏金，沉浸感强，适合夜间长篇跑团。',
    bg: '#090c12',
    card: '#111622',
    accent: '#d4a84f',
    text: '#ece7dc',
  },
  {
    id: 'light',
    name: '羊皮纸卷',
    badge: '日间',
    desc: '温润象牙羊皮纸与赤铜琥珀色调，如翻阅实体冒险手账。',
    bg: '#ede6d8',
    card: '#faf6ee',
    accent: '#a65e14',
    text: '#241e18',
  },
  {
    id: 'jade',
    name: '星斗青冥',
    badge: '新皮肤',
    desc: '松烟墨绿秘境底色搭配翡翠灵玉流光，清幽护眼、灵气盎然。',
    bg: '#071210',
    card: '#0d1d1a',
    accent: '#2dd4bf',
    text: '#e4f2ee',
  },
]

function selectTheme(id: 'dark' | 'light' | 'jade') {
  uiTheme.value = id
  localStorage.setItem('douluo_theme', id)
  document.documentElement.dataset.theme = id
  const meta = document.querySelector('meta[name="color-scheme"]')
  if (meta) meta.setAttribute('content', id === 'light' ? 'light' : 'dark')
}

function handleKeydown(ev: KeyboardEvent) {
  if (ev.key === 'Escape') {
    ev.preventDefault()
    emit('close')
  }
}

onMounted(async () => {
  window.addEventListener('keydown', handleKeydown)
  try {
    const data = await settingsStore.loadSettings()
    form.archive_root = data.archive_root || ''
    form.detect_external_changes = Boolean(data.detect_external_changes)
    form.debug_mode = Boolean(data.debug_mode)
    form.show_clear_history = Boolean(data.show_clear_history)
    Object.assign(form.llm, data.llm || {})
    Object.assign(form.compaction_llm, data.compaction_llm || {})
    Object.assign(form.episode, data.episode || {})
    const mExtra = data.media?.extra || {}
    Object.assign(form.media, {
      enabled: Boolean(data.media?.enabled),
      provider_type: data.media?.provider_type || 'noop',
      endpoint: data.media?.endpoint || '',
      extraJson: JSON.stringify(mExtra, null, 2),
    })
    Object.assign(mediaOpts, {
      workflow_path: String(mExtra.workflow_path || ''),
      prompt_node_id: String(mExtra.prompt_node_id || '6'),
      negative_prompt_node_id: String(mExtra.negative_prompt_node_id || '7'),
      sampler_node_id: String(mExtra.sampler_node_id || '3'),
      elastic_vram: Boolean(mExtra.elastic_vram),
      strata_url: String(mExtra.strata_url || ''),
      strata_api_key: String(mExtra.strata_api_key || ''),
      reserve_mib: Number(mExtra.reserve_mib ?? 11264),
      min_required_mib: Number(mExtra.min_required_mib ?? 6500),
    })
    Object.assign(form.tts, {
      enabled: Boolean(data.tts?.enabled),
      auto_play: Boolean(data.tts?.auto_play),
      provider_type: data.tts?.provider_type || 'noop',
      endpoint: data.tts?.endpoint || '',
      voiceMapJson: JSON.stringify(data.tts?.voice_map || {}, null, 2),
      extraJson: JSON.stringify(data.tts?.extra || {}, null, 2),
    })
    diag.value = data.diagnostics || {}
  } catch (err: any) {
    taskStore.notify(err.message || '加载设置失败', 'error')
  }
})

onUnmounted(() => {
  window.removeEventListener('keydown', handleKeydown)
})

async function runDiscover(target: 'main' | 'compaction') {
  discovering.value = target
  if (target === 'main') testResult.value = ''
  else compactionDiscoverMsg.value = ''

  try {
    const cfg = target === 'main' ? form.llm : form.compaction_llm
    const res = await settingsStore.discoverModels(target, cfg.base_url, cfg.api_key)
    if (res.resolved_base_url) {
      cfg.base_url = res.resolved_base_url
    }
    if (target === 'main') {
      discoveredMainModels.value = res.models
      mainModelCaps.value = res.model_capabilities || {}
      if (res.models.length && (!cfg.model || !res.models.includes(cfg.model))) {
        cfg.model = res.models[0]
      }
      testResult.value = `${res.message} (${res.latency_ms}ms)`
    } else {
      discoveredCompactionModels.value = res.models
      compactionModelCaps.value = res.model_capabilities || {}
      if (res.models.length && (!cfg.model || !res.models.includes(cfg.model))) {
        cfg.model = res.models[0]
      }
      compactionDiscoverMsg.value = `${res.message} (${res.latency_ms}ms)`
    }
  } catch (err: any) {
    const msg = `探测失败：${err.message}`
    if (target === 'main') testResult.value = msg
    else compactionDiscoverMsg.value = msg
  } finally {
    discovering.value = null
  }
}

async function runTest(target: 'main' | 'compaction') {
  testing.value = true
  testResult.value = ''
  try {
    const override = target === 'main' ? { ...form.llm } : { ...form.compaction_llm }
    const res = await settingsStore.testLLM(target, override)
    testResult.value = `${res.status === 'online' ? '正常' : '失败'} (${res.latency_ms ?? 0}ms) · ${res.message}`
  } catch (err: any) {
    testResult.value = `测试异常：${err.message}`
  } finally {
    testing.value = false
  }
}

function onMediaProviderChange() {
  if (form.media.provider_type === 'comfyui') {
    if (!form.media.endpoint) {
      form.media.endpoint = 'http://127.0.0.1:8188'
    }
    if (!form.media.extraJson || form.media.extraJson.trim() === '{}') {
      form.media.extraJson = JSON.stringify(
        {
          width: 768,
          height: 1024,
          steps: 10,
          cfg: 1.0,
        },
        null,
        2,
      )
    }
  }
}

async function saveAll() {
  saving.value = true
  try {
    const mediaExtra = JSON.parse(form.media.extraJson || '{}')
    if (form.media.provider_type === 'comfyui') {
      if (mediaOpts.workflow_path.trim()) {
        mediaExtra.workflow_path = mediaOpts.workflow_path.trim()
      } else {
        delete mediaExtra.workflow_path
      }
      mediaExtra.prompt_node_id = mediaOpts.prompt_node_id.trim() || '6'
      mediaExtra.negative_prompt_node_id = mediaOpts.negative_prompt_node_id.trim() || '7'
      mediaExtra.sampler_node_id = mediaOpts.sampler_node_id.trim() || '3'
      mediaExtra.elastic_vram = Boolean(mediaOpts.elastic_vram)
      if (mediaOpts.elastic_vram) {
        if (mediaOpts.strata_url.trim()) mediaExtra.strata_url = mediaOpts.strata_url.trim()
        else delete mediaExtra.strata_url
        if (mediaOpts.strata_api_key.trim()) mediaExtra.strata_api_key = mediaOpts.strata_api_key.trim()
        else delete mediaExtra.strata_api_key
        mediaExtra.reserve_mib = Number(mediaOpts.reserve_mib) || 11264
        mediaExtra.min_required_mib = Number(mediaOpts.min_required_mib) || 6500
      }
    }
    const ttsExtra = JSON.parse(form.tts.extraJson || '{}')
    const voiceMap = JSON.parse(form.tts.voiceMapJson || '{}')
    await settingsStore.saveSettings({
      archive_root: form.archive_root.trim(),
      detect_external_changes: form.detect_external_changes,
      debug_mode: form.debug_mode,
      show_clear_history: form.show_clear_history,
      llm: { ...form.llm },
      compaction_llm: { ...form.compaction_llm },
      episode: { ...form.episode },
      media: {
        enabled: form.media.enabled,
        provider_type: form.media.provider_type,
        endpoint: form.media.endpoint,
        extra: mediaExtra,
      },
      tts: {
        enabled: form.tts.enabled,
        auto_play: form.tts.auto_play,
        provider_type: form.tts.provider_type,
        endpoint: form.tts.endpoint,
        voice_map: voiceMap,
        extra: ttsExtra,
      },
    })
    await sessionStore.refreshAllState()
    taskStore.notify('设置已保存', 'info')
    emit('close')
  } catch (err: any) {
    taskStore.notify(err.message || '保存失败（请检查 JSON 格式）', 'error')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="drawer-backdrop">
    <div class="settings-drawer" role="dialog" aria-modal="true" aria-label="系统设置">
      <div class="ios-modal-header">
        <h2>系统设置</h2>
        <button class="ios-btn ios-btn-icon" title="关闭 (Esc)" aria-label="关闭" @click="emit('close')">
          <X :size="16" :stroke-width="1.75" aria-hidden="true" />
        </button>
      </div>

      <div class="tab-strip">
        <div class="ios-segmented">
          <button :class="{ active: activeTab === 'archive' }" @click="activeTab = 'archive'">档案与安全</button>
          <button :class="{ active: activeTab === 'llm' }" @click="activeTab = 'llm'">GM 大脑</button>
          <button :class="{ active: activeTab === 'episode' }" @click="activeTab = 'episode'">分卷与压缩</button>
          <button :class="{ active: activeTab === 'media' }" @click="activeTab = 'media'">出图/出片</button>
          <button :class="{ active: activeTab === 'tts' }" @click="activeTab = 'tts'">配音服务</button>
        </div>
      </div>

      <div class="ios-modal-body form-body">
        <template v-if="activeTab === 'archive'">
          <div class="theme-picker-section">
            <div class="theme-picker-head">
              <span class="theme-picker-title">界面皮肤风格</span>
              <span class="theme-picker-sub">选择后立即生效并保存在当前浏览器</span>
            </div>
            <div class="theme-cards-grid" role="radiogroup" aria-label="界面皮肤风格">
              <button
                v-for="skin in themeSkins"
                :key="skin.id"
                type="button"
                role="radio"
                :aria-checked="uiTheme === skin.id"
                class="theme-card"
                :class="{ selected: uiTheme === skin.id }"
                @click="selectTheme(skin.id)"
              >
                <span class="theme-radio-dot" aria-hidden="true">
                  <span v-if="uiTheme === skin.id" class="theme-radio-inner" />
                </span>
                <!-- Mini Tabletop Layout Preview -->
                <div class="theme-preview-box" :style="{ background: skin.bg, borderColor: `${skin.accent}44` }">
                  <div class="tp-topbar" :style="{ background: skin.card, borderBottomColor: `${skin.accent}33` }">
                    <span class="tp-dot" :style="{ background: skin.accent }" />
                    <span class="tp-pill" :style="{ background: `${skin.accent}33`, borderColor: `${skin.accent}66` }" />
                    <span class="tp-dot muted" :style="{ background: skin.text }" />
                  </div>
                  <div class="tp-cols">
                    <div class="tp-side" :style="{ background: skin.card, borderColor: `${skin.accent}40` }">
                      <span class="tp-avatar" :style="{ borderColor: skin.accent, background: `${skin.accent}30` }" />
                      <span class="tp-line" :style="{ background: skin.text }" />
                      <span class="tp-line short" :style="{ background: skin.accent }" />
                    </div>
                    <div class="tp-main" :style="{ background: skin.card, borderColor: `${skin.accent}55` }">
                      <span class="tp-line" :style="{ background: skin.text }" />
                      <span class="tp-line mid" :style="{ background: skin.text }" />
                      <span class="tp-btn" :style="{ background: `${skin.accent}28`, borderColor: skin.accent }" />
                    </div>
                    <div class="tp-side right" :style="{ background: skin.card, borderColor: `${skin.accent}33` }">
                      <span class="tp-chip" :style="{ background: `${skin.accent}35` }" />
                      <span class="tp-chip" :style="{ background: `${skin.accent}22` }" />
                    </div>
                  </div>
                </div>
                <div class="theme-card-meta">
                  <div class="theme-card-title-row">
                    <span class="theme-card-name">{{ skin.name }}</span>
                    <span class="theme-card-badge" :class="{ accent: skin.id === 'jade' }">{{ skin.badge }}</span>
                  </div>
                  <p class="theme-card-desc">{{ skin.desc }}</p>
                </div>
              </button>
            </div>
          </div>
          <label class="field">
            <span>档案根目录 (archive_root)</span>
            <input v-model="form.archive_root" class="ios-input" placeholder="G:\jiuguan\斗罗世界" />
          </label>
          <label class="chk">
            <input v-model="form.detect_external_changes" type="checkbox" />
            <span>启用外部修改冲突检测（sha256 校验）</span>
          </label>
          <div class="sub-sep">调试工具</div>
          <label class="chk">
            <input v-model="form.debug_mode" type="checkbox" />
            <span>启用 Debug 模式（在对话消息中查看模型原始响应）</span>
          </label>
          <label class="chk">
            <input v-model="form.show_clear_history" type="checkbox" />
            <span>显示「清空历史」按钮（顶部栏快捷清除全部历史，从 0 调试）</span>
          </label>
          <div class="diag-box ios-card">
            <div class="diag-row" v-for="(ok, k) in diag" :key="k">
              <span>{{ k }}</span>
              <span :class="ok ? 'ok' : 'miss'">{{ ok ? '已就绪' : '未找到' }}</span>
            </div>
          </div>
        </template>

        <template v-else-if="activeTab === 'llm'">
          <label class="field">
            <span>服务地址（支持直接填 IP:端口，如 127.0.0.1:11434）</span>
            <div class="input-with-btn">
              <input
                v-model="form.llm.base_url"
                class="ios-input"
                placeholder="127.0.0.1:11434 或 https://api.openai.com/v1"
              />
              <button
                class="ios-btn ios-btn-soft"
                :disabled="discovering === 'main'"
                @click="runDiscover('main')"
              >
                <Radar :size="14" :stroke-width="1.75" aria-hidden="true" />
                <span>{{ discovering === 'main' ? '探测中…' : '自动探测模型' }}</span>
              </button>
            </div>
          </label>
          <div class="row">
            <label class="field"><span>API Key（本地服务可留空）</span><input v-model="form.llm.api_key" type="password" class="ios-input" /></label>
            <label class="field">
              <span>Model</span>
              <select v-if="discoveredMainModels.length" v-model="form.llm.model" class="ios-select">
                <option v-for="m in discoveredMainModels" :key="m" :value="m">{{ m }}</option>
              </select>
              <input v-else v-model="form.llm.model" class="ios-input" placeholder="点击上方自动探测或手动填写" />
            </label>
          </div>
          <div class="row">
            <label class="field"><span>Temperature</span><input v-model.number="form.llm.temperature" type="number" step="0.05" class="ios-input" /></label>
            <label class="field"><span>Max Tokens</span><input v-model.number="form.llm.max_tokens" type="number" class="ios-input" /></label>
            <label class="field"><span>Timeout (s)</span><input v-model.number="form.llm.timeout_sec" type="number" class="ios-input" /></label>
          </div>
          <label class="field">
            <span class="field-label-row">
              <span>思考强度 (reasoning_effort)</span>
              <span
                v-if="getReasoningCap('main')"
                class="cap-badge"
                :class="getReasoningCap('main')?.supports_reasoning ? 'supported' : 'neutral'"
              >
                {{ getReasoningCap('main')?.hint }}
              </span>
            </span>
            <select v-model="form.llm.reasoning_effort" class="ios-select">
              <option value="">默认（跟随模型，不传参数）</option>
              <option v-for="lv in getReasoningOptions('main')" :key="lv" :value="lv">
                {{ REASONING_LABELS[lv] || lv }}
              </option>
            </select>
          </label>
          <div class="test-bar">
            <button class="ios-btn" :disabled="testing" @click="runTest('main')">
              <CheckCircle2 :size="14" :stroke-width="1.75" aria-hidden="true" /><span>测试主模型连通性</span>
            </button>
            <span v-if="testResult" class="test-msg">{{ testResult }}</span>
          </div>

          <div class="sub-sep">可选独立结卷摘要模型</div>
          <label class="chk"><input v-model="form.compaction_llm.enabled" type="checkbox" /><span>启用独立摘要模型</span></label>
          <template v-if="form.compaction_llm.enabled">
            <label class="field">
              <span>摘要服务地址（支持 IP:端口）</span>
              <div class="input-with-btn">
                <input v-model="form.compaction_llm.base_url" class="ios-input" placeholder="127.0.0.1:11434" />
                <button
                  class="ios-btn ios-btn-soft"
                  :disabled="discovering === 'compaction'"
                  @click="runDiscover('compaction')"
                >
                  <Radar :size="14" :stroke-width="1.75" aria-hidden="true" />
                  <span>{{ discovering === 'compaction' ? '探测中…' : '自动探测模型' }}</span>
                </button>
              </div>
            </label>
            <div class="row">
              <label class="field"><span>摘要 API Key</span><input v-model="form.compaction_llm.api_key" type="password" class="ios-input" /></label>
              <label class="field">
                <span>摘要 Model</span>
                <select v-if="discoveredCompactionModels.length" v-model="form.compaction_llm.model" class="ios-select">
                  <option v-for="m in discoveredCompactionModels" :key="m" :value="m">{{ m }}</option>
                </select>
                <input v-else v-model="form.compaction_llm.model" class="ios-input" />
              </label>
            </div>
            <label class="field">
              <span class="field-label-row">
                <span>摘要模型思考强度</span>
                <span
                  v-if="getReasoningCap('compaction')"
                  class="cap-badge"
                  :class="getReasoningCap('compaction')?.supports_reasoning ? 'supported' : 'neutral'"
                >
                  {{ getReasoningCap('compaction')?.hint }}
                </span>
              </span>
              <select v-model="form.compaction_llm.reasoning_effort" class="ios-select">
                <option value="">默认（跟随模型，不传参数）</option>
                <option v-for="lv in getReasoningOptions('compaction')" :key="lv" :value="lv">
                  {{ REASONING_LABELS[lv] || lv }}
                </option>
              </select>
            </label>
            <span v-if="compactionDiscoverMsg" class="test-msg">{{ compactionDiscoverMsg }}</span>
          </template>
        </template>

        <template v-else-if="activeTab === 'episode'">
          <div class="row">
            <label class="field"><span>软窗口轮数</span><input v-model.number="form.episode.soft_turn_limit" type="number" min="5" class="ios-input" /></label>
            <label class="field"><span>硬上限轮数</span><input v-model.number="form.episode.hard_turn_limit" type="number" min="6" class="ios-input" /></label>
          </div>
          <div class="row">
            <label class="field"><span>衔接尾巴轮数</span><input v-model.number="form.episode.tail_turns" type="number" min="1" max="6" class="ios-input" /></label>
            <label class="field">
              <span>结卷确认模式</span>
              <select v-model="form.episode.handoff_mode" class="ios-select">
                <option value="confirm">弹窗确认微调 (confirm)</option>
                <option value="auto">静默自动切换 (auto)</option>
              </select>
            </label>
          </div>
          <label class="field"><span>卷纲归并提醒阈值（卷数）</span><input v-model.number="form.episode.summary_max_volumes" type="number" min="5" class="ios-input" /></label>
        </template>

        <template v-else-if="activeTab === 'media'">
          <label class="chk"><input v-model="form.media.enabled" type="checkbox" /><span>启用出图/出片服务</span></label>
          <div class="row">
            <label class="field">
              <span>适配器类型</span>
              <select
                v-model="form.media.provider_type"
                class="ios-select"
                @change="onMediaProviderChange"
              >
                <option value="noop">未配置 (NoOpMediaProvider)</option>
                <option value="comfyui">本地 ComfyUI (comfyui)</option>
              </select>
            </label>
            <label class="field"><span>服务端点</span><input v-model="form.media.endpoint" placeholder="http://127.0.0.1:8188" class="ios-input" /></label>
          </div>

          <template v-if="form.media.provider_type === 'comfyui'">
            <label class="field">
              <span>自定义工作流 API JSON 路径（需在 ComfyUI 开启 Dev Mode → Save (API Format) 导出，留空用内置 Krea2）</span>
              <input v-model="mediaOpts.workflow_path" placeholder="例如 E:\comfyui\workflows\my_workflow_api.json" class="ios-input mono" />
            </label>
            <div class="row three-col">
              <label class="field"><span>正向提示词节点 ID</span><input v-model="mediaOpts.prompt_node_id" placeholder="6" class="ios-input mono" /></label>
              <label class="field"><span>负向提示词节点 ID</span><input v-model="mediaOpts.negative_prompt_node_id" placeholder="7" class="ios-input mono" /></label>
              <label class="field"><span>采样器节点 ID</span><input v-model="mediaOpts.sampler_node_id" placeholder="3" class="ios-input mono" /></label>
            </div>

            <div class="strata-box">
              <label class="chk">
                <input v-model="mediaOpts.elastic_vram" type="checkbox" />
                <span>生图前调用 Strata 弹性释放显存（仅本地大模型共卡时勾选，接网络 API 大模型无需勾选）</span>
              </label>
              <template v-if="mediaOpts.elastic_vram">
                <div class="row">
                  <label class="field"><span>Strata 地址（留空自动探测）</span><input v-model="mediaOpts.strata_url" placeholder="http://127.0.0.1:18500" class="ios-input mono" /></label>
                  <label class="field"><span>Strata API Key（留空自动读取）</span><input v-model="mediaOpts.strata_api_key" type="password" placeholder="自动读取本机实例" class="ios-input mono" /></label>
                </div>
                <div class="row">
                  <label class="field"><span>目标预留显存 (MiB)</span><input v-model.number="mediaOpts.reserve_mib" type="number" class="ios-input mono" /></label>
                  <label class="field"><span>最低可用显存阈值 (MiB)</span><input v-model.number="mediaOpts.min_required_mib" type="number" class="ios-input mono" /></label>
                </div>
              </template>
            </div>
          </template>

          <label class="field"><span>扩展 JSON 配置（分辨率/步数等高级参数）</span><textarea v-model="form.media.extraJson" rows="4" class="ios-textarea mono" /></label>
        </template>

        <template v-else>
          <div class="row">
            <label class="chk"><input v-model="form.tts.enabled" type="checkbox" /><span>启用配音服务（预留插槽）</span></label>
            <label class="chk"><input v-model="form.tts.auto_play" type="checkbox" /><span>自动朗读对白</span></label>
          </div>
          <div class="row">
            <label class="field">
              <span>适配器类型</span>
              <select v-model="form.tts.provider_type" class="ios-select">
                <option value="noop">未配置 (NoOpTTSProvider)</option>
              </select>
            </label>
            <label class="field"><span>服务端点</span><input v-model="form.tts.endpoint" class="ios-input" /></label>
          </div>
          <label class="field"><span>角色声线映射 JSON</span><textarea v-model="form.tts.voiceMapJson" rows="3" class="ios-textarea mono" /></label>
          <label class="field"><span>扩展 JSON 配置</span><textarea v-model="form.tts.extraJson" rows="3" class="ios-textarea mono" /></label>
        </template>
      </div>

      <div class="ios-modal-footer drawer-footer">
        <span class="esc-hint">按 Esc 或点击关闭按钮退出</span>
        <div class="footer-btns">
          <button class="ios-btn" @click="emit('close')">关闭</button>
          <button class="ios-btn ios-btn-primary" :disabled="saving" @click="saveAll">
            {{ saving ? '保存中…' : '保存设置' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.drawer-backdrop {
  position: fixed;
  inset: 0;
  z-index: 120;
  background: rgba(0, 0, 0, 0.28);
  backdrop-filter: blur(4px);
  display: flex;
  justify-content: flex-end;
  align-items: stretch;
}
.settings-drawer {
  width: min(560px, 94vw);
  height: 100vh;
  max-height: 100vh;
  background: var(--ios-bg-elevated, #ffffff);
  border-left: 1px solid var(--ios-separator);
  box-shadow: -12px 0 36px rgba(0, 0, 0, 0.14);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  animation: drawer-slide-in 0.2s cubic-bezier(0.22, 1, 0.36, 1);
}
@keyframes drawer-slide-in {
  from {
    transform: translateX(24px);
    opacity: 0.85;
  }
  to {
    transform: translateX(0);
    opacity: 1;
  }
}
.drawer-footer {
  justify-content: space-between;
  align-items: center;
}
.esc-hint {
  font-size: 11px;
  color: var(--ios-label-secondary);
}
.footer-btns {
  display: flex;
  align-items: center;
  gap: 8px;
}
.tab-strip { padding: 10px 16px; border-bottom: 1px solid var(--ios-separator); background: var(--ios-bg-grouped); overflow-x: auto; }
.form-body { display: flex; flex-direction: column; gap: 12px; }
.row { display: flex; gap: 10px; }
.field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--ios-label-secondary); flex: 1; }
.chk { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; }
.diag-box { padding: 10px 12px; display: flex; flex-direction: column; gap: 6px; background: var(--ios-bg-grouped); }
.diag-row { display: flex; justify-content: space-between; font-size: 12px; font-family: var(--font-mono); }
.ok { color: var(--ios-green); font-weight: 600; }
.miss { color: var(--ios-label-secondary); }
.test-bar { display: flex; align-items: center; gap: 10px; }
.input-with-btn { display: flex; align-items: center; gap: 8px; }
.test-msg { font-size: 12px; color: var(--ios-label-secondary); }
.sub-sep { margin-top: 6px; padding-top: 10px; border-top: 1px solid var(--ios-separator); font-size: 12px; font-weight: 600; color: var(--ios-label-secondary); }
.field-label-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
.cap-badge { font-size: 11px; padding: 1px 7px; border-radius: var(--radius-pill); font-weight: 500; }
.cap-badge.supported { background: var(--ios-green-soft); color: var(--ios-green); }
.cap-badge.neutral { background: var(--ios-fill-secondary); color: var(--ios-label-secondary); }
.mono { font-family: var(--font-mono); font-size: 12px; }
.three-col { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
.strata-box {
  padding: 12px;
  border-radius: var(--radius-md);
  background: rgba(212, 168, 79, 0.06);
  border: 1px solid var(--ios-separator);
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.theme-picker-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.theme-picker-head {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.theme-picker-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--ios-label-primary);
}
.theme-picker-sub {
  font-size: 11.5px;
  color: var(--ios-label-secondary);
}
.theme-cards-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}
@media (max-width: 540px) {
  .theme-cards-grid {
    grid-template-columns: 1fr;
  }
}
.theme-card {
  position: relative;
  text-align: left;
  padding: 9px;
  border-radius: 12px;
  border: 1.5px solid var(--ios-separator);
  background: var(--ios-surface);
  display: flex;
  flex-direction: column;
  gap: 8px;
  cursor: pointer;
  transition: border-color var(--transition-fast), box-shadow var(--transition-fast), transform var(--transition-fast);
}
.theme-card:hover {
  border-color: var(--ios-separator-strong);
  transform: translateY(-1px);
}
.theme-card.selected {
  border-color: var(--ios-accent);
  box-shadow: 0 0 0 1px var(--ios-accent), 0 6px 16px rgba(0, 0, 0, 0.14);
}
.theme-radio-dot {
  position: absolute;
  top: 7px;
  right: 7px;
  width: 15px;
  height: 15px;
  border-radius: 50%;
  border: 1.5px solid var(--ios-separator-strong);
  background: var(--ios-surface);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  z-index: 2;
}
.theme-card.selected .theme-radio-dot {
  border-color: var(--ios-accent);
}
.theme-radio-inner {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--ios-accent);
}
.theme-preview-box {
  height: 68px;
  border-radius: 8px;
  border: 1px solid;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  padding: 4px;
  gap: 4px;
}
.tp-topbar {
  height: 10px;
  border-radius: 4px;
  border-bottom: 1px solid;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 4px;
}
.tp-dot {
  width: 4px;
  height: 4px;
  border-radius: 50%;
}
.tp-dot.muted {
  opacity: 0.45;
}
.tp-pill {
  width: 28px;
  height: 4px;
  border-radius: 99px;
  border: 1px solid;
}
.tp-cols {
  flex: 1;
  display: grid;
  grid-template-columns: 1fr 1.6fr 0.9fr;
  gap: 4px;
}
.tp-side,
.tp-main {
  border-radius: 4px;
  border: 1px solid;
  padding: 4px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.tp-avatar {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  border: 1.5px solid;
}
.tp-line {
  height: 3px;
  width: 80%;
  border-radius: 2px;
  opacity: 0.55;
}
.tp-line.mid {
  width: 65%;
  opacity: 0.38;
}
.tp-line.short {
  width: 55%;
  opacity: 0.85;
}
.tp-btn {
  margin-top: auto;
  height: 8px;
  border-radius: 3px;
  border: 1px solid;
}
.tp-chip {
  height: 6px;
  border-radius: 3px;
}
.theme-card-meta {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.theme-card-title-row {
  display: flex;
  align-items: center;
  gap: 5px;
  flex-wrap: wrap;
}
.theme-card-name {
  font-size: 13px;
  font-weight: 700;
  color: var(--ios-label-primary);
}
.theme-card-badge {
  font-size: 10px;
  font-weight: 600;
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--ios-fill-secondary);
  color: var(--ios-label-secondary);
}
.theme-card-badge.accent {
  background: var(--ios-accent-soft);
  color: var(--ios-accent);
}
.theme-card-desc {
  margin: 0;
  font-size: 11px;
  line-height: 1.45;
  color: var(--ios-label-secondary);
}
</style>
