<script setup lang="ts">
/**
 * The style list as a table: select boxes, a colour swatch on the full SRM
 * scale, sortable Style / ABV / IBU / colour columns and the source badge
 * (a click filters by that source). Extracted from
 * pages/beer-styles/index.vue (#66); the sort and the selection are events.
 *
 * A figure the style's drink does not have (IBU and colour, for a cider) is
 * "N/A", and its swatch is the drink's icon: the swatch of a style with no
 * colour figures shows the whole scale, which a cider is not. While the list
 * holds more than one drink (`showBeverage`), each row carries the badge of
 * the recipe and batch lists.
 */
import BeverageTypeBadge from '@/components/BeverageTypeBadge.vue'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { formatStyleColourRange, fullSrmGradient as buildFullSrmGradient, styleColourRangePosition } from '@/composables/beerStyleColour'
import { displayStyleCode, formatStyleGravityRange, formatStyleRange, styleSourceAbbrFor, styleSourceColorFor, styleSourceNameFor, type BeerStyleSortKey, type BeerStyleSortOrder } from '@/composables/beerStyleList'
import { beverageHasFigure, beverageTypeDefinition } from '@/lib/beverageTypes'
import type { BeerStyle, StyleGuidelineSource } from '~/types/beer-style'

withDefaults(
  defineProps<{
    styles: BeerStyle[]
    sources: StyleGuidelineSource[]
    colorUnit: string
    sortBy: BeerStyleSortKey
    sortOrder: BeerStyleSortOrder
    selectAll: boolean
    isSelected: (id: number) => boolean
    /** The list holds more than one drink, so each row names its own. */
    showBeverage?: boolean
  }>(),
  { showBeverage: false }
)

/** What a cell says for a figure the style's drink does not have: the words a style with no value gets. */
const NOT_A_FIGURE = 'N/A'
const emit = defineEmits<{
  open: [id: number]
  'filter-source': [id: number | null | undefined]
  sort: [field: BeerStyleSortKey]
  'toggle-all': []
  toggle: [id: number]
}>()

// Full SRM scale gradient (1-40)
const fullSrmGradient = buildFullSrmGradient()
</script>

<template>
  <Card>
    <CardContent class="pt-4">
      <div class="overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead class="w-[40px]">
                <Checkbox :checked="selectAll" @update:checked="emit('toggle-all')" />
              </TableHead>
              <TableHead class="w-[60px]">Color</TableHead>
              <TableHead class="cursor-pointer" @click="emit('sort', 'name')">
                Style
                <Icon v-if="sortBy === 'name'" :name="sortOrder === 'asc' ? 'lucide:chevron-up' : 'lucide:chevron-down'" class="w-4 h-4 inline ml-1" />
              </TableHead>
              <TableHead>Source</TableHead>
              <TableHead class="text-center">OG</TableHead>
              <TableHead class="text-center">FG</TableHead>
              <TableHead class="cursor-pointer text-center" @click="emit('sort', 'abv')">
                ABV
                <Icon v-if="sortBy === 'abv'" :name="sortOrder === 'asc' ? 'lucide:chevron-up' : 'lucide:chevron-down'" class="w-4 h-4 inline ml-1" />
              </TableHead>
              <TableHead class="cursor-pointer text-center" @click="emit('sort', 'ibu')">
                IBU
                <Icon v-if="sortBy === 'ibu'" :name="sortOrder === 'asc' ? 'lucide:chevron-up' : 'lucide:chevron-down'" class="w-4 h-4 inline ml-1" />
              </TableHead>
              <TableHead class="cursor-pointer text-center" @click="emit('sort', 'color')">
                {{ colorUnit.toUpperCase() }}
                <Icon v-if="sortBy === 'color'" :name="sortOrder === 'asc' ? 'lucide:chevron-up' : 'lucide:chevron-down'" class="w-4 h-4 inline ml-1" />
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow v-for="style in styles" :key="style.id" class="cursor-pointer hover:bg-muted/50" :class="{ 'bg-muted/30': isSelected(style.id) }" @click="emit('open', style.id)">
              <TableCell @click.stop>
                <Checkbox :checked="isSelected(style.id)" @update:checked="() => emit('toggle', style.id)" />
              </TableCell>
              <TableCell>
                <!-- Color swatch with full scale and range indicator -->
                <div v-if="beverageHasFigure(style.beverage_type, 'colour')" class="w-12 h-8 rounded-md border relative overflow-hidden" :style="{ background: fullSrmGradient }" :title="formatStyleColourRange(style, colorUnit)">
                  <div class="absolute inset-y-0 left-0 bg-background/70" :style="{ width: styleColourRangePosition(style).start + '%' }" />
                  <div class="absolute inset-y-0 right-0 bg-background/70" :style="{ width: 100 - styleColourRangePosition(style).end + '%' }" />
                </div>
                <!-- A drink with no colour figure: its icon, not a scale -->
                <div
                  v-else class="flex h-8 w-12 items-center justify-center rounded-md border bg-muted/50 text-muted-foreground"
                  :title="beverageTypeDefinition(style.beverage_type).label" data-testid="style-beverage-icon">
                  <Icon :name="beverageTypeDefinition(style.beverage_type).icon" class="h-5 w-5" aria-hidden="true" />
                </div>
              </TableCell>
              <TableCell>
                <div>
                  <div class="font-medium">
                    {{ style.name }}
                    <BeverageTypeBadge v-if="showBeverage" :type="style.beverage_type" class="ml-1 font-normal" />
                  </div>
                  <div class="text-xs text-muted-foreground">
                    <span v-if="displayStyleCode(style)">{{ displayStyleCode(style) }}</span>
                    <span v-if="displayStyleCode(style) && style.subcategory"> · </span>
                    <span v-if="style.subcategory">{{ style.subcategory }}</span>
                  </div>
                </div>
              </TableCell>
              <TableCell @click.stop>
                <Badge
                  :class="styleSourceColorFor(sources, style.guideline_source_id)"
                  class="text-white text-xs cursor-pointer hover:opacity-80 transition-opacity"
                  :title="'Filter by ' + styleSourceNameFor(sources, style.guideline_source_id)"
                  @click="emit('filter-source', style.guideline_source_id)"
                >
                  {{ styleSourceAbbrFor(sources, style.guideline_source_id) }}
                </Badge>
              </TableCell>
              <TableCell class="text-center text-sm">
                {{ formatStyleGravityRange(style.og_min, style.og_max) }}
              </TableCell>
              <TableCell class="text-center text-sm">
                {{ formatStyleGravityRange(style.fg_min, style.fg_max) }}
              </TableCell>
              <TableCell class="text-center text-sm">
                {{ formatStyleRange(style.abv_min, style.abv_max, '%') }}
              </TableCell>
              <TableCell class="text-center text-sm">
                <template v-if="beverageHasFigure(style.beverage_type, 'ibu')">{{ formatStyleRange(style.ibu_min, style.ibu_max) }}</template>
                <span v-else class="text-muted-foreground" data-testid="style-no-ibu">{{ NOT_A_FIGURE }}</span>
              </TableCell>
              <TableCell class="text-center text-sm">
                <template v-if="beverageHasFigure(style.beverage_type, 'colour')">{{ formatStyleColourRange(style, colorUnit) }}</template>
                <span v-else class="text-muted-foreground" data-testid="style-no-colour">{{ NOT_A_FIGURE }}</span>
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </div>
    </CardContent>
  </Card>
</template>
