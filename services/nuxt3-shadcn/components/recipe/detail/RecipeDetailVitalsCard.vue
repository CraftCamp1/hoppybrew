<script setup lang="ts">
/**
 * "Vital Statistics": ABV, IBU, colour and the colour preview. Extracted from
 * pages/recipes/[id]/index.vue (#66).
 */
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { numberOrDash } from '@/composables/numberOrDash'
import { recipeDisplayAbv } from '@/composables/recipeAbv'
import { recipeDetailSrmColor } from '@/composables/recipeDetail'
import { storedColourToEbc } from '@/lib/colour'
import type { Recipe } from '@/types/recipe'

defineProps<{
  recipe: Recipe
}>()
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
      <div class="grid grid-cols-2 md:grid-cols-4 gap-6">
        <div class="text-center p-4 bg-muted/30 rounded-lg">
          <div class="text-3xl font-bold text-blue-600 dark:text-blue-400">
            {{ numberOrDash(recipeDisplayAbv(recipe), 1) }}<span class="text-lg">%</span>
          </div>
          <div class="text-sm text-muted-foreground mt-1">ABV</div>
        </div>
        <div class="text-center p-4 bg-muted/30 rounded-lg">
          <div class="text-3xl font-bold text-amber-600">
            {{ numberOrDash(recipe.ibu, 0) }}
          </div>
          <div class="text-sm text-muted-foreground mt-1">IBU</div>
        </div>
        <div class="text-center p-4 bg-muted/30 rounded-lg">
          <div class="text-3xl font-bold" :style="{ color: recipeDetailSrmColor(recipe.est_color || recipe.color) }">
            {{ numberOrDash(storedColourToEbc(recipe.est_color ?? recipe.color), 0) }}
          </div>
          <div class="text-sm text-muted-foreground mt-1">EBC</div>
        </div>
        <div class="text-center p-4 bg-muted/30 rounded-lg">
          <div class="flex items-center justify-center gap-2">
            <BeerGlass :srm="recipe.est_color || recipe.color || 10" :size="48" />
          </div>
          <div class="text-sm text-muted-foreground mt-1">Color Preview</div>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
