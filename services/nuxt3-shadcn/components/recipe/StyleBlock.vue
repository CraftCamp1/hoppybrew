<template>
  <div
    v-if="styleProfile || styleGuideline"
    class="bg-card rounded-lg border border-border p-6 shadow-sm"
  >
    <div class="flex items-center justify-between mb-4">
      <h3 class="text-lg font-semibold text-card-foreground">
        Style Targets
      </h3>
      <span v-if="styleProfile?.name" class="text-sm font-medium text-muted-foreground">
        {{ styleProfile.name }}
      </span>
    </div>

    <!-- Style Range Visualization (Brewfather-style) -->
    <div v-if="styleGuideline" class="space-y-4">
      <!-- OG Range Bar -->
      <div v-if="styleGuideline.og_min || styleGuideline.og_max" class="space-y-1">
        <div class="flex items-center justify-between text-sm">
          <span class="font-medium text-card-foreground">OG</span>
          <span class="text-muted-foreground">
            {{ formatRange(styleGuideline.og_min, styleGuideline.og_max, 'gravity') }}
          </span>
        </div>
        <div class="relative h-6 bg-muted rounded-full overflow-hidden">
          <!-- Style range indicator -->
          <div
            class="absolute h-full bg-green-500/30 dark:bg-green-500/40"
            :style="getRangeStyle(styleGuideline.og_min || 1.030, styleGuideline.og_max || 1.100, scales.og)"
          ></div>
          <!-- Recipe value marker -->
          <div
            v-if="recipeOG"
            class="absolute top-1/2 -translate-x-1/2 -translate-y-1/2 w-3 h-3 rounded-full border-2 border-white shadow-md"
            :class="isInRange(recipeOG, styleGuideline.og_min, styleGuideline.og_max) ? 'bg-green-500' : 'bg-red-500'"
            :style="getMarkerStyle(recipeOG, scales.og)"
          ></div>
        </div>
        <div v-if="recipeOG" class="text-xs text-right" :class="isInRange(recipeOG, styleGuideline.og_min, styleGuideline.og_max) ? 'text-green-600' : 'text-red-600'">
          Recipe: {{ recipeOG.toFixed(3) }}
        </div>
      </div>

      <!-- FG Range Bar -->
      <div v-if="styleGuideline.fg_min || styleGuideline.fg_max" class="space-y-1">
        <div class="flex items-center justify-between text-sm">
          <span class="font-medium text-card-foreground">FG</span>
          <span class="text-muted-foreground">
            {{ formatRange(styleGuideline.fg_min, styleGuideline.fg_max, 'gravity') }}
          </span>
        </div>
        <div class="relative h-6 bg-muted rounded-full overflow-hidden">
          <div
            class="absolute h-full bg-green-500/30 dark:bg-green-500/40"
            :style="getRangeStyle(styleGuideline.fg_min || 1.000, styleGuideline.fg_max || 1.030, scales.fg)"
          ></div>
          <div
            v-if="recipeFG"
            class="absolute top-1/2 -translate-x-1/2 -translate-y-1/2 w-3 h-3 rounded-full border-2 border-white shadow-md"
            :class="isInRange(recipeFG, styleGuideline.fg_min, styleGuideline.fg_max) ? 'bg-green-500' : 'bg-red-500'"
            :style="getMarkerStyle(recipeFG, scales.fg)"
          ></div>
        </div>
        <div v-if="recipeFG" class="text-xs text-right" :class="isInRange(recipeFG, styleGuideline.fg_min, styleGuideline.fg_max) ? 'text-green-600' : 'text-red-600'">
          Recipe: {{ recipeFG.toFixed(3) }}
        </div>
      </div>

      <!-- ABV Range Bar -->
      <div v-if="styleGuideline.abv_min || styleGuideline.abv_max" class="space-y-1">
        <div class="flex items-center justify-between text-sm">
          <span class="font-medium text-card-foreground">ABV</span>
          <span class="text-muted-foreground">
            {{ formatRange(styleGuideline.abv_min, styleGuideline.abv_max, 'percent') }}
          </span>
        </div>
        <div class="relative h-6 bg-muted rounded-full overflow-hidden">
          <div
            class="absolute h-full bg-blue-500/30 dark:bg-blue-500/40"
            :style="getRangeStyle(styleGuideline.abv_min || 0, styleGuideline.abv_max || 15, scales.abv)"
          ></div>
          <div
            v-if="recipeABV"
            class="absolute top-1/2 -translate-x-1/2 -translate-y-1/2 w-3 h-3 rounded-full border-2 border-white shadow-md"
            :class="isInRange(recipeABV, styleGuideline.abv_min, styleGuideline.abv_max) ? 'bg-blue-500' : 'bg-red-500'"
            :style="getMarkerStyle(recipeABV, scales.abv)"
          ></div>
        </div>
        <div v-if="recipeABV" class="text-xs text-right" :class="isInRange(recipeABV, styleGuideline.abv_min, styleGuideline.abv_max) ? 'text-blue-600 dark:text-blue-400' : 'text-red-600 dark:text-red-400'">
          Recipe: {{ recipeABV.toFixed(1) }}%
        </div>
      </div>

      <!-- IBU Range Bar -->
      <div v-if="styleGuideline.ibu_min || styleGuideline.ibu_max" class="space-y-1">
        <div class="flex items-center justify-between text-sm">
          <span class="font-medium text-card-foreground">IBU</span>
          <span class="text-muted-foreground">
            {{ formatRange(styleGuideline.ibu_min, styleGuideline.ibu_max, 'number') }}
          </span>
        </div>
        <div class="relative h-6 bg-muted rounded-full overflow-hidden">
          <div
            class="absolute h-full bg-amber-500/30 dark:bg-amber-500/40"
            :style="getRangeStyle(styleGuideline.ibu_min || 0, styleGuideline.ibu_max || 100, scales.ibu)"
          ></div>
          <div
            v-if="recipeIBU"
            class="absolute top-1/2 -translate-x-1/2 -translate-y-1/2 w-3 h-3 rounded-full border-2 border-white shadow-md"
            :class="isInRange(recipeIBU, styleGuideline.ibu_min, styleGuideline.ibu_max) ? 'bg-amber-500' : 'bg-red-500'"
            :style="getMarkerStyle(recipeIBU, scales.ibu)"
          ></div>
        </div>
        <div v-if="recipeIBU" class="text-xs text-right" :class="isInRange(recipeIBU, styleGuideline.ibu_min, styleGuideline.ibu_max) ? 'text-amber-600' : 'text-red-600'">
          Recipe: {{ recipeIBU.toFixed(0) }}
        </div>
      </div>

      <!-- SRM/Color Range Bar -->
      <div v-if="styleGuideline.srm_min || styleGuideline.srm_max" class="space-y-1">
        <div class="flex items-center justify-between text-sm">
          <span class="font-medium text-card-foreground">Color (SRM)</span>
          <span class="text-muted-foreground">
            {{ formatRange(styleGuideline.srm_min, styleGuideline.srm_max, 'number') }}
          </span>
        </div>
        <div class="relative h-6 bg-gradient-to-r from-yellow-200 via-amber-500 to-stone-900 rounded-full overflow-hidden">
          <div
            class="absolute h-full border-2 border-white/50"
            :style="getRangeStyle(styleGuideline.srm_min || 0, styleGuideline.srm_max || 40, scales.srm)"
          ></div>
          <div
            v-if="recipeSRM"
            class="absolute top-1/2 -translate-x-1/2 -translate-y-1/2 w-3 h-3 rounded-full border-2 border-white shadow-md"
            :class="isInRange(recipeSRM, styleGuideline.srm_min, styleGuideline.srm_max) ? 'bg-white' : 'bg-red-500'"
            :style="getMarkerStyle(recipeSRM, scales.srm)"
          ></div>
        </div>
        <div v-if="recipeSRM" class="text-xs text-right" :class="isInRange(recipeSRM, styleGuideline.srm_min, styleGuideline.srm_max) ? 'text-orange-600' : 'text-red-600'">
          Recipe: {{ recipeSRM.toFixed(1) }} SRM
        </div>
      </div>
    </div>

    <!-- Style Profile Details (collapsible) -->
    <details v-if="styleProfile?.description || styleGuideline?.profile" class="mt-4">
      <summary class="cursor-pointer text-sm font-medium text-muted-foreground hover:text-card-foreground">
        Style Description
      </summary>
      <div class="mt-2 p-3 bg-muted/50 rounded-lg text-sm text-muted-foreground leading-relaxed">
        <p v-if="styleProfile?.description">{{ styleProfile.description }}</p>
        <p v-if="styleGuideline?.profile" :class="{ 'mt-2': styleProfile?.description }">
          {{ styleGuideline.profile }}
        </p>
      </div>
    </details>
  </div>
</template>

<script setup lang="ts">
interface StyleProfile {
  name?: string
  category?: string
  description?: string
}

interface StyleGuideline {
  og_min?: number
  og_max?: number
  fg_min?: number
  fg_max?: number
  ibu_min?: number
  ibu_max?: number
  srm_min?: number
  srm_max?: number
  abv_min?: number
  abv_max?: number
  profile?: string
}

interface Props {
  styleProfile?: StyleProfile
  styleGuideline?: StyleGuideline
  recipeOG?: number
  recipeFG?: number
  recipeABV?: number
  recipeIBU?: number
  recipeSRM?: number
}

const props = defineProps<Props>()

/** The two ends of a bar. */
type Scale = [min: number, max: number]

/**
 * The usual scale, made longer where the style's range or the recipe lies
 * outside it, with a little room so that the marker stays on the bar. Cutting
 * them off at the edge would show a value that is not there.
 */
const scaleFor = ([min, max]: Scale, ...values: (number | null | undefined)[]): Scale => {
  const room = (max - min) * 0.04
  const known = values.filter((value): value is number => typeof value === 'number' && value > 0)
  const low = Math.min(...known)
  const high = Math.max(...known)
  return [low < min ? low - room : min, high > max ? high + room : max]
}

const scales = computed(() => {
  const style = props.styleGuideline ?? {}
  return {
    og: scaleFor([1.02, 1.12], style.og_min, style.og_max, props.recipeOG),
    fg: scaleFor([0.995, 1.04], style.fg_min, style.fg_max, props.recipeFG),
    abv: scaleFor([0, 15], style.abv_min, style.abv_max, props.recipeABV),
    ibu: scaleFor([0, 120], style.ibu_min, style.ibu_max, props.recipeIBU),
    srm: scaleFor([0, 40], style.srm_min, style.srm_max, props.recipeSRM),
  }
})

/** Where a value sits on a scale, in percent. */
const at = (value: number, [min, max]: Scale) =>
  Math.min(100, Math.max(0, ((value - min) / (max - min)) * 100))

const getRangeStyle = (min: number, max: number, scale: Scale) => ({
  left: `${at(min, scale)}%`,
  width: `${Math.max(0, at(max, scale) - at(min, scale))}%`,
})

const getMarkerStyle = (value: number, scale: Scale) => ({ left: `${at(value, scale)}%` })

// Check if a value is within the style range
const isInRange = (value: number, min?: number, max?: number): boolean => {
  if (min !== undefined && value < min) return false
  if (max !== undefined && value > max) return false
  return true
}

// Format range values
const formatRange = (
  min?: number,
  max?: number,
  type: 'gravity' | 'number' | 'percent' = 'number'
) => {
  if (!min && !max) return 'Not specified'

  if (min && max) {
    switch (type) {
      case 'gravity':
        return `${min.toFixed(3)} - ${max.toFixed(3)}`
      case 'percent':
        return `${min.toFixed(1)}% - ${max.toFixed(1)}%`
      default:
        return `${min.toFixed(0)} - ${max.toFixed(0)}`
    }
  } else if (min) {
    const prefix =
      type === 'percent'
        ? `${min.toFixed(1)}%`
        : min.toFixed(type === 'gravity' ? 3 : 0)
    return `${prefix}+`
  } else if (max) {
    const suffix =
      type === 'percent'
        ? `${max.toFixed(1)}%`
        : max.toFixed(type === 'gravity' ? 3 : 0)
    return `Up to ${suffix}`
  }

  return 'Not specified'
}
</script>
