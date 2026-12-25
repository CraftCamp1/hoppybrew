<script setup lang="ts">
/**
 * One shared recipe in the list: the recipe list's card, with the author, a
 * line of description and its rating, or "Not brewed yet". The whole card is
 * the link.
 */
import { computed } from 'vue'
import BeverageTypeBadge from '@/components/BeverageTypeBadge.vue'
import RatingStars from '@/components/recipe/shared/RatingStars.vue'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { glassLight } from '@/composables/beerLight'
import { numberOrDash } from '@/composables/numberOrDash'
import { recipeDetailSrmColor } from '@/composables/recipeDetail'
import { colourUnitLabel, useColourUnit } from '@/composables/useColourUnit'
import { beverageHasFigure, beverageTypeDefinition } from '@/lib/beverageTypes'
import { ebcToSrmOrNull, storedColourIn } from '@/lib/colour'
import type { SharedRecipeSummary } from '@/types/sharedRecipe'

const props = defineProps<{
  recipe: SharedRecipeSummary
  /** The list holds more than one beverage, so each card says which. */
  showType?: boolean
}>()

const colourUnit = useColourUnit()
// The collection speaks EBC; the app's colour helpers take the stored SRM.
const srm = computed(() => ebcToSrmOrNull(props.recipe.colour_ebc))

// Whoever rated it has brewed it.
const notBrewed = computed(() => props.recipe.brewed !== 'yes' && !props.recipe.rating)

const definition = computed(() => beverageTypeDefinition(props.recipe.beverage_type))
const hasColour = computed(() => beverageHasFigure(props.recipe.beverage_type, 'colour'))

const figures = computed(() => {
  const { recipe } = props
  const list = [
    { label: 'ABV', value: `${numberOrDash(recipe.abv_percent, 1)}%` },
    { label: 'OG', value: numberOrDash(recipe.og, 3) },
  ]
  if (beverageHasFigure(recipe.beverage_type, 'ibu')) {
    list.push({ label: 'IBU', value: numberOrDash(recipe.ibu, 0) })
  } else {
    list.push({ label: 'FG', value: numberOrDash(recipe.fg, 3) })
  }
  if (hasColour.value) {
    list.push({
      label: colourUnitLabel(colourUnit.value),
      value: numberOrDash(storedColourIn(srm.value, colourUnit.value), 0),
    })
  }
  return list
})
</script>

<template>
  <NuxtLink
    :to="`/library/recipes/${recipe.slug}`"
    class="block h-full rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    :data-testid="`shared-recipe-${recipe.slug}`"
  >
    <Card class="flex h-full flex-col transition-shadow hover:shadow-md" :style="hasColour ? glassLight(srm) : undefined">
      <CardHeader class="pb-3">
        <div class="flex items-start gap-3">
          <div class="flex h-12 w-12 shrink-0 items-center justify-center overflow-hidden rounded-md bg-muted">
            <!-- A drink without a colour figure gets its own icon, not a grey beer. -->
            <Icon v-if="!hasColour" :name="definition.icon" class="h-7 w-7 text-muted-foreground" aria-hidden="true" />
            <BeerGlass v-else :fill-color="recipeDetailSrmColor(srm)" :size="48" />
          </div>
          <div class="min-w-0">
            <CardTitle class="line-clamp-2 break-words text-lg">{{ recipe.name }}</CardTitle>
            <CardDescription v-if="recipe.style">{{ recipe.style.name }}</CardDescription>
            <p class="break-words text-xs text-muted-foreground">by {{ recipe.author }}</p>
          </div>
        </div>
        <div v-if="showType || notBrewed || recipe.rating" class="flex flex-wrap items-center gap-1.5 pt-1">
          <BeverageTypeBadge v-if="showType" :type="recipe.beverage_type" />
          <RatingStars v-if="recipe.rating" :rating="recipe.rating" />
          <Badge v-if="notBrewed" variant="outline" class="text-xs" data-testid="not-brewed-yet">
            Not brewed yet
          </Badge>
        </div>
      </CardHeader>
      <CardContent class="flex flex-1 flex-col justify-between gap-4">
        <p class="line-clamp-3 break-words text-sm text-muted-foreground">{{ recipe.summary }}</p>
        <div class="grid gap-2 text-center" :class="figures.length === 4 ? 'grid-cols-4' : 'grid-cols-3'">
          <div v-for="figure in figures" :key="figure.label">
            <p class="text-xs text-muted-foreground">{{ figure.label }}</p>
            <p class="text-sm font-semibold">{{ figure.value }}</p>
          </div>
        </div>
      </CardContent>
    </Card>
  </NuxtLink>
</template>
