<script setup lang="ts">
/** A column's title and scale, in a family's heading. */
import type { ChartScale } from '@/composables/styleChart'
import { CHART_CELL, CHART_VALUE } from './chartColumns'

defineProps<{ title: string; scale: ChartScale }>()

/** The first and last number stay inside the scale's ends. */
const shift = (index: number, count: number) => (index === 0 ? 'none' : index === count - 1 ? 'translateX(-100%)' : 'translateX(-50%)')
</script>

<template>
  <div :class="CHART_CELL">
    <div class="min-w-0 flex-1 text-[11px] leading-4 text-muted-foreground">
      <p class="truncate font-medium">{{ title }}</p>
      <div class="relative h-4 tabular-nums" aria-hidden="true">
        <span
          v-for="(tick, i) in scale.ticks"
          :key="tick"
          class="absolute"
          :style="{ left: `${(tick / scale.max) * 100}%`, transform: shift(i, scale.ticks.length) }"
          >{{ tick }}</span
        >
      </div>
    </div>
    <span :class="CHART_VALUE" aria-hidden="true"></span>
  </div>
</template>
