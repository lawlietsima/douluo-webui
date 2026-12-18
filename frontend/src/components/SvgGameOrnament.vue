<script setup lang="ts">
import { computed } from 'vue'

defineProps<{
  variant?: 'corners' | 'divider' | 'halo' | 'flame-border'
  active?: boolean
}>()

const uid = computed(() => Math.random().toString(36).slice(2, 8))
</script>

<template>
  <!-- 1. Crisp Fine-Line Phoenix-Plume & Dragon-Cloud Corner Ornaments -->
  <div
    v-if="!variant || variant === 'corners'"
    class="svg-ornament-corners"
    :class="{ 'is-active': active }"
    aria-hidden="true"
  >
    <svg
      v-for="pos in ['tl', 'tr', 'bl', 'br']"
      :key="pos"
      class="corner"
      :class="pos"
      viewBox="0 0 52 52"
      fill="none"
    >
      <defs>
        <linearGradient :id="`cFiligree-${uid}-${pos}`" x1="2" y1="2" x2="48" y2="48" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stop-color="currentColor" stop-opacity="0.95" />
          <stop offset="65%" stop-color="currentColor" stop-opacity="0.55" />
          <stop offset="100%" stop-color="currentColor" stop-opacity="0" />
        </linearGradient>
      </defs>
      <!-- Outer Dragon-Phoenix Sweep -->
      <path
        d="M3 44 C3 23, 6 13, 12 8 C17 4, 27 3, 44 3"
        :stroke="`url(#cFiligree-${uid}-${pos})`"
        stroke-width="1.35"
        stroke-linecap="round"
      />
      <!-- Inner Cloud Scroll (精致祥云卷) -->
      <path
        d="M8 30 C8 20, 11 14, 16 11 C21 8, 25 9.5, 26 12.5 C26.8 14.8, 24.5 16.5, 22.5 15.5 C20.8 14.6, 21.5 12.5, 23 12.5"
        stroke="currentColor"
        stroke-width="1.1"
        stroke-linecap="round"
        opacity="0.68"
      />
      <path
        d="M30 8 C20 8, 14 11, 11 16"
        stroke="currentColor"
        stroke-width="1"
        stroke-linecap="round"
        opacity="0.48"
      />
      <!-- Delicate Corner Diamond Crest -->
      <polygon points="5,5 10,5 5,10" fill="currentColor" opacity="0.88" class="corner-crest" />
    </svg>
  </div>

  <!-- 2. Crisp Golden-Crow Wing Chapter Divider -->
  <div v-else-if="variant === 'divider'" class="svg-ornament-divider" aria-hidden="true">
    <svg viewBox="0 0 320 22" fill="none" class="divider-svg">
      <defs>
        <linearGradient :id="`divFine-${uid}`" x1="0" y1="11" x2="320" y2="11" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stop-color="currentColor" stop-opacity="0" />
          <stop offset="32%" stop-color="currentColor" stop-opacity="0.55" />
          <stop offset="50%" stop-color="currentColor" stop-opacity="0.95" />
          <stop offset="68%" stop-color="currentColor" stop-opacity="0.55" />
          <stop offset="100%" stop-color="currentColor" stop-opacity="0" />
        </linearGradient>
      </defs>
      <path d="M16 11 Q88 11 144 8.5 Q154 7.5 156 11 Q148 13.5 120 12" :stroke="`url(#divFine-${uid})`" stroke-width="1.1" stroke-linecap="round" />
      <path d="M304 11 Q232 11 176 8.5 Q166 7.5 164 11 Q172 13.5 200 12" :stroke="`url(#divFine-${uid})`" stroke-width="1.1" stroke-linecap="round" />
      <polygon points="160,3 163.5,8.5 168,11 163.5,13.5 160,19 156.5,13.5 152,11 156.5,8.5" fill="currentColor" opacity="0.92" class="center-crest" />
    </svg>
  </div>

  <!-- 3. Crisp Sun Golden-Crow Emblem Halo for Protagonist Avatar -->
  <svg v-else-if="variant === 'halo'" class="svg-avatar-halo" viewBox="0 0 80 80" fill="none" aria-hidden="true">
    <g class="halo-rays">
      <path
        v-for="i in 12"
        :key="i"
        :transform="`rotate(${(i - 1) * 30} 40 40)`"
        d="M40 3.5 L42 10.5 L40 12 L38 10.5 Z"
        fill="currentColor"
        :opacity="i % 2 === 0 ? 0.85 : 0.48"
      />
    </g>
    <circle
      cx="40"
      cy="40"
      r="28.5"
      stroke="currentColor"
      stroke-width="1.1"
      stroke-dasharray="12 5 3 5"
      opacity="0.7"
      class="halo-inner"
    />
  </svg>

  <!-- 4. Ultra-Crisp 1.5px Smooth Gradient Light-Sweep Border (No coarse lines, no dashed dots) -->
  <svg
    v-else-if="variant === 'flame-border'"
    class="svg-sweep-border"
    :class="{ 'is-active': active }"
    viewBox="0 0 400 200"
    preserveAspectRatio="none"
    fill="none"
    aria-hidden="true"
  >
    <defs>
      <linearGradient :id="`sweepGrad-${uid}`" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="400" y2="200">
        <stop offset="0%" stop-color="currentColor" stop-opacity="0" />
        <stop offset="35%" stop-color="currentColor" stop-opacity="0.18" />
        <stop offset="50%" stop-color="currentColor" stop-opacity="1" />
        <stop offset="65%" stop-color="currentColor" stop-opacity="0.18" />
        <stop offset="100%" stop-color="currentColor" stop-opacity="0" />
        <animateTransform
          attributeName="gradientTransform"
          type="rotate"
          from="0 200 100"
          to="360 200 100"
          dur="6s"
          repeatCount="indefinite"
        />
      </linearGradient>
    </defs>
    <rect
      x="0.75"
      y="0.75"
      width="398.5"
      height="198.5"
      rx="14"
      ry="14"
      :stroke="`url(#sweepGrad-${uid})`"
      stroke-width="1.5"
      vector-effect="non-scaling-stroke"
    />
  </svg>
</template>

<style scoped>
.svg-ornament-corners {
  position: absolute;
  inset: 0;
  pointer-events: none;
  color: var(--ios-accent);
  opacity: 0.72;
  transition: opacity var(--transition-normal);
  z-index: 2;
}
.svg-ornament-corners.is-active {
  opacity: 0.96;
}
.corner {
  position: absolute;
  width: 34px;
  height: 34px;
}
.corner.tl {
  top: 2px;
  left: 2px;
}
.corner.tr {
  top: 2px;
  right: 2px;
  transform: scaleX(-1);
}
.corner.bl {
  bottom: 2px;
  left: 2px;
  transform: scaleY(-1);
}
.corner.br {
  bottom: 2px;
  right: 2px;
  transform: scale(-1);
}
.svg-ornament-corners.is-active .corner-crest {
  animation: soulPulse 2.8s ease-in-out infinite;
}

.svg-ornament-divider {
  display: flex;
  justify-content: center;
  align-items: center;
  color: var(--ios-accent);
  pointer-events: none;
  margin: 4px 0 8px;
}
.divider-svg {
  width: 240px;
  height: 18px;
}
.center-crest {
  animation: soulPulse 3s ease-in-out infinite;
}

.svg-avatar-halo {
  position: absolute;
  inset: -11px;
  width: calc(100% + 22px);
  height: calc(100% + 22px);
  color: var(--ios-accent);
  pointer-events: none;
}
.halo-rays {
  transform-origin: 40px 40px;
  animation: soulSpinSlow 24s linear infinite;
}
.halo-inner {
  transform-origin: 40px 40px;
  animation: soulSpinReverse 16s linear infinite;
}

.svg-sweep-border {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  color: var(--ios-accent);
  pointer-events: none;
  z-index: 2;
  opacity: 0.65;
  transition: opacity var(--transition-normal);
}
.svg-sweep-border.is-active {
  opacity: 1;
}
</style>
