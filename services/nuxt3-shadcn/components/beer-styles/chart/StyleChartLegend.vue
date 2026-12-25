<script setup lang="ts">
/** What the bars and the marks are, and which marks are missing and why. */
import type { RecipesState } from '@/composables/useStyleRecipes'
import { srmColour } from '@/lib/beerColor'
import StyleChartMark from './StyleChartMark.vue'

defineProps<{ ownState: RecipesState; sharedState: RecipesState }>()
</script>

<template>
  <div class="flex flex-wrap items-center gap-x-5 gap-y-1.5 text-sm text-muted-foreground" data-testid="style-chart-legend">
    <span class="flex items-center gap-2">
      <span class="h-3 w-8 rounded-[4px] ring-1 ring-inset ring-foreground/50" :style="{ backgroundColor: srmColour(11) }" aria-hidden="true"></span>
      Guideline range, in the beer’s colour
    </span>
    <span class="flex items-center gap-2">
      <span class="h-3 w-8 rounded-[4px] bg-muted-foreground/35 ring-1 ring-inset ring-foreground/50" aria-hidden="true"></span>
      No set colour
    </span>
    <span v-if="ownState !== 'failed'" class="flex items-center gap-2.5"><StyleChartMark :mine="true" /> Your recipes</span>
    <span v-else data-testid="own-recipes-missing">Your recipes could not be loaded.</span>
    <span v-if="sharedState === 'loading' || sharedState === 'ready'" class="flex items-center gap-2.5"><StyleChartMark :mine="false" /> Shared recipes</span>
    <span v-else-if="sharedState === 'failed'" data-testid="shared-recipes-missing">Shared recipes could not be loaded.</span>
  </div>
</template>
