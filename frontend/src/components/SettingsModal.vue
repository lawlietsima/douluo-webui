<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import {
  BookOpenText,
  BrainCircuit,
  CheckCircle2,
  Eye,
  EyeOff,
  Home,
  Image as ImageIcon,
  Palette,
  Radar,
  ShieldCheck,
  Terminal,
  Volume2,
  X,
} from 'lucide-vue-next'
import SvgGameOrnament from './SvgGameOrnament.vue'
import { useSessionStore } from '../stores/useSessionStore'
import { useSettingsStore } from '../stores/useSettingsStore'
import { useTaskStore } from '../stores/useTaskStore'

defineProps<{
  inGame?: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'return-to-title'): void
}>()

const settingsStore = useSettingsStore()
const sessionStore = useSessionStore()
const taskStore = useTaskStore()
const { services } = storeToRefs(settingsStore)

type SettingsTab = 'archive' | 'llm' | 'episode' | 'media' | 'tts'

const activeTab = ref<SettingsTab>('archive')
const saving = ref(false)
const testing = ref(false)
const discovering = ref<'main' | 'compaction' | null>(null)
const testResult = ref('')
const testStatus = ref<'idle' | 'ok' | 'error'>('idle')
const compactionDiscoverMsg = ref('')
const compactionDiscoverOk = ref<boolean | null>(null)
const discoveredMainModels = ref<string[]>([])
const discoveredCompactionModels = ref<string[]>([])
const mainModelCaps = ref<Record<string, { supports_reasoning: boolean; levels: string[]; hint: string }>>({})
const compactionModelCaps = ref<Record<string, { supports_reasoning: boolean; levels: string[]; hint: string }>>({})
const diag = ref<Record<string, boolean>>({})

const showMainApiKey = ref(false)
const showCompactionApiKey = ref(false)
const showStrataApiKey = ref(false)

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
  width: 768,
  height: 1024,
  prompt_node_id: '6',
  negative_prompt_node_id: '7',
  sampler_node_id: '3',
  elastic_vram: false,
  strata_url: '',
  strata_api_key: '',
  reserve_mib: 11264,
  min_required_mib: 6500,
})
let mediaHydrated = false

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
    badge: '秘境',
    desc: '松烟墨绿秘境底色搭配翡翠灵玉流光，清幽护眼、灵气盎然。',
    bg: '#071210',
    card: '#0d1d1a',
    accent: '#2dd4bf',
    text: '#e4f2ee',
  },
]

const navItems = computed(() => [
  {
    id: 'archive' as const,
    label: '外观与档案',
    sub: '皮肤、目录与安全',
    icon: Palette,
    dot: null as null | 'online' | 'off',
  },
  {
    id: 'llm' as const,
    label: 'GM 大脑',
    sub: '叙事与摘要模型',
    icon: BrainCircuit,
    dot: services.value.llm?.status === 'online' ? ('online' as const) : ('off' as const),
  },
  {
    id: 'episode' as const,
    label: '分卷与压缩',
    sub: '轮次节奏与归并',
    icon: BookOpenText,
    dot: null,
  },
  {
    id: 'media' as const,
    label: '出图 / 出片',
    sub: 'ComfyUI 与显存',
    icon: ImageIcon,
    dot: form.media.enabled ? ('online' as const) : null,
  },
  {
    id: 'tts' as const,
    label: '配音服务',
    sub: '角色声线与朗读',
    icon: Volume2,
    dot: form.tts.enabled ? ('online' as const) : null,
  },
])

const activeSkinName = computed(() => themeSkins.find((s) => s.id === uiTheme.value)?.name || '玄墨魂金')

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
      width: Number(mExtra.width ?? 768),
      height: Number(mExtra.height ?? 1024),
      prompt_node_id: String(mExtra.prompt_node_id || '6'),
      negative_prompt_node_id: String(mExtra.negative_prompt_node_id || '7'),
      sampler_node_id: String(mExtra.sampler_node_id || '3'),
      elastic_vram: Boolean(mExtra.elastic_vram),
      strata_url: String(mExtra.strata_url || ''),
      strata_api_key: String(mExtra.strata_api_key || ''),
      reserve_mib: Number(mExtra.reserve_mib ?? 11264),
      min_required_mib: Number(mExtra.min_required_mib ?? 6500),
    })
    mediaHydrated = true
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
  if (target === 'main') {
    testResult.value = ''
    testStatus.value = 'idle'
  } else {
    compactionDiscoverMsg.value = ''
    compactionDiscoverOk.value = null
  }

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
      testStatus.value = res.ok ? 'ok' : 'error'
    } else {
      discoveredCompactionModels.value = res.models
      compactionModelCaps.value = res.model_capabilities || {}
      if (res.models.length && (!cfg.model || !res.models.includes(cfg.model))) {
        cfg.model = res.models[0]
      }
      compactionDiscoverMsg.value = `${res.message} (${res.latency_ms}ms)`
      compactionDiscoverOk.value = res.ok
    }
  } catch (err: any) {
    const msg = `探测失败：${err.message}`
    if (target === 'main') {
      testResult.value = msg
      testStatus.value = 'error'
    } else {
      compactionDiscoverMsg.value = msg
      compactionDiscoverOk.value = false
    }
  } finally {
    discovering.value = null
  }
}

async function runTest(target: 'main' | 'compaction') {
  testing.value = true
  testResult.value = ''
  testStatus.value = 'idle'
  try {
    const override = target === 'main' ? { ...form.llm } : { ...form.compaction_llm }
    const res = await settingsStore.testLLM(target, override)
    testStatus.value = res.status === 'online' ? 'ok' : 'error'
    testResult.value = `${res.status === 'online' ? '连通正常' : '连接失败'} (${res.latency_ms ?? 0}ms) · ${res.message}`
  } catch (err: any) {
    testStatus.value = 'error'
    testResult.value = `测试异常：${err.message}`
  } finally {
    testing.value = false
  }
}

function syncResolutionToJson() {
  if (form.media.provider_type !== 'comfyui') return
  try {
    const parsed = JSON.parse(form.media.extraJson || '{}')
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      parsed.width = Number(mediaOpts.width) || 768
      parsed.height = Number(mediaOpts.height) || 1024
      form.media.extraJson = JSON.stringify(parsed, null, 2)
    }
  } catch {
    // Ignore while user is typing invalid JSON
  }
}

watch(
  () => [mediaOpts.width, mediaOpts.height],
  () => {
    if (!mediaHydrated) return
    syncResolutionToJson()
  },
)

function onMediaProviderChange() {
  if (form.media.provider_type === 'comfyui') {
    if (!form.media.endpoint) {
      form.media.endpoint = 'http://127.0.0.1:8188'
    }
    if (!form.media.extraJson || form.media.extraJson.trim() === '{}') {
      form.media.extraJson = JSON.stringify(
        {
          width: Number(mediaOpts.width) || 768,
          height: Number(mediaOpts.height) || 1024,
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
      mediaExtra.width = Number(mediaOpts.width) || 768
      mediaExtra.height = Number(mediaOpts.height) || 1024
      form.media.extraJson = JSON.stringify(mediaExtra, null, 2)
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
  <div class="settings-backdrop" @click.self="emit('close')">
    <form
      class="settings-shell"
      role="dialog"
      aria-modal="true"
      aria-labelledby="settings-dialog-title"
      @submit.prevent="saveAll"
    >
      <SvgGameOrnament variant="corners" class="shell-ornament" />

      <!-- Header -->
      <header class="shell-header">
        <div class="header-title-group">
          <div class="header-crest" aria-hidden="true">
            <span class="crest-diamond" />
          </div>
          <div>
            <h2 id="settings-dialog-title" class="header-title">系统设置</h2>
            <p class="header-subtitle">魂导中枢配置、模型调度与桌面视效偏好</p>
          </div>
        </div>
        <button
          type="button"
          class="ios-btn ios-btn-icon close-btn"
          title="关闭 (Esc)"
          aria-label="关闭设置"
          @click="emit('close')"
        >
          <X :size="16" :stroke-width="1.8" aria-hidden="true" />
        </button>
      </header>

      <!-- Main Split Layout -->
      <div class="shell-body">
        <!-- Left Navigation Rail -->
        <nav class="shell-nav" aria-label="设置分类">
          <button
            v-for="item in navItems"
            :key="item.id"
            type="button"
            class="nav-item"
            :class="{ active: activeTab === item.id }"
            :aria-current="activeTab === item.id ? 'page' : undefined"
            @click="activeTab = item.id"
          >
            <span class="nav-icon-wrap" aria-hidden="true">
              <component :is="item.icon" :size="16" :stroke-width="1.8" />
            </span>
            <span class="nav-text">
              <span class="nav-label">{{ item.label }}</span>
              <span class="nav-sub">{{ item.sub }}</span>
            </span>
            <span v-if="item.dot" class="nav-dot" :class="item.dot" aria-hidden="true" />
          </button>
        </nav>

        <!-- Right Content Panel -->
        <div class="shell-content">
          <!-- TAB 1: Archive & Theme -->
          <template v-if="activeTab === 'archive'">
            <section class="setting-card">
              <div class="card-head">
                <div class="card-head-title">
                  <Palette :size="15" :stroke-width="1.8" class="card-icon" aria-hidden="true" />
                  <h3>界面皮肤风格</h3>
                </div>
                <span class="card-hint">选择后立即生效并保存在当前浏览器</span>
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
                      <span class="theme-card-badge" :class="{ accent: uiTheme === skin.id }">{{ skin.badge }}</span>
                    </div>
                    <p class="theme-card-desc">{{ skin.desc }}</p>
                  </div>
                </button>
              </div>
            </section>

            <section class="setting-card">
              <div class="card-head">
                <div class="card-head-title">
                  <ShieldCheck :size="15" :stroke-width="1.8" class="card-icon" aria-hidden="true" />
                  <h3>档案路径与安全校验</h3>
                </div>
              </div>

              <div class="field">
                <label for="archive-root-input">档案根目录 (archive_root)</label>
                <input
                  id="archive-root-input"
                  v-model="form.archive_root"
                  class="ios-input mono"
                  placeholder="G:\jiuguan\斗罗世界"
                  autocorrect="off"
                  autocapitalize="none"
                  spellcheck="false"
                />
              </div>

              <label class="switch-row" for="chk-external-changes">
                <div class="switch-copy">
                  <span class="switch-title">启用外部修改冲突检测</span>
                  <span class="switch-desc">通过 SHA-256 校验设定集与存档文件是否被外部编辑器改动</span>
                </div>
                <span class="switch-control">
                  <input
                    id="chk-external-changes"
                    v-model="form.detect_external_changes"
                    type="checkbox"
                    role="switch"
                    class="switch-input"
                  />
                  <span class="switch-track" aria-hidden="true"><span class="switch-thumb" /></span>
                </span>
              </label>
            </section>

            <section class="setting-card">
              <div class="card-head">
                <div class="card-head-title">
                  <Terminal :size="15" :stroke-width="1.8" class="card-icon" aria-hidden="true" />
                  <h3>调试与环境诊断</h3>
                </div>
              </div>

              <div class="switch-group">
                <label class="switch-row" for="chk-debug-mode">
                  <div class="switch-copy">
                    <span class="switch-title">启用 Debug 模式</span>
                    <span class="switch-desc">在对话消息卡片中显示模型原始响应与解析载荷</span>
                  </div>
                  <span class="switch-control">
                    <input
                      id="chk-debug-mode"
                      v-model="form.debug_mode"
                      type="checkbox"
                      role="switch"
                      class="switch-input"
                    />
                    <span class="switch-track" aria-hidden="true"><span class="switch-thumb" /></span>
                  </span>
                </label>

                <label class="switch-row" for="chk-clear-history">
                  <div class="switch-copy">
                    <span class="switch-title">显示「清空历史」快捷按钮</span>
                    <span class="switch-desc">在顶部栏暴露一键清空全部历史记录入口，便于从零调试</span>
                  </div>
                  <span class="switch-control">
                    <input
                      id="chk-clear-history"
                      v-model="form.show_clear_history"
                      type="checkbox"
                      role="switch"
                      class="switch-input"
                    />
                    <span class="switch-track" aria-hidden="true"><span class="switch-thumb" /></span>
                  </span>
                </label>
              </div>

              <div v-if="Object.keys(diag).length" class="diag-grid">
                <div v-for="(ok, k) in diag" :key="k" class="diag-pill">
                  <span class="diag-key">{{ k }}</span>
                  <span class="diag-status" :class="ok ? 'ok' : 'miss'">
                    <span class="diag-dot" aria-hidden="true" />
                    {{ ok ? '已就绪' : '未找到' }}
                  </span>
                </div>
              </div>
            </section>
          </template>

          <!-- TAB 2: LLM -->
          <template v-else-if="activeTab === 'llm'">
            <section class="setting-card">
              <div class="card-head">
                <div class="card-head-title">
                  <BrainCircuit :size="15" :stroke-width="1.8" class="card-icon" aria-hidden="true" />
                  <h3>主叙事模型 (GM)</h3>
                </div>
                <span class="card-hint">负责剧情推演、人物对话与状态变更</span>
              </div>

              <div class="field">
                <label for="main-llm-url">服务地址（支持直接填 IP:端口，如 127.0.0.1:11434）</label>
                <div class="input-with-btn">
                  <input
                    id="main-llm-url"
                    v-model="form.llm.base_url"
                    class="ios-input mono"
                    placeholder="127.0.0.1:11434 或 https://api.openai.com/v1"
                    autocorrect="off"
                    autocapitalize="none"
                    spellcheck="false"
                  />
                  <button
                    type="button"
                    class="ios-btn ios-btn-soft"
                    :disabled="discovering === 'main'"
                    @click="runDiscover('main')"
                  >
                    <Radar :size="14" :stroke-width="1.8" aria-hidden="true" />
                    <span>{{ discovering === 'main' ? '探测中…' : '自动探测' }}</span>
                  </button>
                </div>
              </div>

              <div class="grid-2">
                <div class="field">
                  <label for="main-llm-key">API Key（本地服务可留空）</label>
                  <div class="password-wrap">
                    <input
                      id="main-llm-key"
                      v-model="form.llm.api_key"
                      :type="showMainApiKey ? 'text' : 'password'"
                      class="ios-input mono has-eye"
                      autocomplete="off"
                    />
                    <button
                      type="button"
                      class="eye-btn"
                      :aria-pressed="showMainApiKey"
                      :aria-label="showMainApiKey ? '隐藏 API Key' : '显示 API Key'"
                      @click="showMainApiKey = !showMainApiKey"
                    >
                      <EyeOff v-if="showMainApiKey" :size="14" :stroke-width="1.8" aria-hidden="true" />
                      <Eye v-else :size="14" :stroke-width="1.8" aria-hidden="true" />
                    </button>
                  </div>
                </div>

                <div class="field">
                  <label for="main-llm-model">Model</label>
                  <select v-if="discoveredMainModels.length" id="main-llm-model" v-model="form.llm.model" class="ios-select mono">
                    <option v-for="m in discoveredMainModels" :key="m" :value="m">{{ m }}</option>
                  </select>
                  <input
                    v-else
                    id="main-llm-model"
                    v-model="form.llm.model"
                    class="ios-input mono"
                    placeholder="点击右侧自动探测或手动填写"
                    autocorrect="off"
                    autocapitalize="none"
                    spellcheck="false"
                  />
                </div>
              </div>

              <div class="grid-3">
                <div class="field">
                  <label for="main-temp">Temperature</label>
                  <input id="main-temp" v-model.number="form.llm.temperature" type="number" step="0.05" class="ios-input mono" />
                </div>
                <div class="field">
                  <label for="main-max-tokens">Max Tokens</label>
                  <input id="main-max-tokens" v-model.number="form.llm.max_tokens" type="number" class="ios-input mono" />
                </div>
                <div class="field">
                  <label for="main-timeout">Timeout (s)</label>
                  <input id="main-timeout" v-model.number="form.llm.timeout_sec" type="number" class="ios-input mono" />
                </div>
              </div>

              <div class="field">
                <div class="field-label-row">
                  <label for="main-reasoning">思考强度 (reasoning_effort)</label>
                  <span
                    v-if="getReasoningCap('main')"
                    class="cap-badge"
                    :class="getReasoningCap('main')?.supports_reasoning ? 'supported' : 'neutral'"
                  >
                    {{ getReasoningCap('main')?.hint }}
                  </span>
                </div>
                <select id="main-reasoning" v-model="form.llm.reasoning_effort" class="ios-select">
                  <option value="">默认（跟随模型，不传参数）</option>
                  <option v-for="lv in getReasoningOptions('main')" :key="lv" :value="lv">
                    {{ REASONING_LABELS[lv] || lv }}
                  </option>
                </select>
              </div>

              <div class="test-bar">
                <button type="button" class="ios-btn" :disabled="testing" @click="runTest('main')">
                  <CheckCircle2 :size="14" :stroke-width="1.8" aria-hidden="true" />
                  <span>{{ testing ? '测试中…' : '测试主模型连通性' }}</span>
                </button>
                <span v-if="testResult" role="status" aria-live="polite" class="status-pill" :class="testStatus">
                  {{ testResult }}
                </span>
              </div>
            </section>

            <section class="setting-card">
              <div class="card-head">
                <div class="card-head-title">
                  <BookOpenText :size="15" :stroke-width="1.8" class="card-icon" aria-hidden="true" />
                  <h3>独立结卷摘要模型</h3>
                </div>
                <span class="card-hint">可选，用于低成本后台压缩历史分卷</span>
              </div>

              <label class="switch-row" for="chk-compaction-enabled">
                <div class="switch-copy">
                  <span class="switch-title">启用独立摘要模型</span>
                  <span class="switch-desc">关闭时默认复用主叙事模型生成卷纲</span>
                </div>
                <span class="switch-control">
                  <input
                    id="chk-compaction-enabled"
                    v-model="form.compaction_llm.enabled"
                    type="checkbox"
                    role="switch"
                    class="switch-input"
                  />
                  <span class="switch-track" aria-hidden="true"><span class="switch-thumb" /></span>
                </span>
              </label>

              <div v-if="form.compaction_llm.enabled" class="nested-group">
                <div class="field">
                  <label for="comp-llm-url">摘要服务地址（支持 IP:端口）</label>
                  <div class="input-with-btn">
                    <input
                      id="comp-llm-url"
                      v-model="form.compaction_llm.base_url"
                      class="ios-input mono"
                      placeholder="127.0.0.1:11434"
                      autocorrect="off"
                      autocapitalize="none"
                      spellcheck="false"
                    />
                    <button
                      type="button"
                      class="ios-btn ios-btn-soft"
                      :disabled="discovering === 'compaction'"
                      @click="runDiscover('compaction')"
                    >
                      <Radar :size="14" :stroke-width="1.8" aria-hidden="true" />
                      <span>{{ discovering === 'compaction' ? '探测中…' : '自动探测' }}</span>
                    </button>
                  </div>
                </div>

                <div class="grid-2">
                  <div class="field">
                    <label for="comp-llm-key">摘要 API Key</label>
                    <div class="password-wrap">
                      <input
                        id="comp-llm-key"
                        v-model="form.compaction_llm.api_key"
                        :type="showCompactionApiKey ? 'text' : 'password'"
                        class="ios-input mono has-eye"
                        autocomplete="off"
                      />
                      <button
                        type="button"
                        class="eye-btn"
                        :aria-pressed="showCompactionApiKey"
                        :aria-label="showCompactionApiKey ? '隐藏摘要 API Key' : '显示摘要 API Key'"
                        @click="showCompactionApiKey = !showCompactionApiKey"
                      >
                        <EyeOff v-if="showCompactionApiKey" :size="14" :stroke-width="1.8" aria-hidden="true" />
                        <Eye v-else :size="14" :stroke-width="1.8" aria-hidden="true" />
                      </button>
                    </div>
                  </div>
                  <div class="field">
                    <label for="comp-llm-model">摘要 Model</label>
                    <select
                      v-if="discoveredCompactionModels.length"
                      id="comp-llm-model"
                      v-model="form.compaction_llm.model"
                      class="ios-select mono"
                    >
                      <option v-for="m in discoveredCompactionModels" :key="m" :value="m">{{ m }}</option>
                    </select>
                    <input
                      v-else
                      id="comp-llm-model"
                      v-model="form.compaction_llm.model"
                      class="ios-input mono"
                      autocorrect="off"
                      autocapitalize="none"
                      spellcheck="false"
                    />
                  </div>
                </div>

                <div class="field">
                  <div class="field-label-row">
                    <label for="comp-reasoning">摘要模型思考强度</label>
                    <span
                      v-if="getReasoningCap('compaction')"
                      class="cap-badge"
                      :class="getReasoningCap('compaction')?.supports_reasoning ? 'supported' : 'neutral'"
                    >
                      {{ getReasoningCap('compaction')?.hint }}
                    </span>
                  </div>
                  <select id="comp-reasoning" v-model="form.compaction_llm.reasoning_effort" class="ios-select">
                    <option value="">默认（跟随模型，不传参数）</option>
                    <option v-for="lv in getReasoningOptions('compaction')" :key="lv" :value="lv">
                      {{ REASONING_LABELS[lv] || lv }}
                    </option>
                  </select>
                </div>

                <span
                  v-if="compactionDiscoverMsg"
                  role="status"
                  aria-live="polite"
                  class="status-pill"
                  :class="compactionDiscoverOk === true ? 'ok' : compactionDiscoverOk === false ? 'error' : 'idle'"
                >
                  {{ compactionDiscoverMsg }}
                </span>
              </div>
            </section>
          </template>

          <!-- TAB 3: Episode & Compaction -->
          <template v-else-if="activeTab === 'episode'">
            <section class="setting-card">
              <div class="card-head">
                <div class="card-head-title">
                  <BookOpenText :size="15" :stroke-width="1.8" class="card-icon" aria-hidden="true" />
                  <h3>分卷轮次控制</h3>
                </div>
                <span class="card-hint">控制单卷长度，平衡上下文窗口与连贯性</span>
              </div>

              <div class="grid-3">
                <div class="field">
                  <label for="ep-soft">软窗口轮数</label>
                  <input id="ep-soft" v-model.number="form.episode.soft_turn_limit" type="number" min="5" class="ios-input mono" />
                  <span class="field-help">达到后提示建议结卷</span>
                </div>
                <div class="field">
                  <label for="ep-hard">硬上限轮数</label>
                  <input id="ep-hard" v-model.number="form.episode.hard_turn_limit" type="number" min="6" class="ios-input mono" />
                  <span class="field-help">达到后强制触发结卷</span>
                </div>
                <div class="field">
                  <label for="ep-tail">衔接尾巴轮数</label>
                  <input
                    id="ep-tail"
                    v-model.number="form.episode.tail_turns"
                    type="number"
                    min="1"
                    max="6"
                    class="ios-input mono"
                  />
                  <span class="field-help">保留到新卷的最近轮次</span>
                </div>
              </div>
            </section>

            <section class="setting-card">
              <div class="card-head">
                <div class="card-head-title">
                  <ShieldCheck :size="15" :stroke-width="1.8" class="card-icon" aria-hidden="true" />
                  <h3>结卷确认与归并策略</h3>
                </div>
              </div>

              <div class="field">
                <span class="label-text">结卷确认模式</span>
                <div class="radio-cards" role="radiogroup" aria-label="结卷确认模式">
                  <label class="radio-card" :class="{ selected: form.episode.handoff_mode === 'confirm' }">
                    <input v-model="form.episode.handoff_mode" type="radio" value="confirm" class="sr-radio" />
                    <span class="radio-card-head">
                      <span class="radio-dot" aria-hidden="true"><span v-if="form.episode.handoff_mode === 'confirm'" class="radio-dot-inner" /></span>
                      <span class="radio-card-title">弹窗确认微调</span>
                    </span>
                    <span class="radio-card-desc">结卷前预览并可手工修订卷纲与衔接近况</span>
                  </label>
                  <label class="radio-card" :class="{ selected: form.episode.handoff_mode === 'auto' }">
                    <input v-model="form.episode.handoff_mode" type="radio" value="auto" class="sr-radio" />
                    <span class="radio-card-head">
                      <span class="radio-dot" aria-hidden="true"><span v-if="form.episode.handoff_mode === 'auto'" class="radio-dot-inner" /></span>
                      <span class="radio-card-title">静默自动切换</span>
                    </span>
                    <span class="radio-card-desc">后台自动完成归档并无缝开启下一卷</span>
                  </label>
                </div>
              </div>

              <div class="field">
                <label for="ep-max-vol">卷纲归并提醒阈值（卷数）</label>
                <input
                  id="ep-max-vol"
                  v-model.number="form.episode.summary_max_volumes"
                  type="number"
                  min="5"
                  class="ios-input mono"
                  style="max-width: 200px"
                />
              </div>
            </section>
          </template>

          <!-- TAB 4: Media -->
          <template v-else-if="activeTab === 'media'">
            <section class="setting-card">
              <div class="card-head">
                <div class="card-head-title">
                  <ImageIcon :size="15" :stroke-width="1.8" class="card-icon" aria-hidden="true" />
                  <h3>出图 / 出片服务</h3>
                </div>
              </div>

              <label class="switch-row" for="chk-media-enabled">
                <div class="switch-copy">
                  <span class="switch-title">启用出图/出片服务</span>
                  <span class="switch-desc">允许在剧情卡片或角色立绘处生成本地插画</span>
                </div>
                <span class="switch-control">
                  <input
                    id="chk-media-enabled"
                    v-model="form.media.enabled"
                    type="checkbox"
                    role="switch"
                    class="switch-input"
                  />
                  <span class="switch-track" aria-hidden="true"><span class="switch-thumb" /></span>
                </span>
              </label>

              <div class="grid-2">
                <div class="field">
                  <label for="media-provider">适配器类型</label>
                  <select id="media-provider" v-model="form.media.provider_type" class="ios-select" @change="onMediaProviderChange">
                    <option value="noop">未配置 (NoOpMediaProvider)</option>
                    <option value="comfyui">本地 ComfyUI (comfyui)</option>
                  </select>
                </div>
                <div class="field">
                  <label for="media-endpoint">服务端点</label>
                  <input
                    id="media-endpoint"
                    v-model="form.media.endpoint"
                    placeholder="http://127.0.0.1:8188"
                    class="ios-input mono"
                    autocorrect="off"
                    autocapitalize="none"
                    spellcheck="false"
                  />
                </div>
              </div>
            </section>

            <section v-if="form.media.provider_type === 'comfyui'" class="setting-card">
              <div class="card-head">
                <div class="card-head-title">
                  <Terminal :size="15" :stroke-width="1.8" class="card-icon" aria-hidden="true" />
                  <h3>ComfyUI 工作流与节点映射</h3>
                </div>
              </div>

              <div class="field">
                <label for="media-wf-path">自定义工作流 API JSON 路径（留空使用内置 Krea2）</label>
                <input
                  id="media-wf-path"
                  v-model="mediaOpts.workflow_path"
                  placeholder="例如 E:\comfyui\workflows\my_workflow_api.json"
                  class="ios-input mono"
                  autocorrect="off"
                  autocapitalize="none"
                  spellcheck="false"
                />
                <span class="field-help">需在 ComfyUI 开启 Dev Mode → Save (API Format) 导出</span>
              </div>

              <div class="grid-2">
                <div class="field">
                  <label for="media-res-width">出图宽度 (Width)</label>
                  <input
                    id="media-res-width"
                    v-model.number="mediaOpts.width"
                    type="number"
                    min="256"
                    max="4096"
                    step="64"
                    placeholder="768"
                    class="ios-input mono"
                  />
                </div>
                <div class="field">
                  <label for="media-res-height">出图高度 (Height)</label>
                  <input
                    id="media-res-height"
                    v-model.number="mediaOpts.height"
                    type="number"
                    min="256"
                    max="4096"
                    step="64"
                    placeholder="1024"
                    class="ios-input mono"
                  />
                </div>
              </div>

              <div class="grid-3">
                <div class="field">
                  <label for="media-node-pos">正向提示词节点 ID</label>
                  <input id="media-node-pos" v-model="mediaOpts.prompt_node_id" placeholder="6" class="ios-input mono" />
                </div>
                <div class="field">
                  <label for="media-node-neg">负向提示词节点 ID</label>
                  <input id="media-node-neg" v-model="mediaOpts.negative_prompt_node_id" placeholder="7" class="ios-input mono" />
                </div>
                <div class="field">
                  <label for="media-node-sampler">采样器节点 ID</label>
                  <input id="media-node-sampler" v-model="mediaOpts.sampler_node_id" placeholder="3" class="ios-input mono" />
                </div>
              </div>

              <div class="strata-box">
                <label class="switch-row" for="chk-elastic-vram">
                  <div class="switch-copy">
                    <span class="switch-title">生图前调用 Strata 弹性释放显存</span>
                    <span class="switch-desc">仅本地大模型与 ComfyUI 共卡时开启；接远程 API 无需开启</span>
                  </div>
                  <span class="switch-control">
                    <input
                      id="chk-elastic-vram"
                      v-model="mediaOpts.elastic_vram"
                      type="checkbox"
                      role="switch"
                      class="switch-input"
                    />
                    <span class="switch-track" aria-hidden="true"><span class="switch-thumb" /></span>
                  </span>
                </label>

                <div v-if="mediaOpts.elastic_vram" class="nested-group">
                  <div class="grid-2">
                    <div class="field">
                      <label for="strata-url">Strata 地址（留空自动探测）</label>
                      <input
                        id="strata-url"
                        v-model="mediaOpts.strata_url"
                        placeholder="http://127.0.0.1:18500"
                        class="ios-input mono"
                        autocorrect="off"
                        autocapitalize="none"
                        spellcheck="false"
                      />
                    </div>
                    <div class="field">
                      <label for="strata-key">Strata API Key（留空自动读取）</label>
                      <div class="password-wrap">
                        <input
                          id="strata-key"
                          v-model="mediaOpts.strata_api_key"
                          :type="showStrataApiKey ? 'text' : 'password'"
                          placeholder="自动读取本机实例"
                          class="ios-input mono has-eye"
                          autocomplete="off"
                        />
                        <button
                          type="button"
                          class="eye-btn"
                          :aria-pressed="showStrataApiKey"
                          :aria-label="showStrataApiKey ? '隐藏 Strata Key' : '显示 Strata Key'"
                          @click="showStrataApiKey = !showStrataApiKey"
                        >
                          <EyeOff v-if="showStrataApiKey" :size="14" :stroke-width="1.8" aria-hidden="true" />
                          <Eye v-else :size="14" :stroke-width="1.8" aria-hidden="true" />
                        </button>
                      </div>
                    </div>
                  </div>
                  <div class="grid-2">
                    <div class="field">
                      <label for="strata-reserve">目标预留显存 (MiB)</label>
                      <input id="strata-reserve" v-model.number="mediaOpts.reserve_mib" type="number" class="ios-input mono" />
                    </div>
                    <div class="field">
                      <label for="strata-min">最低可用显存阈值 (MiB)</label>
                      <input id="strata-min" v-model.number="mediaOpts.min_required_mib" type="number" class="ios-input mono" />
                    </div>
                  </div>
                </div>
              </div>
            </section>

            <section class="setting-card">
              <div class="card-head">
                <div class="card-head-title">
                  <h3>扩展 JSON 配置</h3>
                </div>
                <span class="card-hint">分辨率、步数、CFG 等高级参数</span>
              </div>
              <div class="field">
                <textarea
                  v-model="form.media.extraJson"
                  rows="4"
                  class="ios-textarea mono code-area"
                  aria-label="媒体服务扩展 JSON 配置"
                  spellcheck="false"
                />
              </div>
            </section>
          </template>

          <!-- TAB 5: TTS -->
          <template v-else>
            <section class="setting-card">
              <div class="card-head">
                <div class="card-head-title">
                  <Volume2 :size="15" :stroke-width="1.8" class="card-icon" aria-hidden="true" />
                  <h3>配音服务配置</h3>
                </div>
              </div>

              <div class="switch-group">
                <label class="switch-row" for="chk-tts-enabled">
                  <div class="switch-copy">
                    <span class="switch-title">启用配音服务（预留插槽）</span>
                    <span class="switch-desc">开启后可在对话消息内触发语音合成</span>
                  </div>
                  <span class="switch-control">
                    <input
                      id="chk-tts-enabled"
                      v-model="form.tts.enabled"
                      type="checkbox"
                      role="switch"
                      class="switch-input"
                    />
                    <span class="switch-track" aria-hidden="true"><span class="switch-thumb" /></span>
                  </span>
                </label>

                <label class="switch-row" for="chk-tts-autoplay">
                  <div class="switch-copy">
                    <span class="switch-title">自动朗读对白</span>
                    <span class="switch-desc">推演完成时自动播放角色台词配音</span>
                  </div>
                  <span class="switch-control">
                    <input
                      id="chk-tts-autoplay"
                      v-model="form.tts.auto_play"
                      type="checkbox"
                      role="switch"
                      class="switch-input"
                    />
                    <span class="switch-track" aria-hidden="true"><span class="switch-thumb" /></span>
                  </span>
                </label>
              </div>

              <div class="grid-2">
                <div class="field">
                  <label for="tts-provider">适配器类型</label>
                  <select id="tts-provider" v-model="form.tts.provider_type" class="ios-select">
                    <option value="noop">未配置 (NoOpTTSProvider)</option>
                  </select>
                </div>
                <div class="field">
                  <label for="tts-endpoint">服务端点</label>
                  <input
                    id="tts-endpoint"
                    v-model="form.tts.endpoint"
                    class="ios-input mono"
                    placeholder="http://127.0.0.1:9880"
                    autocorrect="off"
                    autocapitalize="none"
                    spellcheck="false"
                  />
                </div>
              </div>
            </section>

            <section class="setting-card">
              <div class="card-head">
                <div class="card-head-title">
                  <h3>声线映射与高级参数</h3>
                </div>
              </div>
              <div class="field">
                <label for="tts-voicemap">角色声线映射 JSON</label>
                <textarea id="tts-voicemap" v-model="form.tts.voiceMapJson" rows="3" class="ios-textarea mono code-area" spellcheck="false" />
              </div>
              <div class="field">
                <label for="tts-extra">扩展 JSON 配置</label>
                <textarea id="tts-extra" v-model="form.tts.extraJson" rows="3" class="ios-textarea mono code-area" spellcheck="false" />
              </div>
            </section>
          </template>
        </div>
      </div>

      <!-- Footer -->
      <footer class="shell-footer">
        <div class="footer-meta">
          <kbd class="kbd-chip">Esc</kbd>
          <span class="footer-hint">退出设置</span>
          <span class="footer-sep" aria-hidden="true">·</span>
          <span class="footer-theme-chip">当前皮肤：{{ activeSkinName }}</span>
        </div>
        <div class="footer-btns">
          <button
            v-if="inGame"
            type="button"
            class="ios-btn return-title-btn"
            @click="emit('return-to-title')"
          >
            <Home :size="14" :stroke-width="1.85" aria-hidden="true" />
            <span>返回主菜单</span>
          </button>
          <button type="button" class="ios-btn" @click="emit('close')">取消</button>
          <button type="submit" class="ios-btn ios-btn-primary save-btn" :disabled="saving">
            {{ saving ? '保存中…' : '保存设置' }}
          </button>
        </div>
      </footer>
    </form>
  </div>
</template>

<style scoped>
.settings-backdrop {
  position: fixed;
  inset: 0;
  z-index: 120;
  background: rgba(4, 7, 12, 0.56);
  backdrop-filter: blur(8px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}

.settings-shell {
  position: relative;
  width: min(900px, 95vw);
  height: min(680px, 88vh);
  background: var(--ios-bg-grouped);
  border: 1px solid var(--ios-separator-strong);
  border-radius: 18px;
  box-shadow: var(--shadow-sheet);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  animation: shell-pop-in 0.2s cubic-bezier(0.22, 1, 0.36, 1);
}

@keyframes shell-pop-in {
  from {
    opacity: 0;
    transform: translateY(8px) scale(0.985);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

.shell-ornament {
  color: var(--ios-accent);
  opacity: 0.42;
  pointer-events: none;
  z-index: 3;
}

/* Header */
.shell-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 15px 22px;
  background: var(--ios-surface);
  border-bottom: 1px solid var(--ios-separator);
  flex-shrink: 0;
}

.header-title-group {
  display: flex;
  align-items: center;
  gap: 12px;
}

.header-crest {
  width: 32px;
  height: 32px;
  border-radius: 10px;
  background: var(--ios-accent-soft);
  border: 1px solid var(--ios-separator-strong);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.crest-diamond {
  width: 11px;
  height: 11px;
  background: var(--ios-accent);
  transform: rotate(45deg);
  border-radius: 2px;
  box-shadow: 0 0 10px var(--ios-accent-soft);
}

.header-title {
  margin: 0;
  font-family: var(--font-serif);
  font-size: 17px;
  font-weight: 700;
  letter-spacing: 0.04em;
  color: var(--ios-label-primary);
  line-height: 1.25;
}

.header-subtitle {
  margin: 2px 0 0;
  font-size: 11.5px;
  color: var(--ios-label-secondary);
}

.close-btn {
  border-radius: 10px;
}

/* Split Body */
.shell-body {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: 214px minmax(0, 1fr);
}

/* Left Nav */
.shell-nav {
  padding: 14px 10px;
  background: var(--ios-surface);
  border-right: 1px solid var(--ios-separator);
  display: flex;
  flex-direction: column;
  gap: 4px;
  overflow-y: auto;
}

.nav-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 10px 11px;
  border: 1px solid transparent;
  border-radius: 11px;
  background: transparent;
  text-align: left;
  color: var(--ios-label-secondary);
  transition: background var(--transition-fast), color var(--transition-fast), border-color var(--transition-fast);
}

.nav-item:hover {
  background: var(--ios-fill-secondary);
  color: var(--ios-label-primary);
}

.nav-item.active {
  background: var(--ios-accent-soft);
  border-color: var(--ios-separator-strong);
  color: var(--ios-label-primary);
}

.nav-item.active::before {
  content: '';
  position: absolute;
  left: -1px;
  top: 22%;
  bottom: 22%;
  width: 3px;
  border-radius: 0 3px 3px 0;
  background: var(--ios-accent);
}

.nav-icon-wrap {
  width: 30px;
  height: 30px;
  border-radius: 8px;
  background: var(--ios-fill-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  color: var(--ios-label-secondary);
  transition: background var(--transition-fast), color var(--transition-fast);
}

.nav-item.active .nav-icon-wrap {
  background: var(--ios-accent);
  color: var(--ios-on-accent);
}

.nav-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
  flex: 1;
}

.nav-label {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.3;
}

.nav-sub {
  font-size: 11px;
  color: var(--ios-label-tertiary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.nav-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex-shrink: 0;
}

.nav-dot.online {
  background: var(--ios-green-dot);
  box-shadow: 0 0 6px var(--ios-green-dot);
}

.nav-dot.off {
  background: var(--ios-gray-dot);
  opacity: 0.7;
}

/* Right Content */
.shell-content {
  padding: 18px 20px 22px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.setting-card {
  background: var(--ios-surface);
  border: 1px solid var(--ios-separator);
  border-radius: 14px;
  padding: 16px;
  box-shadow: var(--shadow-card);
  display: flex;
  flex-direction: column;
  gap: 13px;
}

.card-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--ios-separator);
}

.card-head-title {
  display: flex;
  align-items: center;
  gap: 7px;
}

.card-head-title h3 {
  margin: 0;
  font-size: 13.5px;
  font-weight: 700;
  color: var(--ios-label-primary);
  letter-spacing: 0.01em;
}

.card-icon {
  color: var(--ios-accent);
  flex-shrink: 0;
}

.card-hint {
  font-size: 11.5px;
  color: var(--ios-label-tertiary);
}

/* Form Fields */
.field {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
}

.field > label,
.label-text {
  font-size: 12px;
  font-weight: 500;
  color: var(--ios-label-secondary);
}

.field-help {
  font-size: 11px;
  color: var(--ios-label-tertiary);
}

.grid-2 {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.grid-3 {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}

.input-with-btn {
  display: flex;
  align-items: stretch;
  gap: 8px;
}

.input-with-btn .ios-input {
  flex: 1;
}

.password-wrap {
  position: relative;
  display: flex;
  align-items: center;
}

.ios-input.has-eye {
  padding-right: 34px;
}

.eye-btn {
  position: absolute;
  right: 6px;
  top: 50%;
  transform: translateY(-50%);
  width: 26px;
  height: 26px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--ios-label-tertiary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: background var(--transition-fast), color var(--transition-fast);
}

.eye-btn:hover {
  background: var(--ios-fill-secondary);
  color: var(--ios-label-primary);
}

.mono {
  font-family: var(--font-mono);
  font-size: 12.5px;
}

.code-area {
  line-height: 1.5;
  resize: vertical;
}

.field-label-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.field-label-row label {
  font-size: 12px;
  font-weight: 500;
  color: var(--ios-label-secondary);
}

.cap-badge {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: var(--radius-pill);
  font-weight: 500;
}

.cap-badge.supported {
  background: var(--ios-green-soft);
  color: var(--ios-green);
}

.cap-badge.neutral {
  background: var(--ios-fill-secondary);
  color: var(--ios-label-secondary);
}

/* Custom Accessible Switch */
.switch-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.switch-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--ios-bg-grouped);
  border: 1px solid var(--ios-separator);
  cursor: pointer;
  transition: border-color var(--transition-fast), background var(--transition-fast);
}

.switch-row:hover {
  border-color: var(--ios-separator-strong);
}

.switch-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.switch-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--ios-label-primary);
}

.switch-desc {
  font-size: 11.5px;
  color: var(--ios-label-secondary);
  line-height: 1.4;
}

.switch-control {
  position: relative;
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
}

.switch-input {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  margin: 0;
  opacity: 0;
  cursor: pointer;
  z-index: 1;
}

.switch-track {
  width: 40px;
  height: 22px;
  border-radius: 999px;
  background: var(--ios-fill-primary);
  border: 1px solid var(--ios-separator-strong);
  padding: 2px;
  display: inline-flex;
  align-items: center;
  transition: background var(--transition-fast), border-color var(--transition-fast);
}

.switch-thumb {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: var(--ios-label-secondary);
  transition: transform var(--transition-fast), background var(--transition-fast);
}

.switch-input:checked + .switch-track {
  background: var(--ios-accent);
  border-color: var(--ios-accent);
}

.switch-input:checked + .switch-track .switch-thumb {
  transform: translateX(18px);
  background: var(--ios-on-accent);
}

.switch-input:focus-visible + .switch-track {
  outline: 2px solid var(--ios-accent);
  outline-offset: 2px;
}

/* Diagnostics Grid */
.diag-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
  gap: 8px;
}

.diag-pill {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 11px;
  border-radius: 9px;
  background: var(--ios-bg-grouped);
  border: 1px solid var(--ios-separator);
  font-size: 12px;
}

.diag-key {
  font-family: var(--font-mono);
  color: var(--ios-label-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.diag-status {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11.5px;
  font-weight: 600;
  flex-shrink: 0;
}

.diag-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.diag-status.ok {
  color: var(--ios-green);
}

.diag-status.ok .diag-dot {
  background: var(--ios-green-dot);
}

.diag-status.miss {
  color: var(--ios-label-tertiary);
}

.diag-status.miss .diag-dot {
  background: var(--ios-gray-dot);
}

/* Test Bar & Status Pill */
.test-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding-top: 2px;
}

.status-pill {
  font-size: 12px;
  padding: 5px 10px;
  border-radius: 8px;
  background: var(--ios-fill-secondary);
  color: var(--ios-label-secondary);
  border: 1px solid var(--ios-separator);
}

.status-pill.ok {
  background: var(--ios-green-soft);
  color: var(--ios-green);
  border-color: transparent;
}

.status-pill.error {
  background: var(--ios-red-soft);
  color: var(--ios-red);
  border-color: transparent;
}

.nested-group {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding-top: 4px;
}

.strata-box {
  padding: 12px;
  border-radius: 12px;
  background: var(--ios-accent-soft);
  border: 1px solid var(--ios-separator-strong);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.strata-box .switch-row {
  background: var(--ios-surface);
}

/* Radio Cards (Episode handoff mode) */
.radio-cards {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.radio-card {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 11px 12px;
  border-radius: 11px;
  border: 1.5px solid var(--ios-separator);
  background: var(--ios-bg-grouped);
  cursor: pointer;
  transition: border-color var(--transition-fast), background var(--transition-fast);
}

.radio-card:hover {
  border-color: var(--ios-separator-strong);
}

.radio-card.selected {
  border-color: var(--ios-accent);
  background: var(--ios-accent-soft);
}

.sr-radio {
  position: absolute;
  opacity: 0;
  width: 1px;
  height: 1px;
}

.radio-card-head {
  display: flex;
  align-items: center;
  gap: 7px;
}

.radio-dot {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 1.5px solid var(--ios-separator-strong);
  background: var(--ios-surface);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.radio-card.selected .radio-dot {
  border-color: var(--ios-accent);
}

.radio-dot-inner {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--ios-accent);
}

.radio-card-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--ios-label-primary);
}

.radio-card-desc {
  font-size: 11.5px;
  color: var(--ios-label-secondary);
  padding-left: 21px;
}

/* Theme Cards */
.theme-cards-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.theme-card {
  position: relative;
  text-align: left;
  padding: 9px;
  border-radius: 12px;
  border: 1.5px solid var(--ios-separator);
  background: var(--ios-bg-grouped);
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
  background: var(--ios-surface);
  box-shadow: 0 0 0 1px var(--ios-accent), 0 8px 18px rgba(0, 0, 0, 0.16);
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
  height: 70px;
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
  padding: 1px 6px;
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

/* Footer */
.shell-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 22px;
  background: var(--ios-surface);
  border-top: 1px solid var(--ios-separator);
  flex-shrink: 0;
}

.footer-meta {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 11.5px;
  color: var(--ios-label-tertiary);
}

.kbd-chip {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 1px 6px;
  border-radius: 5px;
  border: 1px solid var(--ios-separator-strong);
  background: var(--ios-bg-grouped);
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: var(--ios-label-secondary);
}

.footer-sep {
  opacity: 0.5;
}

.footer-theme-chip {
  color: var(--ios-label-secondary);
}

.return-title-btn {
  border-color: var(--ios-separator-strong);
  color: var(--ios-accent);
  background: var(--ios-accent-soft);
  font-weight: 600;
}

.return-title-btn:hover {
  border-color: var(--ios-accent);
  filter: brightness(1.05);
}

.footer-btns {
  display: flex;
  align-items: center;
  gap: 8px;
}

.save-btn {
  padding: 0 16px;
}

/* Responsive */
@media (max-width: 740px) {
  .settings-backdrop {
    padding: 0;
  }

  .settings-shell {
    width: 100vw;
    height: 100vh;
    border-radius: 0;
    border: none;
  }

  .shell-body {
    grid-template-columns: 1fr;
    grid-template-rows: auto minmax(0, 1fr);
  }

  .shell-nav {
    flex-direction: row;
    border-right: none;
    border-bottom: 1px solid var(--ios-separator);
    padding: 8px 12px;
    overflow-x: auto;
  }

  .nav-item {
    width: auto;
    padding: 7px 10px;
    flex-shrink: 0;
  }

  .nav-item.active::before {
    display: none;
  }

  .nav-sub {
    display: none;
  }

  .theme-cards-grid,
  .grid-2,
  .grid-3,
  .radio-cards {
    grid-template-columns: 1fr;
  }

  .footer-meta {
    display: none;
  }

  .shell-footer {
    justify-content: flex-end;
  }
}
</style>
