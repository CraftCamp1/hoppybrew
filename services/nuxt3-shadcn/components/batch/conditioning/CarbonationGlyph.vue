<script setup lang="ts">
/**
 * The keg (or bottle) of the carbonation "battery": an outline that fills
 * from the bottom as the beer takes up CO2. The filling is the carbonation
 * as a share of the target, not how much beer is in the keg.
 *
 * Drawn once per keg when the packaging record lists its kegs, so the shape
 * lives here and `CarbonationBattery` only says how full each one is.
 */
import { computed, useId } from 'vue'
import { tx } from '@/lib/translate'

const props = defineProps<{
  /** The estimate as a share of the target, 0 to 1. */
  fill: number
  /** A bottle; a keg otherwise. */
  bottles?: boolean
  /** What a screen reader is told instead of "N % of the target". */
  label?: string
}>()

const uid = useId()
// The glyph's inside is 22 units tall, from y = 4 down to y = 26.
const INSIDE = { top: 4, height: 22 }
const level = computed(() => INSIDE.height * Math.max(0, Math.min(1, props.fill)))
</script>

<template>
  <svg
    class="h-7 w-5 shrink-0"
    viewBox="0 0 20 30"
    role="img"
    :aria-label="label ?? tx('{0} % of the target', [Math.round(fill * 100)])"
    data-testid="carbonation-glyph"
    :data-fill="fill.toFixed(2)"
  >
    <defs>
      <clipPath :id="`${uid}-inside`">
        <!-- A bottle: neck, shoulders, body. A keg: a barrel. -->
        <path
          v-if="bottles"
          d="M8 4 h4 v6 c0 2 3 3 3 6 v8 a2 2 0 0 1 -2 2 h-6 a2 2 0 0 1 -2 -2 v-8 c0 -3 3 -4 3 -6 z"
        />
        <rect v-else x="3" y="4" width="14" height="22" rx="3" />
      </clipPath>
    </defs>
    <!-- The level, clipped to the inside: it rises from the bottom. -->
    <rect
      x="0"
      :y="INSIDE.top + INSIDE.height - level"
      width="20"
      :height="level"
      fill="currentColor"
      fill-opacity="0.55"
      :clip-path="`url(#${uid}-inside)`"
      data-testid="carbonation-level"
    />
    <!-- The outline, and what makes it a bottle or a keg. -->
    <template v-if="bottles">
      <path
        d="M8 4 h4 v6 c0 2 3 3 3 6 v8 a2 2 0 0 1 -2 2 h-6 a2 2 0 0 1 -2 -2 v-8 c0 -3 3 -4 3 -6 z"
        fill="none"
        stroke="currentColor"
        stroke-width="1.5"
        stroke-linejoin="round"
      />
      <rect x="7.25" y="1.5" width="5.5" height="2.5" rx="0.75" fill="currentColor" />
    </template>
    <template v-else>
      <rect x="3" y="4" width="14" height="22" rx="3" fill="none" stroke="currentColor" stroke-width="1.5" />
      <path d="M3 10.5 h14 M3 19.5 h14" stroke="currentColor" stroke-width="1" stroke-opacity="0.6" />
      <path d="M7 4 v-2 h6 v2" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" />
    </template>
  </svg>
</template>
