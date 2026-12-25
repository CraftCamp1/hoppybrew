<script setup lang="ts">
/**
 * One style of the chart. A click anywhere on the row opens the style; its
 * name is a real link, for the keyboard and for "open in a new tab". The arrow
 * opens the details under the row, which is where a finger finds what a mouse
 * gets by pointing: the ranges in numbers and the recipes by name.
 */
import { Button } from '@/components/ui/button'
import { formatStyleColourRange } from '@/composables/beerStyleColour'
import type { ChartScale, StyleChartRowData } from '@/composables/styleChart'
import { beverageHasFigure } from '@/lib/beverageTypes'
import StyleChartTrack from './StyleChartTrack.vue'
import StyleRecipeList from './StyleRecipeList.vue'
import { CHART_COLUMNS } from './chartColumns'
import { tx } from '@/lib/translate'

const props = defineProps<{
  row: StyleChartRowData
  scales: { abv: ChartScale; ibu: ChartScale }
  colorUnit: string
  /** The guideline, for the details. */
  source: string
}>()
const emit = defineEmits<{ open: [id: number] }>()

const expanded = ref(false)
const detailsId = computed(() => `style-chart-details-${props.row.style.id}`)
const hasIbu = computed(() => beverageHasFigure(props.row.style.beverage_type, 'ibu'))

const facts = computed(() => {
  const list = [{ label: tx('Alcohol'), value: props.row.abv ? `${props.row.abv.text} %` : tx('no range given') }]
  if (hasIbu.value) list.push({ label: tx('Bitterness'), value: props.row.ibu ? tx('{0} IBU', [props.row.ibu.text]) : tx('no range given') })
  if (beverageHasFigure(props.row.style.beverage_type, 'colour')) {
    const colour = formatStyleColourRange(props.row.style, props.colorUnit)
    list.push({ label: tx('Colour'), value: colour === 'N/A' ? tx('no range given') : colour })
  }
  return [...list, { label: tx('Guideline'), value: props.source }]
})

/** A click on a link or a button inside the row is that link's or button's. */
function openStyle(event: MouseEvent) {
  if (!(event.target as Element).closest('a, button')) emit('open', props.row.style.id)
}
</script>

<template>
  <li class="border-b last:border-b-0" data-testid="style-chart-row">
    <div :class="CHART_COLUMNS" class="cursor-pointer py-1 hover:bg-muted/50" @click="openStyle">
      <NuxtLink
        :to="`/beer-styles/${row.style.id}`"
        class="col-span-2 flex min-h-9 items-center break-words pr-10 text-sm font-medium leading-tight hover:underline md:col-span-1 md:pr-0"
      >
        {{ row.style.name }}
      </NuxtLink>
      <StyleChartTrack figure="abv" :range="row.abv" :scale="scales.abv" :colour="row.colour" :recipes="row.recipes" />
      <StyleChartTrack v-if="hasIbu" figure="ibu" :range="row.ibu" :scale="scales.ibu" :colour="row.colour" :recipes="row.recipes" />
      <span v-else></span>
      <Button
        type="button"
        variant="ghost"
        size="icon"
        class="absolute right-2 top-1 h-9 w-9 md:static"
        :aria-expanded="expanded"
        :aria-controls="detailsId"
        :aria-label="`Details of ${row.style.name}`"
        data-testid="style-chart-details-toggle"
        @click="expanded = !expanded"
      >
        <Icon name="lucide:chevron-down" class="h-4 w-4 transition-transform" :class="{ 'rotate-180': expanded }" aria-hidden="true" />
      </Button>
    </div>
    <div v-if="expanded" :id="detailsId" class="space-y-2 px-3 pb-3 pt-1" data-testid="style-chart-details">
      <dl class="flex flex-wrap gap-x-6 gap-y-1 text-sm">
        <div v-for="fact in facts" :key="fact.label" class="flex gap-1.5">
          <dt class="text-muted-foreground">{{ fact.label }}</dt>
          <dd class="tabular-nums">{{ fact.value }}</dd>
        </div>
      </dl>
      <StyleRecipeList v-if="row.recipes.length > 0" :recipes="row.recipes" detailed />
      <p v-else class="text-sm text-muted-foreground">No recipes for this style.</p>
    </div>
  </li>
</template>
