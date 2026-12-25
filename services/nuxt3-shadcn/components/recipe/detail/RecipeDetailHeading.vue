<script setup lang="ts">
/**
 * The recipe's heading: name, type, style and owner when viewing; the name,
 * type and style boxes when editing. Extracted from
 * pages/recipes/[id]/index.vue (#66). The boxes write straight into the
 * page's form, as before.
 */
import { computed } from 'vue'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import BeverageTypeBadge from '@/components/BeverageTypeBadge.vue'
import RecipeStylePicker from '@/components/recipe/StylePicker.vue'
import { RECIPE_DETAIL_TYPES, type RecipeEditForm } from '@/composables/recipeDetail'
import { DEFAULT_BEVERAGE_TYPE, beverageTypeDefinition, beverageTypeOf } from '@/lib/beverageTypes'
import type { Recipe } from '@/types/recipe'
import { tx } from '@/lib/translate'

/** The style picker's value: the style id as text, '' for none. */
const styleId = defineModel<string>('styleId', { required: true })
const props = defineProps<{
  recipe: Recipe
  isEditMode: boolean
  isSnapshot: boolean
  isAdmin: boolean
  form: RecipeEditForm
  assignOwner: (ownerId: number | null) => Promise<void>
}>()

// What the recipe makes (lib/beverageTypes.ts). The badge is shown for
// anything but the default type: on a beer it would say what every recipe
// was before there was a second type. The brewing method ("All Grain") is a
// beer's; a type without one has neither its badge nor its select.
const beverageType = computed(() => beverageTypeOf(props.recipe.beverage_type))
const showBeverageType = computed(() => beverageType.value !== DEFAULT_BEVERAGE_TYPE)
const hasMethod = computed(() => beverageTypeDefinition(beverageType.value).hasMethod)

// Recipe type options
const recipeTypes = RECIPE_DETAIL_TYPES
</script>

<template>
  <div class="flex-1 space-y-3">
    <!-- VIEW MODE -->
    <template v-if="!isEditMode">
      <div class="flex items-center gap-3">
        <h1 class="text-3xl font-bold tracking-tight text-foreground">
          {{ recipe.name }}
        </h1>
        <BeverageTypeBadge v-if="showBeverageType" :type="recipe.beverage_type" />
        <Badge v-if="recipe.type && hasMethod" variant="secondary">
          {{ tx(recipe.type || '') }}
        </Badge>
      </div>
      <p v-if="recipe.style" class="text-lg text-muted-foreground">
        {{ typeof recipe.style === 'object' ? recipe.style.name : recipe.style }}
      </p>
      <!-- Saved with "Make it mine": the recipe it was made from -->
      <p v-if="recipe.made_from" class="text-sm text-muted-foreground" data-testid="recipe-made-from">
        Made from
        <NuxtLink :to="`/recipes/${recipe.made_from.id}`" class="text-foreground underline underline-offset-4">{{ recipe.made_from.name || 'another recipe' }}</NuxtLink>
      </p>
      <!-- Who this recipe belongs to (#444). Not the same as `brewer`
           below, which is the BeerXML credit for whoever wrote it. -->
      <div class="flex flex-wrap items-center gap-2">
        <OwnerBadge :owner="recipe.owner" show-label />
        <!-- A snapshot's owner is its batch's and moves with it
             (#552), so it is reassigned on the batch page. -->
        <OwnerReassign
          v-if="isAdmin && !isSnapshot"
          kind="recipe"
          :owner-id="recipe.owner_id"
          :on-assign="assignOwner"
        />
      </div>
      <!-- The Description and Source lines that stood here are gone with
           the two boxes that fed them (#416): there is no `description`
           and no `source` column, so both `v-if`s were dead and neither
           line could ever render. -->
    </template>

    <!-- EDIT MODE -->
    <template v-else>
      <div class="space-y-4">
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div class="space-y-2">
            <Label for="recipe-name">Recipe Name</Label>
            <Input id="recipe-name" v-model="form.name" placeholder="Recipe Name" />
          </div>
          <div v-if="hasMethod" class="space-y-2">
            <Label for="recipe-type">Type</Label>
            <Select v-model="form.type">
              <SelectTrigger id="recipe-type">
                <SelectValue placeholder="Select type" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem v-for="t in recipeTypes" :key="t" :value="t">{{ t }}</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div class="space-y-2">
            <Label for="recipe-style">Style</Label>
            <RecipeStylePicker
              id="recipe-style" v-model="styleId" :beverage-type="beverageType"
              select-class="flex h-11 w-full rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-base" />
          </div>
          <!-- Source URL and Description used to sit here. Both removed
               (#416): neither was ever sent, and neither has a column to
               be sent to. Notes, which does, is in the card below. -->
        </div>
      </div>
    </template>
  </div>
</template>
