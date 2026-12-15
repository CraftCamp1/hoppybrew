<script setup lang="ts">
/**
 * The beer-style list as cards: a glass in the style's colour, the name,
 * code and subcategory, the source badge (a click filters by that source) and
 * the ABV / IBU / colour ranges. Extracted from pages/beer-styles/index.vue
 * (#66).
 *
 * 2.1.1: a range the style has no value for is left out rather than shown
 * as "N/A" (several BA styles have none), and a long name wraps instead of
 * being cut off, with the whole name as the card's tooltip as well.
 */
import BeerGlass from '@/components/BeerGlass.vue'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { averageSrmColour, formatStyleColourRange } from '@/composables/beerStyleColour'
import { beerGlassType, displayStyleCode, formatStyleRange, hasStyleRange, styleSourceAbbrFor, styleSourceColorFor, styleSourceNameFor } from '@/composables/beerStyleList'
import type { BeerStyle, StyleGuidelineSource } from '~/types/beer-style'

defineProps<{
  styles: BeerStyle[]
  sources: StyleGuidelineSource[]
  colorUnit: string
  isSelected: (id: number) => boolean
}>()
const emit = defineEmits<{
  open: [id: number]
  'filter-source': [id: number | null | undefined]
}>()

const hasColour = (style: BeerStyle) => formatStyleColourRange(style, 'srm') !== 'N/A'
const hasAnyRange = (style: BeerStyle) =>
  hasStyleRange(style.abv_min, style.abv_max) || hasStyleRange(style.ibu_min, style.ibu_max) || hasColour(style)
</script>

<template>
  <div class="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
    <Card
      v-for="style in styles"
      :key="style.id"
      class="cursor-pointer hover:border-primary/50 hover:shadow-md transition-all overflow-hidden"
      :class="{ 'border-primary bg-muted/30': isSelected(style.id) }"
      @click="emit('open', style.id)"
    >
      <CardHeader class="py-3 px-4">
        <div class="flex items-start justify-between gap-2">
          <!-- Beer Glass Icon -->
          <div class="shrink-0">
            <BeerGlass :glass-type="beerGlassType(style.name, style.subcategory)" :fill-color="averageSrmColour(style)" :size="48" />
          </div>
          <div class="flex-1 min-w-0">
            <CardTitle class="text-sm font-medium leading-tight break-words" :title="style.name">{{ style.name }}</CardTitle>
            <div class="flex items-center gap-2 mt-1">
              <span v-if="displayStyleCode(style)" class="text-xs text-muted-foreground">{{ displayStyleCode(style) }}</span>
              <span v-if="style.subcategory" class="text-xs text-muted-foreground truncate">{{ style.subcategory }}</span>
            </div>
          </div>
          <Badge
            :class="styleSourceColorFor(sources, style.guideline_source_id)"
            class="text-white text-[10px] shrink-0 cursor-pointer hover:opacity-80 transition-opacity"
            :title="'Filter by ' + styleSourceNameFor(sources, style.guideline_source_id)"
            @click.stop="emit('filter-source', style.guideline_source_id)"
          >
            {{ styleSourceAbbrFor(sources, style.guideline_source_id) }}
          </Badge>
        </div>
      </CardHeader>

      <CardContent class="pt-0 px-4 pb-3">
        <!-- Compact stats row -->
        <div v-if="hasAnyRange(style)" class="flex justify-between gap-2 text-xs text-muted-foreground" data-testid="style-ranges">
          <span v-if="hasStyleRange(style.abv_min, style.abv_max)">{{ formatStyleRange(style.abv_min, style.abv_max, '%') }} ABV</span>
          <span v-if="hasStyleRange(style.ibu_min, style.ibu_max)">{{ formatStyleRange(style.ibu_min, style.ibu_max) }} IBU</span>
          <span v-if="hasColour(style)">{{ formatStyleColourRange(style, colorUnit) }}</span>
        </div>
      </CardContent>
    </Card>
  </div>
</template>
