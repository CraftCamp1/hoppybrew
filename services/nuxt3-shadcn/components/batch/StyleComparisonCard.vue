<script setup lang="ts">
/**
 * Style comparison card for the batch planning phase (#20).
 *
 * Presentational: renders ABV/IBU/OG/EBC bars comparing the recipe's vitals
 * against the selected style's ranges. Extracted from the oversized
 * BatchPlanningPhase.vue (#66) — it takes its data via props and emits a single
 * `openSelector` event when the style chip is clicked.
 *
 * `figures` names the bars to draw; all four when not given. A cider has no
 * bitterness and no colour, so its batch page asks for ABV and OG only
 * (lib/beverageTypes.ts).
 */
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
} from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'

interface Range {
  min: number
  max: number
}

interface StyleGuide {
  abv: Range
  ibu: Range
  og: Range
  fg?: Range
  color?: Range
}

interface RecipeStats {
  abv: number
  ibu: number
  og: number
  fg?: number
  color: number
}

type StyleFigure = 'abv' | 'ibu' | 'og' | 'colour'

const props = withDefaults(
  defineProps<{
    recipeStats: RecipeStats
    styleGuide: StyleGuide
    styleName: string
    /** A viewer: the style is shown, not picked (#628). */
    readOnly?: boolean
    /** The card's icon: the drink's own. */
    icon?: string
    /** The bars to draw. */
    figures?: readonly StyleFigure[]
  }>(),
  { icon: 'mdi:beer', figures: () => ['abv', 'ibu', 'og', 'colour'] }
)
const shows = (figure: StyleFigure) => props.figures.includes(figure)

defineEmits<{ (e: 'openSelector'): void }>()

// Bar geometry (moved verbatim from BatchPlanningPhase.vue).
function getAbvBarLeft(): number {
  // Scale: 0-15% ABV mapped to 0-100%
  return (props.styleGuide.abv.min / 15) * 100
}
function getAbvBarWidth(): number {
  return ((props.styleGuide.abv.max - props.styleGuide.abv.min) / 15) * 100
}
function getIbuBarLeft(): number {
  // Scale: 0-100 IBU mapped to 0-100%
  return props.styleGuide.ibu.min
}
function getIbuBarWidth(): number {
  return props.styleGuide.ibu.max - props.styleGuide.ibu.min
}
function getOgBarLeft(): number {
  // Scale: 1.030-1.100 mapped to 0-100%
  return ((props.styleGuide.og.min - 1.03) / 0.07) * 100
}
function getOgBarWidth(): number {
  return ((props.styleGuide.og.max - props.styleGuide.og.min) / 0.07) * 100
}
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <div class="flex items-center justify-between">
        <CardTitle class="flex items-center gap-2 text-base">
          <Icon :name="icon" class="h-5 w-5 text-amber-600" />
          Style
        </CardTitle>
        <Badge v-if="readOnly" variant="outline" class="text-xs">
          {{ styleName }}
        </Badge>
        <button
          v-else
          class="flex items-center gap-2 px-2 py-1 rounded-md hover:bg-muted transition-colors cursor-pointer"
          @click="$emit('openSelector')"
        >
          <Badge variant="outline" class="text-xs">
            {{ styleName }}
          </Badge>
          <Icon name="lucide:chevron-right" class="h-4 w-4 text-muted-foreground" />
        </button>
      </div>
    </CardHeader>
    <CardContent class="space-y-2">
      <!-- ABV -->
      <div v-if="shows('abv')" class="flex items-center gap-2">
        <span class="text-sm text-muted-foreground w-10">ABV</span>
        <div class="relative flex-1 h-5 bg-gray-200 dark:bg-gray-700 rounded overflow-hidden">
          <div
            class="absolute h-full bg-amber-400/60 dark:bg-amber-500/50"
            :style="{ left: `${getAbvBarLeft()}%`, width: `${getAbvBarWidth()}%` }"
          ></div>
          <div
            class="absolute w-2 h-full bg-amber-600 dark:bg-amber-400 rounded-sm shadow-md"
            :style="{ left: `calc(${Math.min(recipeStats.abv * 10, 98)}% - 4px)` }"
          ></div>
          <span class="absolute left-1 top-0.5 text-[10px] font-medium text-gray-600 dark:text-gray-300">{{ styleGuide.abv.min.toFixed(1) }}%</span>
          <span class="absolute right-1 top-0.5 text-[10px] font-medium text-gray-600 dark:text-gray-300">{{ styleGuide.abv.max.toFixed(1) }}%</span>
        </div>
        <span class="text-sm font-semibold w-14 text-right">{{ recipeStats.abv }}%</span>
      </div>

      <!-- IBU -->
      <div v-if="shows('ibu')" class="flex items-center gap-2">
        <span class="text-sm text-muted-foreground w-10">IBU</span>
        <div class="relative flex-1 h-5 bg-gray-200 dark:bg-gray-700 rounded overflow-hidden">
          <div
            class="absolute h-full bg-green-400/60 dark:bg-green-500/50"
            :style="{ left: `${getIbuBarLeft()}%`, width: `${getIbuBarWidth()}%` }"
          ></div>
          <div
            class="absolute w-2 h-full bg-green-600 dark:bg-green-400 rounded-sm shadow-md"
            :style="{ left: `calc(${Math.min(recipeStats.ibu, 98)}% - 4px)` }"
          ></div>
          <span class="absolute left-1 top-0.5 text-[10px] font-medium text-gray-600 dark:text-gray-300">{{ styleGuide.ibu.min }}</span>
          <span class="absolute right-1 top-0.5 text-[10px] font-medium text-gray-600 dark:text-gray-300">{{ styleGuide.ibu.max }}</span>
        </div>
        <span class="text-sm font-semibold w-14 text-right">{{ recipeStats.ibu }}</span>
      </div>

      <!-- OG -->
      <div v-if="shows('og')" class="flex items-center gap-2">
        <span class="text-sm text-muted-foreground w-10">OG</span>
        <div class="relative flex-1 h-5 bg-gray-200 dark:bg-gray-700 rounded overflow-hidden">
          <div
            class="absolute h-full bg-blue-400/60 dark:bg-blue-500/50"
            :style="{ left: `${getOgBarLeft()}%`, width: `${getOgBarWidth()}%` }"
          ></div>
          <div
            class="absolute w-2 h-full bg-blue-600 dark:bg-blue-400 rounded-sm shadow-md"
            :style="{ left: `calc(${Math.min((recipeStats.og - 1) * 1000, 98)}% - 4px)` }"
          ></div>
          <span class="absolute left-1 top-0.5 text-[10px] font-medium text-gray-600 dark:text-gray-300">{{ styleGuide.og?.min?.toFixed(3) || '1.030' }}</span>
          <span class="absolute right-1 top-0.5 text-[10px] font-medium text-gray-600 dark:text-gray-300">{{ styleGuide.og?.max?.toFixed(3) || '1.100' }}</span>
        </div>
        <span class="text-sm font-semibold w-14 text-right">{{ recipeStats.og }}</span>
      </div>

      <!-- Color (EBC) -->
      <div v-if="shows('colour')" class="flex items-center gap-2">
        <span class="text-sm text-muted-foreground w-10">EBC</span>
        <div
          class="relative flex-1 h-5 rounded overflow-hidden"
          :style="{ background: 'linear-gradient(to right, #f8e473, #d4a017, #8b4513, #3d1c00)' }"
        >
          <div
            class="absolute w-2 h-full bg-white dark:bg-gray-200 rounded-sm shadow-md border border-gray-400"
            :style="{ left: `calc(${Math.min(recipeStats.color * 2, 98)}% - 4px)` }"
          ></div>
          <span class="absolute left-1 top-0.5 text-[10px] font-medium text-amber-900">0</span>
          <span class="absolute right-1 top-0.5 text-[10px] font-medium text-amber-100">50+</span>
        </div>
        <span class="text-sm font-semibold w-14 text-right">{{ recipeStats.color }}</span>
      </div>
    </CardContent>
  </Card>
</template>
