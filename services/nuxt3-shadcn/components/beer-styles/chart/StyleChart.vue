<script setup lang="ts">
/**
 * The styles as a chart: a row for each style, grouped by family, with the
 * guideline's range of alcohol and of bitterness as bars, and the brewer's
 * own and the shared recipes marked on them.
 *
 * Rows of HTML and not an ECharts chart: this is a long table with pictures
 * in it. The names have to wrap, the rows have to be links that the keyboard
 * and a screen reader know, the scales have to stay in view while a hundred
 * rows scroll by, and on a phone each row folds to two lines. A canvas gives
 * none of that, and the bars themselves are one positioned box each.
 *
 * With no source chosen it shows one guideline per drink and says which, so a
 * style is not drawn three times. It never waits for the recipes.
 */
import { chartGroups, chartScales, chartStyles, type ListedStyle, type StyleRecipe } from '@/composables/styleChart'
import { styleSourceNameFor } from '@/composables/beerStyleList'
import type { RecipesState } from '@/composables/useStyleRecipes'
import type { BeerStyle, StyleGuidelineSource } from '~/types/beer-style'
import StyleChartGroup from './StyleChartGroup.vue'
import StyleChartLegend from './StyleChartLegend.vue'
import StyleChartTip from './StyleChartTip.vue'

const props = defineProps<{
  /** The filtered styles, in the order the page sorted them. */
  styles: BeerStyle[]
  /** Every style, for the scales and the default guideline. */
  allStyles: BeerStyle[]
  sources: StyleGuidelineSource[]
  sourceChosen: boolean
  recipes: StyleRecipe[]
  ownState: RecipesState
  sharedState: RecipesState
  colorUnit: string
}>()
const emit = defineEmits<{ open: [id: number] }>()

const drawn = computed(() => chartStyles(props.styles, props.allStyles, props.sourceChosen))
const groups = computed(() => chartGroups(drawn.value, props.recipes))
const scales = computed(() => chartScales(props.allStyles))

const sourceName = (style: ListedStyle) => styleSourceNameFor(props.sources, style.guideline_source_id)
const shownSources = computed(() =>
  [...new Set(drawn.value.map((style) => style.guideline_source_id))].map((id) => styleSourceNameFor(props.sources, id)).join(' and ')
)
const chart = ref<HTMLElement | null>(null)
</script>

<template>
  <div class="space-y-4" data-testid="style-chart">
    <div class="space-y-2">
      <p v-if="!sourceChosen && styles.length > drawn.length" class="text-sm text-muted-foreground" data-testid="style-chart-source">
        Showing {{ shownSources }}, so that no style is drawn twice. Choose another guideline under Source.
      </p>
      <StyleChartLegend :own-state="ownState" :shared-state="sharedState" />
    </div>
    <div ref="chart" class="space-y-4">
      <StyleChartGroup
        v-for="group in groups"
        :key="group.family.key"
        :group="group"
        :scales="scales"
        :color-unit="colorUnit"
        :source-name="sourceName"
        @open="emit('open', $event)"
      />
    </div>
    <StyleChartTip :chart="chart" />
  </div>
</template>
