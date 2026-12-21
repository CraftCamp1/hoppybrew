<script setup lang="ts">
/**
 * "Vital Statistics": OG, FG, ABV, IBU, colour and the colour preview.
 * Extracted from pages/recipes/[id]/index.vue (#66).
 *
 * OG, FG and ABV are the recipe's own figures when it has them and the
 * estimates otherwise (`recipeVitals`), marked "est." -- since 2.1.0 the
 * server works those out from the ingredients. The colour is in the brewer's
 * EBC/SRM setting (`useColourUnit`, `storedColourIn`). The glass and Brew
 * Parameters' dot share one colour (`recipeDetailSrmColor`), grey until the
 * recipe has a colour; the colour figure stays in the text colour, for
 * contrast. An ABV it does not have is "--", not "--%".
 *
 * IBU, colour and the glass are shown for a beverage type that has them
 * (`lib/beverageTypes.ts`); a cider is OG, FG and ABV.
 */
import { computed } from 'vue'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { numberOrDash } from '@/composables/numberOrDash'
import { recipeDisplayAbv } from '@/composables/recipeAbv'
import { recipeDetailSrmColor, formatRecipeGravity } from '@/composables/recipeDetail'
import { RECIPE_ESTIMATE_NOTE as estimateNote, recipeVitals } from '@/composables/recipeVitals'
import { colourUnitLabel, useColourUnit } from '@/composables/useColourUnit'
import { beverageHasFigure } from '@/lib/beverageTypes'
import { storedColourIn } from '@/lib/colour'
import type { Recipe } from '@/types/recipe'

const props = defineProps<{
  recipe: Recipe
}>()

const hasIbu = computed(() => beverageHasFigure(props.recipe.beverage_type, 'ibu'))
const hasColour = computed(() => beverageHasFigure(props.recipe.beverage_type, 'colour'))

const colourUnit = useColourUnit()
const vitals = computed(() => recipeVitals(props.recipe))
const storedColour = computed(() => props.recipe.est_color ?? props.recipe.color ?? null)
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle class="flex items-center gap-2">
        <Icon name="lucide:bar-chart-3" class="w-5 h-5" />
        Vital Statistics
      </CardTitle>
    </CardHeader>
    <CardContent>
      <div class="grid grid-cols-2 md:grid-cols-3 gap-6" :class="hasColour ? 'lg:grid-cols-6' : ''">
        <div class="text-center p-4 bg-muted/30 rounded-lg" data-testid="vital-og">
          <div class="text-3xl font-bold">
            {{ formatRecipeGravity(vitals.og.value) }}
          </div>
          <div class="text-sm text-muted-foreground mt-1">OG<span v-if="vitals.og.estimated" :title="estimateNote" data-testid="vital-og-est"> (est.)</span></div>
        </div>
        <div class="text-center p-4 bg-muted/30 rounded-lg" data-testid="vital-fg">
          <div class="text-3xl font-bold">
            {{ formatRecipeGravity(vitals.fg.value) }}
          </div>
          <div class="text-sm text-muted-foreground mt-1">FG<span v-if="vitals.fg.estimated" :title="estimateNote" data-testid="vital-fg-est"> (est.)</span></div>
        </div>
        <div class="text-center p-4 bg-muted/30 rounded-lg" data-testid="vital-abv">
          <div class="text-3xl font-bold text-blue-600 dark:text-blue-400">
            {{ numberOrDash(recipeDisplayAbv(recipe), 1) }}<span v-if="recipeDisplayAbv(recipe) !== null" class="text-lg">%</span>
          </div>
          <div class="text-sm text-muted-foreground mt-1">ABV<span v-if="vitals.abv.estimated" :title="estimateNote" data-testid="vital-abv-est"> (est.)</span></div>
        </div>
        <div v-if="hasIbu" class="text-center p-4 bg-muted/30 rounded-lg" data-testid="vital-ibu">
          <div class="text-3xl font-bold text-amber-600">
            {{ numberOrDash(recipe.ibu, 0) }}
          </div>
          <div class="text-sm text-muted-foreground mt-1">IBU</div>
        </div>
        <div v-if="hasColour" class="text-center p-4 bg-muted/30 rounded-lg" data-testid="vital-colour">
          <!-- The figure keeps the text colour: a pale beer's light yellow on a
               light card fails contrast. The glass shows the beer colour. -->
          <div class="text-3xl font-bold" data-testid="vital-colour-figure">
            {{ numberOrDash(storedColourIn(storedColour, colourUnit), 0) }}
          </div>
          <div class="text-sm text-muted-foreground mt-1">{{ colourUnitLabel(colourUnit) }}</div>
        </div>
        <div v-if="hasColour" class="text-center p-4 bg-muted/30 rounded-lg">
          <div class="flex items-center justify-center gap-2">
            <BeerGlass :fill-color="recipeDetailSrmColor(storedColour)" :size="48" data-testid="vital-glass" />
          </div>
          <div class="text-sm text-muted-foreground mt-1">Color Preview</div>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
