<script setup lang="ts">
/**
 * The carbonation "battery" in the conditioning page's header: a small keg
 * (or bottle) that fills from the bottom as the beer takes up CO2, with the
 * estimate beside it -- "≈ 1.6 of 2.5 vol · 64 % · ready ~29 Dec".
 *
 * Nothing measures the CO2 in a keg, so this is an estimate and says so: "≈"
 * before the amount, "~" before the date, and what it is made from in a
 * popover that opens while the glyph is hovered or after a tap (a phone has
 * no hover). Out of the flow, like the fermentation strip's step notes, so
 * opening it moves nothing.
 *
 * When the conditions will not bring the beer to its target (the regulator
 * is set too low, the bottles are too cold), there is no date: the line says
 * where it settles instead, in amber.
 */
import { computed, ref, useId } from 'vue'
import type { CarbonationEstimate } from '@/composables/fermentationSeries/conditioning'
import {
  carbonationBasis,
  carbonationFill,
  carbonationHeadline,
  type EstimateFormat,
} from '@/lib/carbonationEstimate'
import { useBeverageNoun } from '@/composables/useBeverageNoun'

const props = defineProps<{
  estimate: CarbonationEstimate
  /** How a date, a temperature and a pressure are written on this page. */
  format: EstimateFormat
}>()

const uid = useId()
const bottles = computed(() => props.estimate.method === 'bottles')
const fill = computed(() => carbonationFill(props.estimate))
const headline = computed(() => carbonationHeadline(props.estimate, props.format))
const { noun } = useBeverageNoun()
const basis = computed(() => carbonationBasis(props.estimate, props.format, noun.value))

// The glyph's inside is 22 units tall, from y = 4 down to y = 26.
const INSIDE = { top: 4, height: 22 }
const level = computed(() => INSIDE.height * fill.value)

const pinned = ref(false)
const hovering = ref(false)
const open = computed(() => pinned.value || hovering.value)

const toneClass = computed(() => {
  switch (headline.value?.tone) {
    case 'ready':
      return 'text-emerald-700 dark:text-emerald-400'
    case 'warn':
      return 'text-amber-700 dark:text-amber-400'
    default:
      return 'text-teal-700 dark:text-teal-400'
  }
})
</script>

<template>
  <span
    v-if="headline"
    class="relative inline-flex flex-wrap items-center gap-x-1.5"
    data-testid="carbonation-battery"
    :data-outcome="estimate.outcome"
  >
    <button
      type="button"
      class="inline-flex items-center gap-1.5 rounded-md px-1 py-0.5 text-left hover:bg-muted/60 pointer-coarse:min-h-10"
      :aria-expanded="open"
      :aria-describedby="`${uid}-basis`"
      aria-label="Estimated carbonation: what it is based on"
      data-testid="carbonation-battery-button"
      @click="pinned = !pinned"
      @mouseenter="hovering = true"
      @mouseleave="hovering = false"
    >
      <svg
        class="h-7 w-5 shrink-0"
        :class="toneClass"
        viewBox="0 0 20 30"
        role="img"
        :aria-label="`${Math.round(fill * 100)} % of the target`"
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
      <!-- One piece: on a phone the outlook wraps under it, not the "%". -->
      <span class="whitespace-nowrap tabular-nums">
        <span class="font-medium" data-testid="carbonation-amount">{{ headline.amount }}</span>
        <template v-if="headline.percent">
          <span class="text-muted-foreground"> · {{ headline.percent }}</span>
        </template>
      </span>
    </button>
    <span
      :class="headline.tone === 'warn' ? 'text-amber-700 dark:text-amber-400' : 'text-muted-foreground'"
      data-testid="carbonation-outlook"
    >{{ headline.outlook }}</span>
    <span class="text-xs text-muted-foreground">(estimate)</span>
    <!-- Out of the flow: opening it moves nothing. Pointer events off, so it
         never steals the hover from the chart under it. -->
    <span
      v-if="open"
      :id="`${uid}-basis`"
      role="tooltip"
      class="pointer-events-none absolute right-0 top-full z-30 mt-1 w-max max-w-[min(26rem,85vw)] space-y-1 rounded-md border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md sm:left-0 sm:right-auto"
      data-testid="carbonation-basis"
    >
      <span class="block font-medium">Estimated carbonation</span>
      <span v-for="line in basis" :key="line" class="block">{{ line }}</span>
    </span>
  </span>
</template>
