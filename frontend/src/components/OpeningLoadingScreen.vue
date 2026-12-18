<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { Square } from 'lucide-vue-next'

const emit = defineEmits<{
  (e: 'cancel'): void
}>()

const phases = [
  '正在唤醒武魂殿星图…',
  '凝聚先天魂力脉络…',
  '推演初生境遇与命运抉择…',
]
const phaseIdx = ref(0)
let timer: number | undefined

onMounted(() => {
  timer = window.setInterval(() => {
    phaseIdx.value = (phaseIdx.value + 1) % phases.length
  }, 2400)
})

onUnmounted(() => {
  if (timer !== undefined) window.clearInterval(timer)
})
</script>

<template>
  <div class="opening-loading-overlay" role="status" aria-live="polite" aria-label="正在生成开局剧情与选项">
    <div class="loading-backdrop-glow" aria-hidden="true" />

    <div class="loading-core">
      <!-- Animated Douluo Soul-Ring Astrolabe & Spirit Crystal -->
      <svg class="loading-sigil" viewBox="0 0 280 280" fill="none" aria-hidden="true">
        <defs>
          <radialGradient id="loadCoreGlow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stop-color="var(--ios-accent)" stop-opacity="0.45" />
            <stop offset="60%" stop-color="var(--ios-accent)" stop-opacity="0.1" />
            <stop offset="100%" stop-color="var(--ios-accent)" stop-opacity="0" />
          </radialGradient>
          <linearGradient id="loadCrystalGrad" x1="110" y1="90" x2="170" y2="190" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stop-color="#fff4d2" />
            <stop offset="50%" stop-color="var(--ios-accent)" />
            <stop offset="100%" stop-color="var(--ios-accent-hover)" />
          </linearGradient>
        </defs>

        <circle cx="140" cy="140" r="130" fill="url(#loadCoreGlow)" />

        <!-- Outer Rune Ring -->
        <g class="spin-cw" style="transform-origin: 140px 140px">
          <circle
            cx="140"
            cy="140"
            r="118"
            stroke="var(--ios-accent)"
            stroke-width="1.3"
            stroke-dasharray="18 8 4 8"
            opacity="0.68"
          />
          <g v-for="i in 12" :key="`lt-${i}`" :transform="`rotate(${(i - 1) * 30} 140 140)`">
            <polygon points="140,16 143,23 140,26 137,23" fill="var(--ios-accent)" opacity="0.85" />
          </g>
        </g>

        <!-- Middle Counter-Rotating Soul Ring -->
        <g class="spin-ccw" style="transform-origin: 140px 140px">
          <circle
            cx="140"
            cy="140"
            r="92"
            stroke="var(--ios-accent)"
            stroke-width="1.6"
            stroke-dasharray="36 12"
            opacity="0.82"
          />
          <circle cx="140" cy="140" r="76" stroke="var(--ios-accent)" stroke-width="0.9" stroke-dasharray="4 6" opacity="0.5" />
        </g>

        <!-- Expanding Pulse Ring -->
        <circle cx="140" cy="140" r="56" stroke="var(--ios-accent)" stroke-width="1.4" class="pulse-ring" />

        <!-- Central Spirit Crystal -->
        <g class="crystal-float">
          <polygon
            points="140,94 166,140 140,186 114,140"
            fill="url(#loadCrystalGrad)"
            stroke="#fff6dc"
            stroke-width="1.4"
          />
          <polygon
            points="140,106 156,140 140,174 124,140"
            fill="#ffffff"
            fill-opacity="0.22"
          />
          <line x1="140" y1="94" x2="140" y2="186" stroke="#fff6dc" stroke-width="0.9" opacity="0.75" />
          <line x1="114" y1="140" x2="166" y2="140" stroke="#fff6dc" stroke-width="0.9" opacity="0.75" />
        </g>
      </svg>

      <div class="loading-text-block">
        <div class="loading-title">武 魂 觉 醒 · 命 运 启 幕</div>
        <div class="loading-phase">{{ phases[phaseIdx] }}</div>
      </div>

      <div class="loading-bar-track" aria-hidden="true">
        <div class="loading-bar-sweep" />
      </div>

      <button type="button" class="cancel-load-btn" @click="emit('cancel')">
        <Square :size="12" :stroke-width="2" aria-hidden="true" />
        <span>中止生成</span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.opening-loading-overlay {
  position: fixed;
  inset: 0;
  z-index: 160;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--stage-bg);
  backdrop-filter: blur(12px);
  animation: fadeInOverlay 240ms ease-out;
}

.loading-backdrop-glow {
  position: absolute;
  width: min(560px, 85vw);
  height: min(560px, 85vw);
  border-radius: 50%;
  background: radial-gradient(circle, var(--ios-accent-soft) 0%, transparent 70%);
  filter: blur(36px);
  pointer-events: none;
}

.loading-core {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 20px;
  padding: 24px;
  text-align: center;
}

.loading-sigil {
  width: min(240px, 56vw);
  height: auto;
  filter: drop-shadow(0 10px 28px var(--ios-accent-soft));
}

.loading-text-block {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}

.loading-title {
  font-family: var(--font-serif);
  font-size: clamp(20px, 2.8vw, 26px);
  font-weight: 800;
  letter-spacing: 0.24em;
  padding-left: 0.24em;
  color: var(--ios-label-primary);
}

.loading-phase {
  font-size: 13.5px;
  color: var(--ios-accent);
  font-weight: 500;
  letter-spacing: 0.06em;
  min-height: 20px;
}

.loading-bar-track {
  width: 240px;
  height: 4px;
  border-radius: 999px;
  background: var(--ios-fill-primary);
  border: 1px solid var(--ios-separator);
  overflow: hidden;
  position: relative;
}

.loading-bar-sweep {
  position: absolute;
  inset: 0;
  width: 45%;
  border-radius: 999px;
  background: linear-gradient(90deg, transparent, var(--ios-accent), transparent);
  animation: sweepBar 1.5s ease-in-out infinite;
}

.cancel-load-btn {
  margin-top: 6px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 14px;
  border-radius: 999px;
  border: 1px solid var(--ios-separator-strong);
  background: var(--ios-surface);
  color: var(--ios-label-secondary);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all var(--transition-fast);
}

.cancel-load-btn:hover {
  border-color: var(--ios-red);
  color: var(--ios-red);
}

.spin-cw {
  animation: spinCW 26s linear infinite;
}
.spin-ccw {
  animation: spinCCW 18s linear infinite;
}
.pulse-ring {
  transform-origin: 140px 140px;
  animation: pulseExpand 2.2s ease-out infinite;
}
.crystal-float {
  animation: crystalHover 2.8s ease-in-out infinite;
}

@keyframes fadeInOverlay {
  from { opacity: 0; }
  to { opacity: 1; }
}
@keyframes spinCW {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
@keyframes spinCCW {
  from { transform: rotate(360deg); }
  to { transform: rotate(0deg); }
}
@keyframes pulseExpand {
  0% { transform: scale(0.85); opacity: 0.75; }
  100% { transform: scale(1.45); opacity: 0; }
}
@keyframes crystalHover {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-5px); }
}
@keyframes sweepBar {
  0% { transform: translateX(-100%); }
  100% { transform: translateX(260%); }
}

@media (prefers-reduced-motion: reduce) {
  .spin-cw,
  .spin-ccw,
  .pulse-ring,
  .crystal-float,
  .loading-bar-sweep {
    animation: none;
  }
}
</style>
