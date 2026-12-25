<template>
  <div>
    <header class="mb-8">
      <h1 class="text-2xl font-semibold">Create New Batch</h1>
    </header>
    <!--
      The shared Input, Select and Label, like the other forms (#643). The
      fields, their `required` and the body posted are what they were: the
      Select keeps a recipe id a number, and a required Select renders a hidden
      native <select required> that the browser validates on submit.
    -->
    <form @submit.prevent="createBatch">
      <div class="mb-4 space-y-2">
        <Label for="recipe">Recipe</Label>
        <!-- Which drink: only while the recipes hold more than one, so a
             beer-only library sees the picker it always did. The batch takes
             its type from the recipe (lib/beverageTypes.ts). -->
        <div
          v-if="showBeverage"
          class="flex flex-wrap gap-2"
          role="group"
          aria-label="Beverage"
          data-testid="new-batch-beverage-filter"
        >
          <Button
            v-for="option in beverageChoices"
            :key="option.value"
            type="button"
            size="sm"
            class="min-h-11 px-4"
            :variant="selectedBeverage === option.value ? 'default' : 'outline'"
            :aria-pressed="selectedBeverage === option.value"
            :data-testid="`new-batch-beverage-${option.value}`"
            @click="selectedBeverage = option.value"
          >
            {{ option.label }}
          </Button>
        </div>
        <Select v-model="newBatch.recipe_id" required>
          <SelectTrigger id="recipe">
            <SelectValue placeholder="Select a recipe" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem
              v-for="recipe in pickableRecipes"
              :key="recipe.id"
              :value="recipe.id"
            >
              {{ recipe.name }}
            </SelectItem>
          </SelectContent>
        </Select>
        <p
          v-if="showBeverage && chosenRecipe"
          class="flex items-center gap-2 text-sm text-muted-foreground"
          data-testid="new-batch-beverage-note"
        >
          <BeverageTypeBadge :type="chosenRecipe.beverage_type" />
          The batch takes its type from the recipe.
        </p>
        <p v-if="notBrewableYet" class="text-sm text-muted-foreground" data-testid="not-brewable-note">
          {{ notBrewableYet }}
        </p>
      </div>

      <!-- Inventory Availability Check -->
      <InventoryAvailabilityCheck
        v-if="newBatch.recipe_id"
        :recipe-id="newBatch.recipe_id"
      />

      <div class="mb-4 space-y-2">
        <Label for="batch_name">Batch Name</Label>
        <Input
          id="batch_name"
          v-model="newBatch.batch_name"
          type="text"
          required
        />
      </div>
      <div class="mb-4 space-y-2">
        <Label for="batch_number">Batch Number</Label>
        <Input
          id="batch_number"
          v-model="newBatch.batch_number"
          type="number"
          required
        />
      </div>
      <!--
        Any decimal size (#654): with no `step` the step was 1 and the browser
        refused 21.5 L, so Create Batch did nothing. Not below 0, which the
        server refuses too. The batch number above stays whole.
      -->
      <div class="mb-4 space-y-2">
        <Label for="batch_size">Batch Size (L)</Label>
        <Input
          id="batch_size"
          v-model="newBatch.batch_size"
          type="number"
          step="any"
          min="0"
          required
        />
      </div>
      <div class="mb-4 space-y-2">
        <Label for="brewer">Brewer</Label>
        <Input id="brewer" v-model="newBatch.brewer" type="text" required />
      </div>
      <div class="mb-4 space-y-2">
        <Label for="brew_date">Brew Date</Label>
        <Input
          id="brew_date"
          v-model="newBatch.brew_date"
          type="date"
          required
        />
      </div>
      <div class="flex justify-end">
        <Button type="submit">Create Batch</Button>
      </div>
    </form>
  </div>
</template>

<script setup lang="ts">
import { calendarDay } from '@/composables/calendarDay'
import { computed, ref, onMounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import InventoryAvailabilityCheck from '@/components/batch/InventoryAvailabilityCheck.vue'
import BeverageTypeBadge from '@/components/BeverageTypeBadge.vue'
import { useBeverageTypeFilter, type BeverageTypeChoice } from '@/composables/useBeverageTypeFilter'
import { pickWriteFields } from '@/composables/writePayload'
import { refusedAs } from '@/composables/useApi'
import { useBatches } from '@/composables/useBatches'
import { useRecipes } from '@/composables/useRecipes'
import { beverageTypeDefinition, beverageTypeOf } from '@/lib/beverageTypes'

import type { Recipe } from '~/types/recipe'
import { tx } from '@/lib/translate'

// Define interface for new batch
interface NewBatch {
  recipe_id: string
  batch_name: string
  batch_number: number
  batch_size: number
  brewer: string
  brew_date: string
}

const recipes = ref<Recipe[]>([])
// A recipe of a type whose batch screens do not exist yet is left out of the
// picker, and the form says why (lib/beverageTypes.ts: `brewable`).
const brewableRecipes = computed(() =>
  recipes.value.filter((recipe) => beverageTypeDefinition(recipe.beverage_type).brewable)
)
const notBrewableYet = computed(() => {
  const hints = new Set(
    recipes.value
      .map((recipe) => beverageTypeDefinition(recipe.beverage_type))
      .filter((definition) => !definition.brewable)
      .map((definition) => definition.brewHint)
  )
  return [...hints].join(' ')
})
// The picker by drink: All / Beer / Cider, from the types the brewable
// recipes hold, remembered in this browser like the list pages' filter
// (`useBeverageTypeFilter`). Hidden, and no filter at all, with one type.
const beverageFilter = useBeverageTypeFilter<Recipe>('new-batch', () => brewableRecipes.value)
const selectedBeverage = beverageFilter.selected
const showBeverage = beverageFilter.visible
const beverageChoices = computed<{ value: BeverageTypeChoice; label: string }[]>(() => [
  { value: 'all', label: tx('All') },
  ...beverageFilter.options.value,
])
const pickableRecipes = computed(() => beverageFilter.apply(brewableRecipes.value))
const chosenRecipe = computed(() =>
  recipes.value.find((recipe) => String(recipe.id) === String(newBatch.value.recipe_id))
)
const newBatch = ref<NewBatch>({
  recipe_id: '',
  batch_name: '',
  batch_number: 1, // Default batch number
  batch_size: 0,
  brewer: '',
  brew_date: calendarDay(new Date())!, // Default to today
})
const loading = ref(false)
const router = useRouter()
const route = useRoute()
const { listRecipes } = useRecipes()
const { createBatchFromForm } = useBatches()

// Check for prefill data from recipe page
function applyPrefillData() {
  const prefillParam = route.query.prefill as string
  const duplicateParam = route.query.duplicate as string

  if (prefillParam) {
    try {
      const prefillData = JSON.parse(prefillParam)
      if (prefillData.recipe_id) {
        newBatch.value.recipe_id = prefillData.recipe_id
      }
      if (prefillData.batch_size) {
        newBatch.value.batch_size = prefillData.batch_size
      }
      if (prefillData.brewer) {
        newBatch.value.brewer = prefillData.brewer
      }
      if (prefillData.recipe_name) {
        // Auto-generate batch name from recipe name
        newBatch.value.batch_name = `${prefillData.recipe_name} - Batch ${newBatch.value.batch_number}`
      }
    } catch (e) {
      console.error('Failed to parse prefill data:', e)
    }
  }

  if (duplicateParam) {
    try {
      const duplicateData = JSON.parse(duplicateParam)
      // Only what POST /batches takes (#430): an older link, or one built by
      // hand, may carry a whole batch.
      Object.assign(newBatch.value, pickWriteFields(duplicateData, 'BatchCreate'))
    } catch (e) {
      console.error('Failed to parse duplicate data:', e)
    }
  }
}

/**
 * The size starts at the chosen recipe's (#628). It was 0 whatever the
 * recipe, and a batch made without touching it had no size -- nothing to
 * scale from later. A size the brewer typed is kept when the recipe changes;
 * the server scales the batch's amounts to it.
 */
const recipeSize = (id: string) =>
  Number(recipes.value.find((r) => String(r.id) === String(id))?.batch_size) || 0
watch(
  () => newBatch.value.recipe_id,
  (id, previous) => {
    const current = Number(newBatch.value.batch_size) || 0
    const untouched = current === 0 || current === recipeSize(previous ?? '')
    const size = recipeSize(id)
    if (untouched && size > 0) newBatch.value.batch_size = size
  }
)

// The recipe on the form is always one the picker offers. Arriving from a
// recipe's "Brew this", the filter follows that recipe's type; narrowing the
// filter away from the chosen recipe clears the choice.
function showChosenRecipeType() {
  const chosen = chosenRecipe.value
  if (!chosen || !showBeverage.value || selectedBeverage.value === 'all') return
  const type = beverageTypeOf(chosen.beverage_type)
  if (selectedBeverage.value !== type) selectedBeverage.value = type
}
watch(selectedBeverage, (choice) => {
  const chosen = chosenRecipe.value
  if (chosen && choice !== 'all' && beverageTypeOf(chosen.beverage_type) !== choice) {
    newBatch.value.recipe_id = ''
  }
})

async function fetchRecipes() {
  try {
    loading.value = true
    recipes.value = await listRecipes().catch(refusedAs(tx('Failed to fetch recipes')))
    showChosenRecipeType()
  } catch (error) {
    console.error(error)
  } finally {
    loading.value = false
  }
}

async function createBatch() {
  try {
    const createdBatch = await createBatchFromForm(
      pickWriteFields(newBatch.value, 'BatchCreate')
    ).catch(refusedAs(tx('Failed to create batch')))
    // Navigate to the new batch detail page (in planning state)
    router.push(`/batches/${createdBatch.id}`)
  } catch (error) {
    console.error(error)
  }
}

onMounted(() => {
  fetchRecipes()
  applyPrefillData()
})
</script>

<style scoped>
/* Add any component-specific styles here */
</style>
