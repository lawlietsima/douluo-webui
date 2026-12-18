<script setup lang="ts">
import { FolderOpen, Play, Settings, Sparkles } from 'lucide-vue-next'

defineProps<{
  branchName: string
  slotCount: number
  hasActiveGame?: boolean
  activeEpisode?: number
  activeTurn?: number
  streaming?: boolean
}>()

const emit = defineEmits<{
  (e: 'continue-game'): void
  (e: 'start-game'): void
  (e: 'open-slots'): void
  (e: 'open-settings'): void
}>()
</script>

<template>
  <section class="start-screen" aria-label="游戏开始界面">
    <!-- Full-Viewport Carved Stone & Arcane Bas-Relief Temple Mural -->
    <svg
      class="bg-mural-svg"
      viewBox="0 0 1600 900"
      preserveAspectRatio="xMidYMid slice"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <defs>
        <!-- Carved Stone & Bronze Relief Gradients -->
        <linearGradient id="archGrad" x1="800" y1="0" x2="800" y2="900" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stop-color="var(--mural-accent)" stop-opacity="0.22" />
          <stop offset="50%" stop-color="var(--mural-accent)" stop-opacity="0.06" />
          <stop offset="100%" stop-color="var(--mural-accent)" stop-opacity="0.24" />
        </linearGradient>

        <linearGradient id="pillarFill" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stop-color="var(--mural-shadow)" stop-opacity="0.16" />
          <stop offset="35%" stop-color="var(--mural-highlight)" stop-opacity="0.14" />
          <stop offset="70%" stop-color="var(--mural-accent)" stop-opacity="0.08" />
          <stop offset="100%" stop-color="var(--mural-shadow)" stop-opacity="0.18" />
        </linearGradient>

        <linearGradient id="mountainFar" x1="800" y1="620" x2="800" y2="900" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stop-color="var(--mural-accent)" stop-opacity="0.18" />
          <stop offset="100%" stop-color="var(--mural-accent)" stop-opacity="0.04" />
        </linearGradient>

        <linearGradient id="mountainNear" x1="800" y1="710" x2="800" y2="900" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stop-color="var(--mural-accent)" stop-opacity="0.28" />
          <stop offset="100%" stop-color="var(--mural-deep)" stop-opacity="0.12" />
        </linearGradient>

        <linearGradient id="leylineGrad" x1="80" y1="450" x2="1520" y2="450" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stop-color="var(--mural-accent)" stop-opacity="0.06" />
          <stop offset="50%" stop-color="var(--mural-highlight)" stop-opacity="0.42" />
          <stop offset="100%" stop-color="var(--mural-accent)" stop-opacity="0.06" />
        </linearGradient>

        <radialGradient id="leftArcaneGlow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stop-color="var(--mural-accent)" stop-opacity="0.14" />
          <stop offset="65%" stop-color="var(--mural-accent)" stop-opacity="0.04" />
          <stop offset="100%" stop-color="var(--mural-accent)" stop-opacity="0" />
        </radialGradient>

        <!-- Bas-Relief Emboss Filter -->
        <filter id="stoneRelief" x="-5%" y="-5%" width="110%" height="110%">
          <feDropShadow dx="1" dy="2" stdDeviation="1.6" flood-color="var(--mural-shadow)" flood-opacity="0.28" />
        </filter>
      </defs>

      <!-- 1. Grand Temple Archway & Recessed Niche Framing (神殿穹顶拱门浮雕) -->
      <g filter="url(#stoneRelief)">
        <!-- Outer Carved Frame -->
        <rect x="22" y="22" width="1556" height="856" rx="16" stroke="var(--mural-accent)" stroke-width="1.6" stroke-opacity="0.45" />
        <rect x="34" y="34" width="1532" height="832" rx="10" stroke="var(--mural-highlight)" stroke-width="0.9" stroke-opacity="0.32" />

        <!-- Grand Temple Arch Span -->
        <path
          d="M110 866 V260 C110 110, 340 42, 800 42 C1260 42, 1490 110, 1490 260 V866"
          stroke="var(--mural-accent)"
          stroke-width="2.2"
          stroke-opacity="0.34"
        />
        <path
          d="M126 866 V268 C126 128, 350 60, 800 60 C1250 60, 1474 128, 1474 268 V866"
          stroke="var(--mural-highlight)"
          stroke-width="1"
          stroke-opacity="0.28"
        />

        <!-- Apex Keystone Crest (穹顶拱心石雕) -->
        <polygon
          points="800,26 822,52 800,78 778,52"
          fill="var(--mural-accent)"
          fill-opacity="0.22"
          stroke="var(--mural-highlight)"
          stroke-width="1.2"
          stroke-opacity="0.55"
        />
        <polygon points="800,38 810,52 800,66 790,52" fill="var(--mural-highlight)" fill-opacity="0.45" />
      </g>

      <!-- 2. Left & Right Fluted Temple Stone Pillars (左右神殿浮雕石柱) -->
      <g filter="url(#stoneRelief)">
        <!-- Left Pillar -->
        <rect x="52" y="130" width="52" height="690" rx="4" fill="url(#pillarFill)" stroke="var(--mural-accent)" stroke-width="1.2" stroke-opacity="0.38" />
        <line x1="68" y1="154" x2="68" y2="796" stroke="var(--mural-highlight)" stroke-width="0.9" stroke-opacity="0.3" />
        <line x1="88" y1="154" x2="88" y2="796" stroke="var(--mural-shadow)" stroke-width="0.9" stroke-opacity="0.25" />
        <!-- Left Pillar Capital & Base -->
        <rect x="44" y="114" width="68" height="18" rx="3" fill="var(--mural-accent)" fill-opacity="0.22" stroke="var(--mural-accent)" stroke-width="1.2" stroke-opacity="0.45" />
        <rect x="44" y="818" width="68" height="22" rx="3" fill="var(--mural-accent)" fill-opacity="0.22" stroke="var(--mural-accent)" stroke-width="1.2" stroke-opacity="0.45" />

        <!-- Right Pillar -->
        <rect x="1496" y="130" width="52" height="690" rx="4" fill="url(#pillarFill)" stroke="var(--mural-accent)" stroke-width="1.2" stroke-opacity="0.38" />
        <line x1="1512" y1="154" x2="1512" y2="796" stroke="var(--mural-highlight)" stroke-width="0.9" stroke-opacity="0.3" />
        <line x1="1532" y1="154" x2="1532" y2="796" stroke="var(--mural-shadow)" stroke-width="0.9" stroke-opacity="0.25" />
        <!-- Right Pillar Capital & Base -->
        <rect x="1488" y="114" width="68" height="18" rx="3" fill="var(--mural-accent)" fill-opacity="0.22" stroke="var(--mural-accent)" stroke-width="1.2" stroke-opacity="0.45" />
        <rect x="1488" y="818" width="68" height="22" rx="3" fill="var(--mural-accent)" fill-opacity="0.22" stroke="var(--mural-accent)" stroke-width="1.2" stroke-opacity="0.45" />
      </g>

      <!-- 3. Left Arcane Hexagram Magic Circle (左上六芒星魔法阵浮雕，不遮挡按钮文字) -->
      <g class="bg-wheel-left" style="transform-origin: 210px 180px" opacity="0.48">
        <circle cx="210" cy="180" r="165" fill="url(#leftArcaneGlow)" />
        <circle cx="210" cy="180" r="146" stroke="var(--mural-accent)" stroke-width="1.4" stroke-dasharray="18 7 4 7" />
        <circle cx="210" cy="180" r="126" stroke="var(--mural-highlight)" stroke-width="0.9" opacity="0.65" />
        <polygon points="210,60 314,240 106,240" stroke="var(--mural-accent)" stroke-width="1.3" fill="var(--mural-accent)" fill-opacity="0.04" />
        <polygon points="210,300 314,120 106,120" stroke="var(--mural-accent)" stroke-width="1.3" fill="var(--mural-accent)" fill-opacity="0.04" />
        <circle cx="210" cy="180" r="54" stroke="var(--mural-accent)" stroke-width="1" stroke-dasharray="5 5" />
      </g>

      <!-- 4. Flowing Arcane Leylines & Mana Streams (魔法灵脉星轨) -->
      <g opacity="0.52">
        <path
          class="leyline-flow"
          d="M104 280 Q440 155 760 320 T1496 260"
          stroke="url(#leylineGrad)"
          stroke-width="1.4"
          stroke-dasharray="14 10"
        />
        <path
          class="leyline-flow-reverse"
          d="M104 615 Q480 710 820 550 T1496 635"
          stroke="url(#leylineGrad)"
          stroke-width="1.3"
          stroke-dasharray="10 12"
        />
      </g>

      <!-- 5. Elemental & Supernatural Relief Medallions Mounted on Pillars (柱廊异能元素浮雕徽章) -->
      <g stroke="var(--mural-accent)" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" filter="url(#stoneRelief)">
        <!-- Left Top: Lightning / Thunder Hex -->
        <g class="sigil-pulse" transform="translate(78, 320)">
          <polygon points="0,-22 19,-11 19,11 0,22 -19,11 -19,-11" fill="var(--mural-accent)" fill-opacity="0.16" />
          <polygon points="3,-12 -7,1 1,1 -3,12 8,-1 0,-1" fill="var(--mural-highlight)" fill-opacity="0.55" />
        </g>
        <!-- Left Bottom: Flame / Solar Crest -->
        <g class="sigil-pulse-alt" transform="translate(78, 620)">
          <circle cx="0" cy="0" r="21" fill="var(--mural-accent)" fill-opacity="0.14" stroke-dasharray="6 4" />
          <path d="M0 -13 C6 -5, 9 2, 6 9 C3 14, -3 14, -6 9 C-9 2, -4 -6, 0 -13 Z" fill="var(--mural-highlight)" fill-opacity="0.45" />
        </g>
        <!-- Right Top: Frost / Crystal Star -->
        <g class="sigil-pulse-alt" transform="translate(1522, 320)">
          <circle cx="0" cy="0" r="21" fill="var(--mural-accent)" fill-opacity="0.14" stroke-dasharray="6 4" />
          <line x1="0" y1="-13" x2="0" y2="13" />
          <line x1="-11" y1="-7" x2="11" y2="7" />
          <line x1="-11" y1="7" x2="11" y2="-7" />
          <polygon points="0,-5 5,0 0,5 -5,0" fill="var(--mural-highlight)" fill-opacity="0.6" />
        </g>
        <!-- Right Bottom: Void Crescent & Eye -->
        <g class="sigil-pulse" transform="translate(1522, 620)">
          <circle cx="0" cy="0" r="21" fill="var(--mural-accent)" fill-opacity="0.14" stroke-dasharray="8 4" />
          <path d="M5 -11 A11 11 0 1 0 5 11 A8 8 0 1 1 5 -11 Z" fill="var(--mural-highlight)" fill-opacity="0.5" />
        </g>
      </g>

      <!-- 6. Layered Sculpted Mountain Peaks, Temple Silhouettes & Cloud Reliefs (多层圣山殿宇浮雕) -->
      <g class="panorama-breathe" filter="url(#stoneRelief)">
        <!-- Distant Angular Mountain Ridges -->
        <path
          d="M34 866 L34 748 L155 688 L275 742 L410 662 L540 736 L685 676 L800 724 L925 668 L1070 738 L1215 654 L1365 734 L1495 682 L1566 730 L1566 866 Z"
          fill="url(#mountainFar)"
          stroke="var(--mural-accent)"
          stroke-width="1.2"
          stroke-opacity="0.34"
          stroke-linejoin="round"
        />
        <!-- Highlight Ridge Lines for Bas-Relief Depth -->
        <path
          d="M155 688 L215 738 M410 662 L475 732 M685 676 L740 724 M925 668 L995 734 M1215 654 L1285 730"
          stroke="var(--mural-highlight)"
          stroke-width="1.1"
          stroke-opacity="0.38"
        />
        <!-- Foreground Cloud-Sea & Terraced Stone Steps -->
        <path
          d="M34 866 L34 806 Q190 756 355 796 Q520 742 700 792 Q860 752 1040 796 Q1230 744 1405 796 Q1490 774 1566 804 L1566 866 Z"
          fill="url(#mountainNear)"
          stroke="var(--mural-highlight)"
          stroke-width="1.3"
          stroke-opacity="0.42"
        />
        <path
          d="M110 842 H1490"
          stroke="var(--mural-accent)"
          stroke-width="1.1"
          stroke-dasharray="60 14 12 14"
          stroke-opacity="0.45"
        />
      </g>

      <!-- 7. Drifting Arcane Motes & Rune Diamonds -->
      <g fill="var(--mural-highlight)">
        <polygon points="390,210 394,217 390,224 386,217" class="mote mote-1" />
        <polygon points="590,145 594,151 590,157 586,151" class="mote mote-2" />
        <polygon points="240,670 243,675 240,680 237,675" class="mote mote-3" />
        <polygon points="1340,180 1344,187 1340,194 1336,187" class="mote mote-2" />
        <polygon points="1390,650 1393,655 1390,660 1387,655" class="mote mote-1" />
        <circle cx="690" cy="645" r="2.2" class="mote mote-3" />
        <circle cx="960" cy="185" r="2.2" class="mote mote-1" />
      </g>
    </svg>

    <!-- Ambient radial aura -->
    <div class="mural-aura" aria-hidden="true" />

    <!-- Asymmetrical RPG Title Layout: Left Command Column + Right Unified Mural Emblem -->
    <div class="mural-stage">
      <!-- Left Column: Carved Title Plaque & Parallel Vertical Menu -->
      <div class="menu-column">
        <div class="title-plaque">
          <div class="plaque-kicker">
            <span class="kicker-line" aria-hidden="true" />
            <span>SOUL LAND · 武魂与异能纪元</span>
          </div>
          <h1 class="game-title">斗 罗 纪 元</h1>
          <p class="game-tagline">神殿星阵重燃，于魂环与奥术交织之地执掌宿命。</p>
          <div class="branch-badge">
            <Sparkles :size="12" :stroke-width="2" aria-hidden="true" />
            <span v-if="hasActiveGame">
              当前分支：{{ branchName }} · 第 {{ activeEpisode ?? 1 }} 卷 · 第 {{ activeTurn ?? 0 }} 轮
            </span>
            <span v-else>当前分支：{{ branchName }} · 第 1 卷 T0</span>
          </div>
        </div>

        <nav class="game-actions" aria-label="主菜单">
          <!-- 1. 有当前进度或有存档时：继续游戏放第一位 -->
          <button
            v-if="hasActiveGame || slotCount > 0"
            type="button"
            class="game-btn game-btn-primary"
            :disabled="streaming"
            @click="hasActiveGame ? emit('continue-game') : emit('open-slots')"
          >
            <span class="btn-corner tl" aria-hidden="true" />
            <span class="btn-corner tr" aria-hidden="true" />
            <span class="btn-corner bl" aria-hidden="true" />
            <span class="btn-corner br" aria-hidden="true" />
            <Play v-if="hasActiveGame" :size="15" :stroke-width="2.1" fill="currentColor" aria-hidden="true" />
            <FolderOpen v-else :size="16" :stroke-width="2" aria-hidden="true" />
            <span class="btn-label">继续游戏</span>
            <span v-if="!hasActiveGame && slotCount > 0" class="slot-count is-on-primary">{{ slotCount }}</span>
          </button>

          <!-- 2. 已有当前进度时，额外提供读取存档入口 -->
          <button
            v-if="hasActiveGame"
            type="button"
            class="game-btn game-btn-secondary"
            :disabled="streaming"
            @click="emit('open-slots')"
          >
            <FolderOpen :size="15" :stroke-width="1.9" aria-hidden="true" />
            <span class="btn-label">读取存档</span>
            <span v-if="slotCount > 0" class="slot-count">{{ slotCount }}</span>
          </button>

          <!-- 3. 开始新游戏 -->
          <button
            type="button"
            class="game-btn"
            :class="!hasActiveGame && slotCount === 0 ? 'game-btn-primary' : 'game-btn-secondary'"
            :disabled="streaming"
            @click="emit('start-game')"
          >
            <template v-if="!hasActiveGame && slotCount === 0">
              <span class="btn-corner tl" aria-hidden="true" />
              <span class="btn-corner tr" aria-hidden="true" />
              <span class="btn-corner bl" aria-hidden="true" />
              <span class="btn-corner br" aria-hidden="true" />
            </template>
            <Play :size="15" :stroke-width="2.1" fill="currentColor" aria-hidden="true" />
            <span class="btn-label">{{ streaming ? '正在开启…' : '开始新游戏' }}</span>
          </button>

          <!-- 4. 无进度且无存档时保留读取存档入口 -->
          <button
            v-if="!hasActiveGame && slotCount === 0"
            type="button"
            class="game-btn game-btn-secondary"
            :disabled="streaming"
            @click="emit('open-slots')"
          >
            <FolderOpen :size="15" :stroke-width="1.9" aria-hidden="true" />
            <span class="btn-label">读取存档</span>
          </button>

          <button
            type="button"
            class="game-btn game-btn-secondary"
            @click="emit('open-settings')"
          >
            <Settings :size="15" :stroke-width="1.9" aria-hidden="true" />
            <span class="btn-label">游戏设置</span>
          </button>
        </nav>
      </div>

      <!-- Right Column: Unified Concentric Octagram + Seraph Trident Bas-Relief -->
      <div class="mural-frame">
        <svg
          class="mural-svg"
          viewBox="0 0 680 620"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          aria-hidden="true"
        >
          <defs>
            <linearGradient id="muralGoldGrad" x1="100" y1="40" x2="580" y2="580" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stop-color="var(--mural-highlight)" />
              <stop offset="48%" stop-color="var(--mural-accent)" />
              <stop offset="100%" stop-color="var(--mural-deep)" />
            </linearGradient>

            <linearGradient id="muralWingGrad" x1="340" y1="150" x2="340" y2="410" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stop-color="var(--mural-highlight)" stop-opacity="0.94" />
              <stop offset="55%" stop-color="var(--mural-accent)" stop-opacity="0.72" />
              <stop offset="100%" stop-color="var(--mural-deep)" stop-opacity="0.34" />
            </linearGradient>

            <radialGradient id="muralCoreGlow" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stop-color="var(--mural-highlight)" stop-opacity="0.52" />
              <stop offset="45%" stop-color="var(--mural-accent)" stop-opacity="0.18" />
              <stop offset="100%" stop-color="var(--mural-accent)" stop-opacity="0" />
            </radialGradient>

            <radialGradient id="muralCrystalGrad" cx="42%" cy="35%" r="65%">
              <stop offset="0%" stop-color="var(--mural-highlight)" />
              <stop offset="55%" stop-color="var(--mural-accent)" />
              <stop offset="100%" stop-color="var(--mural-deep)" />
            </radialGradient>

            <filter id="reliefShadow" x="-10%" y="-10%" width="120%" height="120%">
              <feDropShadow dx="1" dy="4" stdDeviation="3.5" flood-color="var(--mural-shadow)" flood-opacity="0.38" />
            </filter>
          </defs>

          <!-- Unified Sacred Aura -->
          <circle cx="340" cy="300" r="280" fill="url(#muralCoreGlow)" />

          <!-- Outer Concentric Octagram Magic & Soul-Ring Astrolabe -->
          <g class="ring-spin-slow" style="transform-origin: 340px 300px">
            <circle cx="340" cy="300" r="276" stroke="var(--mural-accent)" stroke-width="1.3" stroke-dasharray="20 8 4 8" opacity="0.62" />
            <circle cx="340" cy="300" r="256" stroke="var(--mural-highlight)" stroke-width="0.9" opacity="0.42" />
            <!-- Octagram Magic Squares -->
            <rect x="160" y="120" width="360" height="360" stroke="var(--mural-accent)" stroke-width="1.1" opacity="0.36" />
            <rect x="160" y="120" width="360" height="360" transform="rotate(45 340 300)" stroke="var(--mural-accent)" stroke-width="1.1" opacity="0.36" />
            <g v-for="i in 24" :key="`tick-${i}`" :transform="`rotate(${(i - 1) * 15} 340 300)`">
              <line
                x1="340"
                y1="26"
                x2="340"
                :y2="i % 3 === 1 ? 42 : 34"
                stroke="var(--mural-accent)"
                :stroke-width="i % 3 === 1 ? 1.8 : 1"
                :opacity="i % 3 === 1 ? 0.85 : 0.45"
              />
            </g>
          </g>

          <!-- Middle Counter-Rotating Hexagram Soul Ring -->
          <g class="ring-spin-reverse" style="transform-origin: 340px 300px">
            <circle cx="340" cy="300" r="204" stroke="url(#muralGoldGrad)" stroke-width="1.7" stroke-dasharray="42 12 10 12" opacity="0.78" />
            <polygon points="340,104 510,398 170,398" stroke="var(--mural-highlight)" stroke-width="1" opacity="0.38" />
            <polygon points="340,496 510,202 170,202" stroke="var(--mural-highlight)" stroke-width="1" opacity="0.38" />
            <g v-for="i in 8" :key="`node-${i}`" :transform="`rotate(${(i - 1) * 45} 340 300)`">
              <polygon points="340,90 345,97 340,104 335,97" fill="var(--mural-highlight)" opacity="0.9" />
            </g>
          </g>

          <!-- Inner Soul Rings -->
          <circle cx="340" cy="300" r="146" stroke="var(--mural-accent)" stroke-width="1.3" opacity="0.62" />
          <circle cx="340" cy="300" r="108" stroke="var(--mural-highlight)" stroke-width="1" stroke-dasharray="5 5" opacity="0.52" />

          <!-- Radial Sunburst Rays -->
          <g opacity="0.42">
            <line
              v-for="i in 16"
              :key="`ray-${i}`"
              :transform="`rotate(${(i - 1) * 22.5} 340 300)`"
              x1="340"
              y1="130"
              x2="340"
              y2="174"
              stroke="var(--mural-highlight)"
              stroke-width="1.25"
              stroke-linecap="round"
            />
          </g>

          <!-- Heroic Carved Seraph / Phoenix Wings Relief -->
          <g filter="url(#reliefShadow)">
            <path
              d="M318 306 C262 286, 182 230, 88 172 C120 220, 166 256, 240 288 C184 278, 128 254, 62 226 C100 268, 164 296, 252 312 C196 314, 140 306, 90 292 C138 326, 210 340, 304 330 Z"
              fill="url(#muralWingGrad)"
              stroke="url(#muralGoldGrad)"
              stroke-width="1.6"
              stroke-linejoin="round"
            />
            <path
              d="M306 328 C244 340, 190 362, 144 392 C196 380, 250 362, 312 342"
              fill="var(--mural-accent)"
              fill-opacity="0.28"
              stroke="var(--mural-accent)"
              stroke-width="1.25"
              stroke-linejoin="round"
            />
            <path
              d="M362 306 C418 286, 498 230, 592 172 C560 220, 514 256, 440 288 C496 278, 552 254, 618 226 C580 268, 516 296, 428 312 C484 314, 540 306, 590 292 C542 326, 470 340, 376 330 Z"
              fill="url(#muralWingGrad)"
              stroke="url(#muralGoldGrad)"
              stroke-width="1.6"
              stroke-linejoin="round"
            />
            <path
              d="M374 328 C436 340, 490 362, 536 392 C484 380, 430 362, 368 342"
              fill="var(--mural-accent)"
              fill-opacity="0.28"
              stroke="var(--mural-accent)"
              stroke-width="1.25"
              stroke-linejoin="round"
            />
          </g>

          <!-- Central Divine Trident-Halberd & Awakening Spirit Core -->
          <g filter="url(#reliefShadow)">
            <line x1="340" y1="84" x2="340" y2="504" stroke="url(#muralGoldGrad)" stroke-width="3.6" stroke-linecap="round" />
            <path d="M340 72 L350 108 L340 124 L330 108 Z" fill="url(#muralCrystalGrad)" stroke="var(--mural-highlight)" stroke-width="1.1" />
            <path
              d="M308 140 C304 114, 312 94, 322 88 C320 108, 322 124, 340 136 C358 124, 360 108, 358 88 C368 94, 376 114, 372 140 C358 148, 352 154, 340 160 C328 154, 322 148, 308 140 Z"
              fill="var(--mural-accent)"
              fill-opacity="0.4"
              stroke="url(#muralGoldGrad)"
              stroke-width="1.6"
              stroke-linejoin="round"
            />
            <path
              d="M292 206 Q316 194 340 206 Q364 194 388 206 Q364 218 340 212 Q316 218 292 206 Z"
              fill="var(--mural-accent)"
              fill-opacity="0.56"
              stroke="var(--mural-highlight)"
              stroke-width="1.2"
            />

            <!-- Central Faceted Spirit Crystal -->
            <g class="crystal-pulse">
              <polygon points="340,250 374,300 340,350 306,300" fill="url(#muralCrystalGrad)" stroke="var(--mural-highlight)" stroke-width="1.7" />
              <polygon points="340,264 360,300 340,336 320,300" fill="var(--mural-highlight)" fill-opacity="0.32" stroke="var(--mural-highlight)" stroke-width="0.95" />
              <line x1="340" y1="250" x2="340" y2="350" stroke="var(--mural-highlight)" stroke-width="1" opacity="0.75" />
              <line x1="306" y1="300" x2="374" y2="300" stroke="var(--mural-highlight)" stroke-width="1" opacity="0.75" />
            </g>

            <!-- Lower Pommel Crystal -->
            <polygon points="340,480 350,500 340,518 330,500" fill="url(#muralCrystalGrad)" stroke="var(--mural-highlight)" stroke-width="1.2" />
          </g>
        </svg>
      </div>
    </div>
  </section>
</template>

<style scoped>
.start-screen {
  --mural-accent: #9c5916;
  --mural-highlight: #d89b44;
  --mural-deep: #6b3b0c;
  --mural-shadow: #2b1a08;

  position: relative;
  flex: 1;
  min-height: 0;
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 28px clamp(32px, 6vw, 96px);
  overflow: hidden;
}

:root[data-theme='dark'] .start-screen {
  --mural-accent: #d4a84f;
  --mural-highlight: #f5d88e;
  --mural-deep: #85621e;
  --mural-shadow: #000000;
}

.bg-mural-svg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  z-index: 0;
}

.mural-aura {
  position: absolute;
  right: 10%;
  width: min(640px, 65vw);
  height: min(640px, 75vh);
  border-radius: 50%;
  background: radial-gradient(circle, var(--ios-accent-soft) 0%, transparent 68%);
  filter: blur(36px);
  pointer-events: none;
  z-index: 0;
}

/* Asymmetrical Two-Column Stage */
.mural-stage {
  position: relative;
  z-index: 1;
  width: 100%;
  max-width: 1200px;
  display: grid;
  grid-template-columns: minmax(290px, 420px) minmax(360px, 1fr);
  align-items: center;
  gap: clamp(24px, 5vw, 68px);
}

.menu-column {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 26px;
}

.title-plaque {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 10px;
  text-align: left;
  padding-left: 18px;
  border-left: 3px solid var(--ios-accent);
}

.plaque-kicker {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 11.5px;
  font-weight: 700;
  letter-spacing: 0.22em;
  color: var(--ios-accent);
  text-transform: uppercase;
}

.kicker-line {
  width: 24px;
  height: 1px;
  background: var(--ios-accent);
}

.game-title {
  margin: 0;
  font-family: var(--font-serif);
  font-size: clamp(34px, 4.4vw, 52px);
  font-weight: 800;
  letter-spacing: 0.22em;
  line-height: 1.15;
  color: var(--ios-label-primary);
  text-shadow:
    0 1px 0 rgba(255, 255, 255, 0.5),
    0 6px 22px var(--ios-accent-soft);
}

:root[data-theme='dark'] .game-title {
  background: linear-gradient(180deg, #fff3cf 0%, #d4a84f 72%, #9b7328 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  text-shadow: none;
  filter: drop-shadow(0 3px 16px rgba(212, 168, 79, 0.3));
}

.game-tagline {
  margin: 0;
  font-size: 13.5px;
  line-height: 1.6;
  color: var(--ios-label-secondary);
  max-width: 340px;
}

.branch-badge {
  margin-top: 2px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 12px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 500;
  color: var(--ios-label-secondary);
  background: var(--ios-surface);
  border: 1px solid var(--ios-separator-strong);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
}

.game-actions {
  width: 264px;
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 10px;
}

.game-btn {
  position: relative;
  width: 100%;
  height: 46px;
  padding: 0 20px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  font-family: var(--font-serif);
  font-weight: 700;
  letter-spacing: 0.14em;
  cursor: pointer;
  border-radius: 10px;
  transition:
    transform var(--transition-fast),
    box-shadow var(--transition-normal),
    border-color var(--transition-fast),
    filter var(--transition-fast);
}

.game-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.game-btn:not(:disabled):active {
  transform: translateY(1px) scale(0.99);
}

.game-btn-primary {
  font-size: 15.5px;
  color: #fffaf0;
  border: 1px solid rgba(255, 228, 168, 0.65);
  background: linear-gradient(180deg, #b86c1b 0%, #94510e 58%, #773f08 100%);
  box-shadow:
    inset 0 1px 0 rgba(255, 240, 200, 0.45),
    inset 0 -2px 0 rgba(48, 22, 4, 0.35),
    0 8px 22px rgba(148, 81, 14, 0.32);
  overflow: hidden;
}

:root[data-theme='dark'] .game-btn-primary {
  color: #161108;
  border-color: rgba(255, 232, 168, 0.78);
  background: linear-gradient(180deg, #ecc56d 0%, #d4a84f 58%, #a97f2d 100%);
  box-shadow:
    inset 0 1px 0 rgba(255, 248, 220, 0.65),
    inset 0 -2px 0 rgba(68, 46, 8, 0.45),
    0 8px 28px rgba(212, 168, 79, 0.3);
}

.game-btn-primary::after {
  content: '';
  position: absolute;
  top: 0;
  left: -120%;
  width: 60%;
  height: 100%;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.28), transparent);
  transform: skewX(-20deg);
  transition: left 0.55s ease;
  pointer-events: none;
}

.game-btn-primary:not(:disabled):hover {
  transform: translateY(-1px);
  filter: brightness(1.06);
  box-shadow:
    inset 0 1px 0 rgba(255, 240, 200, 0.55),
    0 12px 28px rgba(166, 94, 20, 0.38);
}

.game-btn-primary:not(:disabled):hover::after {
  left: 150%;
}

.btn-corner {
  position: absolute;
  width: 6px;
  height: 6px;
  border-color: rgba(255, 242, 204, 0.7);
  border-style: solid;
  pointer-events: none;
}

.btn-corner.tl { top: 4px; left: 4px; border-width: 1.5px 0 0 1.5px; }
.btn-corner.tr { top: 4px; right: 4px; border-width: 1.5px 1.5px 0 0; }
.btn-corner.bl { bottom: 4px; left: 4px; border-width: 0 0 1.5px 1.5px; }
.btn-corner.br { bottom: 4px; right: 4px; border-width: 0 1.5px 1.5px 0; }

.game-btn-secondary {
  font-size: 14.5px;
  color: var(--ios-label-primary);
  background: var(--ios-surface);
  border: 1px solid var(--ios-separator-strong);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.4),
    0 4px 12px rgba(36, 26, 14, 0.08);
}

:root[data-theme='dark'] .game-btn-secondary {
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.06),
    0 4px 14px rgba(0, 0, 0, 0.32);
}

.game-btn-secondary:not(:disabled):hover {
  border-color: var(--ios-accent);
  color: var(--ios-accent);
  transform: translateY(-1px);
  box-shadow: 0 6px 16px var(--ios-accent-soft);
}

.slot-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 20px;
  padding: 0 6px;
  border-radius: 999px;
  font-family: var(--font-sans);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0;
  background: var(--ios-accent-soft);
  color: var(--ios-accent);
}

.slot-count.is-on-primary {
  background: rgba(255, 250, 240, 0.22);
  color: #fffaf0;
  border: 1px solid rgba(255, 240, 200, 0.35);
}

:root[data-theme='dark'] .slot-count.is-on-primary {
  background: rgba(22, 17, 8, 0.22);
  color: #161108;
  border-color: rgba(22, 17, 8, 0.25);
}

.mural-frame {
  display: flex;
  align-items: center;
  justify-content: center;
}

.mural-svg {
  width: 100%;
  max-width: 660px;
  max-height: 78vh;
  height: auto;
  display: block;
  filter: drop-shadow(0 18px 40px rgba(36, 24, 10, 0.16));
  user-select: none;
}

:root[data-theme='dark'] .mural-svg {
  filter: drop-shadow(0 22px 52px rgba(0, 0, 0, 0.6));
}

/* Animations */
.ring-spin-slow { animation: muralSpin 72s linear infinite; }
.ring-spin-reverse { animation: muralSpinReverse 54s linear infinite; }
.crystal-pulse { animation: crystalBreath 4.2s ease-in-out infinite; }
.bg-wheel-left { animation: muralSpin 115s linear infinite; }
.panorama-breathe { animation: panoramaGlow 6s ease-in-out infinite; }
.leyline-flow { animation: leylineDash 18s linear infinite; }
.leyline-flow-reverse { animation: leylineDashReverse 22s linear infinite; }
.sigil-pulse { animation: sigilBreath 4.8s ease-in-out infinite; }
.sigil-pulse-alt { animation: sigilBreath 5.6s ease-in-out 1.2s infinite; }
.mote { opacity: 0; }
.mote-1 { animation: floatMote 5.5s ease-in-out infinite; }
.mote-2 { animation: floatMote 7s ease-in-out 1.4s infinite; }
.mote-3 { animation: floatMote 6.2s ease-in-out 2.8s infinite; }

@keyframes muralSpin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
@keyframes muralSpinReverse {
  from { transform: rotate(360deg); }
  to { transform: rotate(0deg); }
}
@keyframes crystalBreath {
  0%, 100% { opacity: 0.92; }
  50% { opacity: 1; filter: drop-shadow(0 0 10px var(--mural-highlight)); }
}
@keyframes panoramaGlow {
  0%, 100% { opacity: 0.88; }
  50% { opacity: 1; }
}
@keyframes leylineDash {
  from { stroke-dashoffset: 0; }
  to { stroke-dashoffset: -240; }
}
@keyframes leylineDashReverse {
  from { stroke-dashoffset: 0; }
  to { stroke-dashoffset: 220; }
}
@keyframes sigilBreath {
  0%, 100% { opacity: 0.45; }
  50% { opacity: 0.85; }
}
@keyframes floatMote {
  0% { transform: translateY(14px) scale(0.75); opacity: 0; }
  35% { opacity: 0.7; }
  70% { opacity: 0.5; }
  100% { transform: translateY(-28px) scale(1.1); opacity: 0; }
}

@media (prefers-reduced-motion: reduce) {
  .ring-spin-slow,
  .ring-spin-reverse,
  .crystal-pulse,
  .bg-wheel-left,
  .panorama-breathe,
  .leyline-flow,
  .leyline-flow-reverse,
  .sigil-pulse,
  .sigil-pulse-alt,
  .mote {
    animation: none;
  }
}

@media (max-width: 860px) {
  .start-screen {
    overflow-y: auto;
    padding: 24px 16px;
  }
  .mural-stage {
    grid-template-columns: 1fr;
    justify-items: center;
    gap: 24px;
  }
  .menu-column {
    align-items: center;
    order: 2;
  }
  .title-plaque {
    align-items: center;
    text-align: center;
    padding-left: 0;
    border-left: none;
  }
  .mural-frame {
    order: 1;
  }
  .mural-svg {
    max-height: 300px;
  }
}
</style>
