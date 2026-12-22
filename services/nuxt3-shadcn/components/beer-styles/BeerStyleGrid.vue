<script setup lang="ts">
/**
 * The style list as cards: a glass in the style's colour, the name, code and
 * subcategory, the source badge (a click filters by that source) and the
 * ABV / IBU / colour ranges. Extracted from pages/beer-styles/index.vue
 * (#66).
 *
 * A style of a drink that has no colour figure (a cider) shows the drink's
 * icon where a beer shows its glass, because a glass with no colour is drawn
 * grey. While the list holds more than one drink (`showBeverage`), every card
 * says which it is with the badge of the recipe and batch lists.
 *
 * 2.1.1: a range the style has no value for is left out rather than shown
 * as "N/A" (several BA styles have none), and a long name wraps instead of
 * being cut off, with the whole name as the card's tooltip as well.
 */
import BeerGlass from '@/components/BeerGlass.vue'
import BeverageTypeBadge from '@/components/BeverageTypeBadge.vue'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { averageSrmColour, formatStyleColourRange } from '@/composables/beerStyleColour'
import { beerGlassType, displayStyleCode, formatStyleRange, hasStyleRange, styleSourceAbbrFor, styleSourceColorFor, styleSourceNameFor } from '@/composables/beerStyleList'
import { beverageHasFigure, beverageTypeDefinition } from '@/lib/beverageTypes'
import type { BeerStyle, StyleGuidelineSource } from '~/types/beer-style'

withDefaults(
  defineProps<{
    styles: BeerStyle[]
    sources: StyleGuidelineSource[]
    colorUnit: string
    isSelected: (id: number) => boolean
    /** The list holds more than one drink, so each card names its own. */
    showBeverage?: boolean
  }>(),
  { showBeverage: false }
)
const emit = defineEmits<{
  open: [id: number]
  'filter-source': [id: number | null | undefined]
}>()

// A figure the style's drink does not have is never shown, whatever the row
// holds: a cider has no IBU and no colour.
const hasColour = (style: BeerStyle) =>
  beverageHasFigure(style.beverage_type, 'colour') && formatStyleColourRange(style, 'srm') !== 'N/A'
const hasIbu = (style: BeerStyle) =>
  beverageHasFigure(style.beverage_type, 'ibu') && hasStyleRange(style.ibu_min, style.ibu_max)
const hasAnyRange = (style: BeerStyle) =>
  hasStyleRange(style.abv_min, style.abv_max) || hasIbu(style) || hasColour(style)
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
          <!-- Beer Glass Icon; the drink's own icon for one without a colour -->
          <div class="shrink-0">
            <BeerGlass
              v-if="beverageHasFigure(style.beverage_type, 'colour')"
              :glass-type="beerGlassType(style.name, style.subcategory)" :fill-color="averageSrmColour(style)" :size="48" />
            <span
              v-else class="flex h-12 w-12 items-center justify-center rounded-md bg-muted/50 text-muted-foreground"
              data-testid="style-beverage-icon">
              <Icon :name="beverageTypeDefinition(style.beverage_type).icon" class="h-7 w-7" aria-hidden="true" />
            </span>
          </div>
          <div class="flex-1 min-w-0">
            <CardTitle class="text-sm font-medium leading-tight break-words" :title="style.name">{{ style.name }}</CardTitle>
            <div class="flex items-center gap-2 mt-1">
              <span v-if="displayStyleCode(style)" class="text-xs text-muted-foreground">{{ displayStyleCode(style) }}</span>
              <span v-if="style.subcategory" class="text-xs text-muted-foreground truncate">{{ style.subcategory }}</span>
            </div>
          </div>
          <div class="flex shrink-0 flex-col items-end gap-1">
            <Badge
              :class="styleSourceColorFor(sources, style.guideline_source_id)"
              class="text-white text-[10px] cursor-pointer hover:opacity-80 transition-opacity"
              :title="'Filter by ' + styleSourceNameFor(sources, style.guideline_source_id)"
              @click.stop="emit('filter-source', style.guideline_source_id)"
            >
              {{ styleSourceAbbrFor(sources, style.guideline_source_id) }}
            </Badge>
            <BeverageTypeBadge v-if="showBeverage" :type="style.beverage_type" />
          </div>
        </div>
      </CardHeader>

      <CardContent class="pt-0 px-4 pb-3">
        <!-- Compact stats row -->
        <div v-if="hasAnyRange(style)" class="flex justify-between gap-2 text-xs text-muted-foreground" data-testid="style-ranges">
          <span v-if="hasStyleRange(style.abv_min, style.abv_max)">{{ formatStyleRange(style.abv_min, style.abv_max, '%') }} ABV</span>
          <span v-if="hasIbu(style)">{{ formatStyleRange(style.ibu_min, style.ibu_max) }} IBU</span>
          <span v-if="hasColour(style)">{{ formatStyleColourRange(style, colorUnit) }}</span>
        </div>
      </CardContent>
    </Card>
  </div>
</template>
