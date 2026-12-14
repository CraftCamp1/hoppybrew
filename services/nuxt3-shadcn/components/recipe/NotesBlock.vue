<template>
  <div class="bg-card rounded-lg border border-border p-6 shadow-sm">
    <h3 class="text-lg font-semibold text-card-foreground mb-4">
      Notes & Information
    </h3>

    <div class="space-y-6">
      <!-- Main Notes -->
      <div v-if="recipe.notes">
        <h4
          class="text-sm font-medium text-card-foreground uppercase tracking-wide mb-2"
        >
          Brewing Notes
        </h4>
        <div class="p-4 bg-muted/50 rounded-lg">
          <p
            class="text-sm text-muted-foreground whitespace-pre-wrap leading-relaxed"
          >
            {{ recipe.notes }}
          </p>
        </div>
      </div>

      <!-- Taste Notes -->
      <div v-if="recipe.taste_notes">
        <h4
          class="text-sm font-medium text-card-foreground uppercase tracking-wide mb-2"
        >
          Tasting Notes
        </h4>
        <div class="p-4 bg-amber-100/20 dark:bg-amber-900/20 rounded-lg">
          <p
            class="text-sm text-muted-foreground whitespace-pre-wrap leading-relaxed"
          >
            {{ recipe.taste_notes }}
          </p>
          <div v-if="recipe.taste_rating" class="mt-2 flex items-center">
            <span class="text-sm text-muted-foreground mr-2">Rating:</span>
            <div class="flex items-center">
              <div class="flex">
                <!-- Iconify puts fill="none" on the glyph's own path, so a plain
                     fill-current on the <svg> would not fill the star; the
                     descendant selector reaches the path itself. -->
                <Icon
                  v-for="i in 5"
                  :key="i"
                  name="lucide:star"
                  class="h-4 w-4"
                  :class="
                    i <= (recipe.taste_rating || 0)
                      ? 'text-yellow-400 [&_*]:fill-current'
                      : 'text-muted-foreground/30'
                  "
                />
              </div>
              <span class="ml-2 text-sm font-medium text-card-foreground"
                >{{ recipe.taste_rating }}/5</span
              >
            </div>
          </div>
        </div>
      </div>

      <!-- Carbonation Information -->
      <div v-if="recipe.carbonation_used">
        <h4
          class="text-sm font-medium text-card-foreground uppercase tracking-wide mb-2"
        >
          Carbonation
        </h4>
        <div class="p-3 bg-blue-100/20 dark:bg-blue-900/20 rounded-lg">
          <p class="text-sm text-muted-foreground">
            {{ recipe.carbonation_used }}
          </p>
        </div>
      </div>

      <!-- Recipe Statistics -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <!-- Gravity Information -->
        <div v-if="hasGravityInfo" class="space-y-2">
          <h4
            class="text-sm font-medium text-card-foreground uppercase tracking-wide"
          >
            Gravity
          </h4>
          <div
            class="p-3 bg-green-100/20 dark:bg-green-900/20 rounded-lg space-y-1"
          >
            <div
              v-if="recipe.est_og || recipe.og"
              class="flex justify-between text-sm"
            >
              <span class="text-muted-foreground">Original Gravity:</span>
              <span class="font-medium text-card-foreground">
                {{
                  recipe.display_og || formatGravity(recipe.og || recipe.est_og)
                }}
              </span>
            </div>
            <div
              v-if="recipe.est_fg || recipe.fg"
              class="flex justify-between text-sm"
            >
              <span class="text-muted-foreground">Final Gravity:</span>
              <span class="font-medium text-card-foreground">
                {{
                  recipe.display_fg || formatGravity(recipe.fg || recipe.est_fg)
                }}
              </span>
            </div>
            <div v-if="attenuation" class="flex justify-between text-sm">
              <span class="text-muted-foreground">Attenuation:</span>
              <span class="font-medium text-card-foreground"
                >{{ attenuation.toFixed(1) }}%</span
              >
            </div>
          </div>
        </div>

        <!-- Fermentation Information -->
        <div v-if="hasFermentationInfo" class="space-y-2">
          <h4
            class="text-sm font-medium text-card-foreground uppercase tracking-wide"
          >
            Fermentation
          </h4>
          <div
            class="p-3 bg-purple-100/20 dark:bg-purple-900/20 rounded-lg space-y-1"
          >
            <div
              v-if="recipe.fermentation_stages"
              class="flex justify-between text-sm"
            >
              <span class="text-muted-foreground">Stages:</span>
              <span class="font-medium text-card-foreground">{{
                recipe.fermentation_stages
              }}</span>
            </div>
            <div v-if="recipe.primary_age" class="flex justify-between text-sm">
              <span class="text-muted-foreground">Primary:</span>
              <span class="font-medium text-card-foreground">
                {{ plural(Number(recipe.primary_age), 'day') }}
                <span v-if="recipe.primary_temp || recipe.display_primary_temp">
                  @
                  {{
                    recipe.display_primary_temp || `${recipe.primary_temp}°C`
                  }}
                </span>
              </span>
            </div>
            <div
              v-if="recipe.secondary_age"
              class="flex justify-between text-sm"
            >
              <span class="text-muted-foreground">Secondary:</span>
              <span class="font-medium text-card-foreground">
                {{ plural(Number(recipe.secondary_age), 'day') }}
                <span
                  v-if="recipe.secondary_temp || recipe.display_secondary_temp"
                >
                  @
                  {{
                    recipe.display_secondary_temp ||
                    `${recipe.secondary_temp}°C`
                  }}
                </span>
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { plural } from '~/lib/plural'
import type { Recipe } from '~/types/recipe'

interface Props {
  recipe: Recipe
}

const props = defineProps<Props>()

// Check if we have gravity information
const hasGravityInfo = computed(() => {
  return (
    props.recipe.est_og ||
    props.recipe.og ||
    props.recipe.est_fg ||
    props.recipe.fg
  )
})

// Check if we have fermentation information
const hasFermentationInfo = computed(() => {
  return (
    props.recipe.fermentation_stages ||
    props.recipe.primary_age ||
    props.recipe.secondary_age
  )
})

// Calculate apparent attenuation
const attenuation = computed(() => {
  const og = props.recipe.og || props.recipe.est_og
  const fg = props.recipe.fg || props.recipe.est_fg

  if (og && fg && og > fg) {
    return ((og - fg) / (og - 1.0)) * 100
  }
  return null
})

// Format gravity values
const formatGravity = (gravity?: number) => {
  if (!gravity) return ''
  return gravity.toFixed(3)
}
</script>
