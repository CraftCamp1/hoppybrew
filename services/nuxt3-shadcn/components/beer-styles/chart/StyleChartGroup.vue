<script setup lang="ts">
/**
 * One family of the chart. Its heading carries the scales and stays at the top
 * of the screen while its rows scroll by, so the numbers are always in view.
 * Styles the guideline gives no numbers for are named at the end, because a
 * row with nothing in it would look like a fault.
 */
import type { ChartScale, ListedStyle, StyleChartGroupData } from '@/composables/styleChart'
import { beverageHasFigure } from '@/lib/beverageTypes'
import StyleChartRow from './StyleChartRow.vue'
import StyleChartScale from './StyleChartScale.vue'
import StyleFamilyGlass from './StyleFamilyGlass.vue'
import { CHART_COLUMNS } from './chartColumns'

const props = defineProps<{
  group: StyleChartGroupData
  scales: { abv: ChartScale; ibu: ChartScale }
  colorUnit: string
  sourceName: (style: ListedStyle) => string
}>()
const emit = defineEmits<{ open: [id: number] }>()

const headingId = computed(() => `style-family-${props.group.family.key}`)
const hasIbu = computed(() => props.group.rows.some((row) => beverageHasFigure(row.style.beverage_type, 'ibu')))
</script>

<template>
  <section class="rounded-lg border bg-card text-card-foreground" :aria-labelledby="headingId" data-testid="style-chart-group">
    <div
      :class="CHART_COLUMNS"
      class="sticky top-12 z-10 rounded-t-lg border-b bg-card py-1.5 lg:top-0 [@media(max-height:500px)]:static"
    >
      <div class="col-span-2 flex items-center gap-2 md:col-span-1">
        <StyleFamilyGlass :family="group.family" :colour="group.glassColour" />
        <h2 :id="headingId" class="text-sm font-semibold leading-tight">{{ group.family.label }}</h2>
      </div>
      <template v-if="group.rows.length > 0">
        <StyleChartScale title="Alcohol (%)" :scale="scales.abv" />
        <StyleChartScale v-if="hasIbu" title="Bitterness (IBU)" :scale="scales.ibu" />
        <p v-else class="text-[11px] text-muted-foreground" data-testid="no-ibu">Cider has no IBU</p>
      </template>
    </div>
    <ul>
      <StyleChartRow
        v-for="row in group.rows"
        :key="row.style.id"
        :row="row"
        :scales="scales"
        :color-unit="colorUnit"
        :source="sourceName(row.style)"
        @open="emit('open', $event)"
      />
    </ul>
    <p v-if="group.withoutNumbers.length > 0" class="px-3 py-2 text-sm text-muted-foreground" data-testid="styles-without-numbers">
      No numbers given:
      <template v-for="(style, i) in group.withoutNumbers" :key="style.id">
        <NuxtLink :to="`/beer-styles/${style.id}`" class="text-foreground hover:underline">{{ style.name }}</NuxtLink
        >{{ i < group.withoutNumbers.length - 1 ? ', ' : '' }}
      </template>
    </p>
  </section>
</template>
