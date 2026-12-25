<script setup lang="ts">
/**
 * "Brew Parameters": batch size, boil time, efficiency, gravities and colour
 * when viewing; the size, time, efficiency, OG, FG and notes boxes when
 * editing. A gravity the recipe does not state is the estimate, marked so;
 * the colour is in the brewer's EBC/SRM setting.
 * Extracted from pages/recipes/[id]/index.vue (#66). The boxes write straight
 * into the page's form, as before.
 *
 * Boil time, efficiency and colour are shown for a beverage type that has
 * them (`lib/beverageTypes.ts`): a cider is batch size, OG and FG.
 */
import { computed } from 'vue'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { numberOrDash } from '@/composables/numberOrDash'
import {
  formatRecipeGravity,
  recipeDetailSrmColor,
  type RecipeEditForm,
} from '@/composables/recipeDetail'
import { RECIPE_ESTIMATE_NOTE as estimateNote, recipeVitals } from '@/composables/recipeVitals'
import { colourUnitLabel, useColourUnit } from '@/composables/useColourUnit'
import { beverageHasFigure, beverageTypeDefinition } from '@/lib/beverageTypes'
import { storedColourIn } from '@/lib/colour'
import type { Recipe } from '@/types/recipe'

const props = defineProps<{
  recipe: Recipe
  isEditMode: boolean
  form: RecipeEditForm
}>()

/** Mashed and boiled: the recipe has a boil time and an efficiency. */
const isBrewed = computed(() => beverageHasFigure(props.recipe.beverage_type, 'efficiency'))
const hasColour = computed(() => beverageHasFigure(props.recipe.beverage_type, 'colour'))
const isMust = computed(() => beverageTypeDefinition(props.recipe.beverage_type).ingredients.must)

const colourUnit = useColourUnit()
const vitals = computed(() => recipeVitals(props.recipe))
const storedColour = computed(() => props.recipe.est_color ?? props.recipe.color ?? null)

// A unit only after a figure: an empty value is a plain "--", not "-- %",
// as the ABV in Vital Statistics.
const hasValue = (value: number | string | null | undefined): boolean => numberOrDash(value) !== '--'
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle class="flex items-center gap-2">
        <Icon name="lucide:settings" class="w-5 h-5 text-stage-conditioning" />
        Brew Parameters
      </CardTitle>
    </CardHeader>
    <CardContent>
      <!-- VIEW MODE -->
      <div v-if="!isEditMode" class="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-6">
        <div class="space-y-1">
          <div class="text-sm text-muted-foreground">Batch Size</div>
          <div class="text-2xl font-bold">{{ numberOrDash(recipe.batch_size) }} <span
              v-if="hasValue(recipe.batch_size)" class="text-base font-normal text-muted-foreground">L</span></div>
        </div>
        <div v-if="isBrewed" class="space-y-1">
          <div class="text-sm text-muted-foreground">Boil Time</div>
          <div class="text-2xl font-bold">{{ numberOrDash(recipe.boil_time) }} <span
              v-if="hasValue(recipe.boil_time)" class="text-base font-normal text-muted-foreground">min</span></div>
        </div>
        <div v-if="isBrewed" class="space-y-1">
          <div class="text-sm text-muted-foreground">Efficiency</div>
          <div class="text-2xl font-bold">{{ numberOrDash(recipe.efficiency) }} <span
              v-if="hasValue(recipe.efficiency)" class="text-base font-normal text-muted-foreground">%</span></div>
        </div>
        <div class="space-y-1">
          <div class="text-sm text-muted-foreground">
            OG<span v-if="vitals.og.estimated" :title="estimateNote"> (est.)</span>
          </div>
          <div class="text-2xl font-bold">{{ formatRecipeGravity(vitals.og.value) }}</div>
        </div>
        <div class="space-y-1">
          <div class="text-sm text-muted-foreground">
            FG<span v-if="vitals.fg.estimated" :title="estimateNote"> (est.)</span>
          </div>
          <div class="text-2xl font-bold">{{ formatRecipeGravity(vitals.fg.value) }}</div>
        </div>
        <div v-if="hasColour" class="space-y-1">
          <div class="text-sm text-muted-foreground">Color</div>
          <div class="text-2xl font-bold flex items-center gap-2" data-testid="parameters-colour">
            <span
class="w-4 h-4 rounded-full border border-border"
              :style="{ backgroundColor: recipeDetailSrmColor(storedColour) }"></span>
            {{ numberOrDash(storedColourIn(storedColour, colourUnit), 0) }} <span
              v-if="hasValue(storedColour)" class="text-base font-normal text-muted-foreground">{{ colourUnitLabel(colourUnit) }}</span>
          </div>
        </div>
      </div>

      <!-- EDIT MODE -->
      <div v-else class="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div class="space-y-2">
          <Label>Batch Size (L)</Label>
          <Input v-model="form.batchSize" type="number" step="0.5" placeholder="25" />
        </div>
        <div v-if="isBrewed" class="space-y-2">
          <Label>Boil Time (min)</Label>
          <Input v-model="form.boilTime" type="number" placeholder="60" />
        </div>
        <div v-if="isBrewed" class="space-y-2">
          <Label>Efficiency (%)</Label>
          <Input v-model="form.efficiency" type="number" step="1" placeholder="75" />
        </div>
        <!--
          The recipe's own OG and FG. Empty unsets them, and the estimate from
          the ingredients is shown instead -- its figure is the placeholder.
        -->
        <div class="space-y-2">
          <Label for="recipe-og">OG</Label>
          <Input
            id="recipe-og" v-model="form.og" type="text" inputmode="decimal" data-testid="recipe-edit-og"
            :placeholder="recipe.est_og ? `${formatRecipeGravity(recipe.est_og)} (est.)` : '1.050'" />
        </div>
        <div class="space-y-2">
          <Label for="recipe-fg">FG</Label>
          <Input
            id="recipe-fg" v-model="form.fg" type="text" inputmode="decimal" data-testid="recipe-edit-fg"
            :placeholder="recipe.est_fg ? `${formatRecipeGravity(recipe.est_fg)} (est.)` : isMust ? '1.000' : '1.010'" />
        </div>
        <div class="space-y-2">
          <Label for="recipe-notes">Notes</Label>
          <Textarea id="recipe-notes" v-model="form.notes" placeholder="Brew notes..." rows="2" />
        </div>
      </div>
    </CardContent>
  </Card>
</template>
