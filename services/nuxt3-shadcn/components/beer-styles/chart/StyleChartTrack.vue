<script setup lang="ts">
/**
 * One figure of one style: the bar of its range, the recipes on top, and the
 * range in words.
 *
 * The bar has an outline in the text colour because its own colour is the
 * beer's: a pale lager is nearly white and a stout nearly black, and each
 * would vanish in one of the two themes. A range without an upper end fades
 * out instead of stopping at a number nobody gave.
 *
 * The marks are links for the mouse and the finger. They are out of the tab
 * order and hidden from screen readers: a style can have twenty, twice, and
 * the row's details list the same recipes once, by name.
 */
import { chartMarkers, onScale, recipeFigures, type ChartScale, type StyleRange, type StyleRecipe } from '@/composables/styleChart'
import StyleChartMark from './StyleChartMark.vue'
import { CHART_CELL, CHART_VALUE, scaleLines } from './chartColumns'
import { tx } from '@/lib/translate'

const props = defineProps<{
  figure: 'abv' | 'ibu'
  range: StyleRange | null
  scale: ChartScale
  /** The beer's colour, or null for a style with no single colour. */
  colour: string | null
  recipes: StyleRecipe[]
}>()

const name = computed(() => (props.figure === 'abv' ? tx('Alcohol') : tx('Bitterness')))
const unit = computed(() => (props.figure === 'abv' ? '%' : 'IBU'))
const rangeText = computed(() => (props.range ? `${props.range.text} ${unit.value}` : tx('no range given')))

const bar = computed(() => {
  if (!props.range) return null
  const left = onScale(props.range.from, props.scale)
  const right = props.range.to === null ? 100 : onScale(props.range.to, props.scale)
  const fade = props.range.to === null ? 'linear-gradient(to right, #000 30%, transparent)' : undefined
  return {
    left: `${left}%`,
    width: `${right - left}%`,
    backgroundColor: props.colour ?? 'hsl(var(--card))',
    // A grey over the card's colour, so the hairlines do not shine through.
    backgroundImage: props.colour ? undefined : 'linear-gradient(hsl(var(--muted-foreground) / 0.35), hsl(var(--muted-foreground) / 0.35))',
    maskImage: fade,
    WebkitMaskImage: fade,
  }
})

const markers = computed(() => chartMarkers(props.recipes, props.figure, props.scale))
</script>

<template>
  <div :class="CHART_CELL">
    <span class="sr-only">{{ name }}: {{ rangeText }}</span>
    <div class="relative h-9 min-w-0 flex-1 border-r" :style="scaleLines(scale.ticks.length)" aria-hidden="true">
      <span
        v-if="bar"
        class="absolute top-1/2 h-3 min-w-[4px] -translate-y-1/2 rounded-[4px] ring-1 ring-inset ring-foreground/50"
        :style="bar"
        :data-tip="`${name}: ${rangeText}`"
        :data-testid="`style-bar-${figure}`"
      ></span>
      <span v-else-if="markers.length === 0" class="absolute left-2 top-1/2 -translate-y-1/2 bg-card px-1 text-xs text-muted-foreground">{{ rangeText }}</span>
      <NuxtLink
        v-for="marker in markers"
        :key="marker.recipe.key"
        :to="marker.recipe.to"
        tabindex="-1"
        class="absolute flex h-6 w-6 -translate-x-1/2 -translate-y-1/2 items-center justify-center hover:z-20 hover:scale-125"
        :class="marker.recipe.mine ? 'z-[2]' : 'z-[1]'"
        :style="{ left: `${marker.at}%`, top: `calc(50% + ${marker.lane * 9}px)` }"
        :data-tip="marker.recipe.name"
        :data-tip-more="`${marker.recipe.mine ? 'Your recipe' : 'Shared recipe'}: ${recipeFigures(marker.recipe)}`"
        :data-testid="marker.recipe.mine ? 'own-recipe-mark' : 'shared-recipe-mark'"
      >
        <StyleChartMark :mine="marker.recipe.mine" />
        <Icon v-if="marker.beyond" name="lucide:chevron-right" class="absolute -right-1.5 h-3.5 w-3.5 text-foreground" data-testid="beyond-scale" />
      </NuxtLink>
    </div>
    <span :class="CHART_VALUE" aria-hidden="true">{{ range?.text ?? '–' }}</span>
  </div>
</template>
