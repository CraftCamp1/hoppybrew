<template>
  <div
    v-if="hasFermentationData"
    class="bg-card rounded-lg border border-border p-6 shadow-sm"
  >
    <h3 class="text-lg font-semibold text-card-foreground mb-4">
      Fermentation Profile
    </h3>

    <div class="space-y-4">
      <!-- Primary Fermentation -->
      <div
        v-if="recipe.primary_age || recipe.primary_temp"
        class="p-4 bg-stage-fermenting/10 rounded-lg"
      >
        <div class="flex items-center justify-between mb-2">
          <h4 class="font-medium text-stage-fermenting">
            Primary Fermentation
          </h4>
          <div class="text-sm text-stage-fermenting">Stage 1</div>
        </div>
        <div class="grid grid-cols-2 gap-4 text-sm">
          <div v-if="recipe.primary_age">
            <span class="text-stage-fermenting">Duration:</span>
            <span class="ml-2 font-medium text-card-foreground"
              >{{ plural(Number(recipe.primary_age), 'day') }}</span
            >
          </div>
          <div v-if="recipe.primary_temp || recipe.display_primary_temp">
            <span class="text-stage-fermenting">Temperature:</span>
            <span class="ml-2 font-medium text-card-foreground">{{
              recipe.display_primary_temp || `${recipe.primary_temp}°C`
            }}</span>
          </div>
        </div>
      </div>

      <!-- Secondary Fermentation -->
      <div
        v-if="recipe.secondary_age || recipe.secondary_temp"
        class="p-4 bg-stage-fermenting/10 rounded-lg"
      >
        <div class="flex items-center justify-between mb-2">
          <h4 class="font-medium text-stage-fermenting">
            Secondary Fermentation
          </h4>
          <div class="text-sm text-stage-fermenting">
            Stage 2
          </div>
        </div>
        <div class="grid grid-cols-2 gap-4 text-sm">
          <div v-if="recipe.secondary_age">
            <span class="text-stage-fermenting">Duration:</span>
            <span class="ml-2 font-medium text-card-foreground"
              >{{ plural(Number(recipe.secondary_age), 'day') }}</span
            >
          </div>
          <div v-if="recipe.secondary_temp || recipe.display_secondary_temp">
            <span class="text-stage-fermenting"
              >Temperature:</span
            >
            <span class="ml-2 font-medium text-card-foreground">{{
              recipe.display_secondary_temp || `${recipe.secondary_temp}°C`
            }}</span>
          </div>
        </div>
      </div>

      <!-- Tertiary/Aging -->
      <div
        v-if="recipe.tertiary_age || recipe.age"
        class="p-4 bg-stage-conditioning/10 rounded-lg"
      >
        <div class="flex items-center justify-between mb-2">
          <h4 class="font-medium text-stage-conditioning">
            Conditioning/Aging
          </h4>
          <div class="text-sm text-stage-conditioning">
            Final Stage
          </div>
        </div>
        <div class="grid grid-cols-2 gap-4 text-sm">
          <div v-if="recipe.tertiary_age || recipe.age">
            <span class="text-stage-conditioning">Duration:</span>
            <span class="ml-2 font-medium text-card-foreground"
              >{{ plural(Number(recipe.tertiary_age || recipe.age), 'day') }}</span
            >
          </div>
          <div
            v-if="
              recipe.age_temp ||
              recipe.display_age_temp ||
              recipe.display_tertiary_temp
            "
          >
            <span class="text-stage-conditioning">Temperature:</span>
            <span class="ml-2 font-medium text-card-foreground">
              {{
                recipe.display_tertiary_temp ||
                recipe.display_age_temp ||
                `${recipe.age_temp}°C`
              }}
            </span>
          </div>
        </div>
      </div>

      <!-- Carbonation Section -->
      <div
        v-if="recipe.carbonation || recipe.carbonation_temp"
        class="p-4 bg-stage-packaging/10 rounded-lg"
      >
        <div class="flex items-center justify-between mb-2">
          <h4 class="font-medium text-stage-packaging">
            Carbonation
          </h4>
          <div v-if="recipe.forced_carbonation" class="px-2 py-1 bg-stage-packaging/15 text-foreground text-xs rounded-full">
            Forced CO₂
          </div>
          <div v-else class="px-2 py-1 bg-stage-packaging/15 text-foreground text-xs rounded-full">
            Natural
          </div>
        </div>
        <div class="grid grid-cols-2 gap-4 text-sm">
          <div v-if="recipe.carbonation">
            <span class="text-stage-packaging">Target CO₂:</span>
            <span class="ml-2 font-medium text-card-foreground"
              >{{ recipe.carbonation.toFixed(2) }} vol</span
            >
          </div>
          <div v-if="recipe.carbonation_temp">
            <span class="text-stage-packaging">Serving Temp:</span>
            <span class="ml-2 font-medium text-card-foreground"
              >{{ recipe.carbonation_temp }}°C</span
            >
          </div>
          <div v-if="recipe.priming_sugar_name">
            <span class="text-stage-packaging">Priming Sugar:</span>
            <span class="ml-2 font-medium text-card-foreground"
              >{{ recipe.priming_sugar_name }}</span
            >
          </div>
          <div v-if="primingSugarAmount > 0">
            <span class="text-stage-packaging">Sugar Amount:</span>
            <span class="ml-2 font-medium text-card-foreground"
              >{{ primingSugarAmount.toFixed(0) }} g</span
            >
          </div>
        </div>
        <!-- Carbonation Guide -->
        <div v-if="recipe.carbonation" class="mt-3 pt-3 border-t border-stage-packaging/40 text-xs text-muted-foreground">
          <div class="flex items-center justify-between">
            <span>Style guide:</span>
            <span>{{ getCarbonationStyle(recipe.carbonation) }}</span>
          </div>
        </div>
      </div>

      <!-- Summary -->
      <div class="p-3 bg-muted/50 rounded-lg">
        <div v-if="totalDuration > 0" class="flex justify-between text-sm">
          <span class="text-muted-foreground">Total Fermentation Time:</span>
          <span class="font-medium text-card-foreground"
            >{{ plural(totalDuration, 'day') }}</span
          >
        </div>
        <div
          v-if="recipe.fermentation_stages"
          class="flex justify-between text-sm mt-1"
        >
          <span class="text-muted-foreground">Number of Stages:</span>
          <span class="font-medium text-card-foreground">{{
            recipe.fermentation_stages
          }}</span>
        </div>
        <div v-if="recipe.carbonation" class="flex justify-between text-sm mt-1">
          <span class="text-muted-foreground">Target Carbonation:</span>
          <span class="font-medium text-card-foreground">{{ recipe.carbonation.toFixed(2) }} volumes CO₂</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { plural } from '~/lib/plural'
import type { Recipe } from '~/types/recipe'
import { tx } from '@/lib/translate'

interface Props {
  recipe: Recipe
}

const props = defineProps<Props>()

// Check if we have any fermentation data
const hasFermentationData = computed(() => {
  return (
    props.recipe.primary_age ||
    props.recipe.primary_temp ||
    props.recipe.secondary_age ||
    props.recipe.secondary_temp ||
    props.recipe.tertiary_age ||
    props.recipe.age ||
    props.recipe.carbonation
  )
})

// Calculate total duration
const totalDuration = computed(() => {
  let total = 0
  if (props.recipe.primary_age) total += props.recipe.primary_age
  if (props.recipe.secondary_age) total += props.recipe.secondary_age
  if (props.recipe.tertiary_age) total += props.recipe.tertiary_age
  if (props.recipe.age && !props.recipe.tertiary_age) total += props.recipe.age
  return total
})

// Calculate priming sugar amount (approximate - using corn sugar as baseline)
const primingSugarAmount = computed(() => {
  if (!props.recipe.carbonation || !props.recipe.batch_size) return 0
  // Formula: grams = (target_vols - residual_co2) * batch_size_L * 4
  // Assuming residual CO2 of ~0.85 volumes at 20°C
  const residualCO2 = 0.85
  const targetVols = props.recipe.carbonation
  const batchSize = props.recipe.batch_size
  // Corn sugar factor is ~4g per liter per volume
  return Math.max(0, (targetVols - residualCO2) * batchSize * 4)
})

// Get carbonation style description
const getCarbonationStyle = (carbonation: number): string => {
  if (carbonation < 1.5) return tx('Low (British Ales, Stouts)')
  if (carbonation < 2.2) return tx('Low-Medium (Porters, Scottish Ales)')
  if (carbonation < 2.6) return tx('Medium (American Ales, Lagers)')
  if (carbonation < 3.0) return tx('Medium-High (Belgian Ales, Wheat Beers)')
  if (carbonation < 4.0) return tx('High (German Wheat, Belgian Strong)')
  return tx('Very High (Lambics, Gueuze)')
}
</script>
