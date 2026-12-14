<script setup lang="ts">
/**
 * The banner over a brewed snapshot (#552): which batch it was brewed in (or
 * is planned for, #586) and a link to the recipe it came from. Extracted from
 * pages/recipes/[id]/index.vue (#66).
 */
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import type { Recipe } from '@/types/recipe'

defineProps<{
  recipe: Recipe
  /** How the batch is named, or null when the recipe carries no batch. */
  batchLabel: string | null
  /** The batch is still in planning, so this is the plan, not the brew. */
  isPlan: boolean
}>()
</script>

<template>
  <Alert data-testid="brewed-snapshot-banner">
    <Icon name="lucide:lock" class="w-4 h-4" />
    <AlertTitle>
      <template v-if="batchLabel">
        {{ isPlan ? 'This is the recipe as planned for batch' : 'This is the recipe as brewed in batch' }}
        <nuxt-link :to="`/batches/${recipe.brewed_batch?.id}`" class="underline hover:text-primary">
          {{ batchLabel }}</nuxt-link>
      </template>
      <template v-else>This is the recipe as brewed in a batch</template>
    </AlertTitle>
    <AlertDescription>
      <template v-if="isPlan">
        On brew day it is taken again from the batch's ingredients, and from
        then on it is the record of that brew. It cannot be edited here.
      </template>
      <template v-else>It is a record of that brew, so it cannot be edited.</template>
      <template v-if="recipe.origin_recipe_id">
        To change the recipe, edit
        <nuxt-link :to="`/recipes/${recipe.origin_recipe_id}`" class="underline hover:text-primary">
          the original recipe</nuxt-link>.
      </template>
    </AlertDescription>
  </Alert>
</template>
