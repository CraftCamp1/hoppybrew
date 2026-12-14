<script setup lang="ts">
/**
 * "Brew Parameters": batch size, boil time, efficiency, gravities and colour
 * when viewing; the size, time, efficiency and notes boxes when editing.
 * Extracted from pages/recipes/[id]/index.vue (#66). The boxes write straight
 * into the page's form, as before.
 */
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
import { storedColourToEbc } from '@/lib/colour'
import type { Recipe } from '@/types/recipe'

defineProps<{
  recipe: Recipe
  isEditMode: boolean
  form: RecipeEditForm
}>()
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle class="flex items-center gap-2">
        <Icon name="lucide:settings" class="w-5 h-5" />
        Brew Parameters
      </CardTitle>
    </CardHeader>
    <CardContent>
      <!-- VIEW MODE -->
      <div v-if="!isEditMode" class="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-6">
        <div class="space-y-1">
          <div class="text-sm text-muted-foreground">Batch Size</div>
          <div class="text-2xl font-bold">{{ numberOrDash(recipe.batch_size) }} <span
              class="text-base font-normal text-muted-foreground">L</span></div>
        </div>
        <div class="space-y-1">
          <div class="text-sm text-muted-foreground">Boil Time</div>
          <div class="text-2xl font-bold">{{ numberOrDash(recipe.boil_time) }} <span
              class="text-base font-normal text-muted-foreground">min</span></div>
        </div>
        <div class="space-y-1">
          <div class="text-sm text-muted-foreground">Efficiency</div>
          <div class="text-2xl font-bold">{{ numberOrDash(recipe.efficiency) }} <span
              class="text-base font-normal text-muted-foreground">%</span></div>
        </div>
        <div class="space-y-1">
          <div class="text-sm text-muted-foreground">OG</div>
          <div class="text-2xl font-bold">{{ formatRecipeGravity(recipe.og || recipe.est_og) }}</div>
        </div>
        <div class="space-y-1">
          <div class="text-sm text-muted-foreground">FG</div>
          <div class="text-2xl font-bold">{{ formatRecipeGravity(recipe.fg || recipe.est_fg) }}</div>
        </div>
        <div class="space-y-1">
          <div class="text-sm text-muted-foreground">Color</div>
          <div class="text-2xl font-bold flex items-center gap-2">
            <span
class="w-4 h-4 rounded-full border border-border"
              :style="{ backgroundColor: recipeDetailSrmColor(recipe.est_color || recipe.color) }"></span>
            {{ numberOrDash(storedColourToEbc(recipe.est_color ?? recipe.color), 0) }} <span
              class="text-base font-normal text-muted-foreground">EBC</span>
          </div>
        </div>
      </div>

      <!-- EDIT MODE -->
      <div v-else class="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div class="space-y-2">
          <Label>Batch Size (L)</Label>
          <Input v-model="form.batchSize" type="number" step="0.5" placeholder="25" />
        </div>
        <div class="space-y-2">
          <Label>Boil Time (min)</Label>
          <Input v-model="form.boilTime" type="number" placeholder="60" />
        </div>
        <div class="space-y-2">
          <Label>Efficiency (%)</Label>
          <Input v-model="form.efficiency" type="number" step="1" placeholder="75" />
        </div>
        <div class="space-y-2">
          <Label for="recipe-notes">Notes</Label>
          <Textarea id="recipe-notes" v-model="form.notes" placeholder="Brew notes..." rows="2" />
        </div>
      </div>
    </CardContent>
  </Card>
</template>
