<script setup lang="ts">
import { computed } from 'vue'
import { plural } from '~/lib/plural'
/**
 * The Fermentables card of the planning phase (#23): amounts, share of the
 * grist, colour, what is on hand and on order, and the shopping-list actions.
 *
 * Extracted from BatchPlanningPhase.vue (#66). The rows belong to
 * `useBatchIngredientRows` in the parent and come in as `v-model:rows`: the
 * amount inputs edit a row in place, exactly as they did before the split.
 * Everything else is an event for the parent: `amount-input` (the input's
 * own handler, which re-derives the percentages), `amount-commit` (the box
 * was left with a new value: the parent saves it, #604), `pair`, `order`,
 * `remove-order`, `quick-mark`, `quick-unmark`.
 *
 * A must (`must`, for a cider batch: lib/beverageTypes.ts) is the same table
 * read differently, like the recipe page's block (`lib/must.ts`). A juice row
 * is litres and shows its gravity; a weighed row shows the share of it that
 * is sugar; the share of the grist and the malt colour have no column.
 * `sources` are the batch's own fermentable rows, which say which row is
 * which. Stock and the shopping list count kilograms of malt, so a litre row
 * has neither: its on-hand, status and action cells are empty.
 */
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import type { FermentablePlanningRow } from '@/composables/useBatchIngredientRows'
import { storedColourToEbc } from '@/lib/colour'
import { PRESERVATIVE_WARNING, isLitres, type BatchMustRow } from '@/lib/must'

const props = withDefaults(
  defineProps<{
    /** Total grain weight in kg, already formatted. */
    weight: string
    needShoppingCount: number
    onOrderCount: number
    /** A viewer: the amounts are shown, not edited (the API refuses the write). */
    readOnly?: boolean
    /** The rows are a must: juice in litres, sugar and sweeteners by weight. */
    must?: boolean
    title?: string
    /** The batch's `inventory_fermentables`, read for a must's row details. */
    sources?: readonly BatchMustRow[] | null
  }>(),
  { must: false, title: 'Fermentables', sources: null }
)

const rows = defineModel<FermentablePlanningRow[]>('rows', { required: true })

const emit = defineEmits<{
  'amount-input': [idx: number, event: Event]
  'amount-commit': [idx: number, event: Event]
  /** The "on order" box was left with a new amount (#628). */
  'order-amount-commit': [idx: number, event: Event]
  pair: [name: string, type: string, currentProductId: number | undefined]
  order: [idx: number]
  'remove-order': [idx: number]
  'quick-mark': [idx: number]
  'quick-unmark': [idx: number]
}>()

// A must's row details, from the batch's own row of the same id.
const sourceOf = (ferm: FermentablePlanningRow): BatchMustRow | undefined =>
  props.must && ferm.batch_item_id != null
    ? (props.sources ?? []).find((row) => row.id != null && Number(row.id) === ferm.batch_item_id)
    : undefined
/** A juice: measured in litres, with no stock or shopping list behind it. */
const inLitres = (ferm: FermentablePlanningRow) => {
  const source = sourceOf(ferm)
  return !!source && isLitres(source)
}
const unitOf = (ferm: FermentablePlanningRow) => (inLitres(ferm) ? 'L' : 'kg')
/** "SG 1.050" for a juice, "100% sugar" for what is weighed. */
const strengthOf = (ferm: FermentablePlanningRow) => {
  const source = sourceOf(ferm)
  if (!source) return '—'
  if (isLitres(source)) return source.potential ? `SG ${source.potential.toFixed(3)}` : '—'
  return source.yield_ ? `${source.yield_}% sugar` : '—'
}
/** "20 L juice + 1 kg weighed": a must's total is two amounts. */
const mustTotal = computed(() => {
  let litres = 0
  let kg = 0
  for (const ferm of rows.value) {
    if (inLitres(ferm)) litres += Number(ferm.amount) || 0
    else kg += Number(ferm.amount) || 0
  }
  const parts = []
  if (litres > 0) parts.push(`${Number(litres.toFixed(2))} L`)
  if (kg > 0) parts.push(`${Number(kg.toFixed(2))} kg`)
  return parts.join(' + ') || '0 L'
})

// Get stock text color class
const getStockClass = (ferm: FermentablePlanningRow) => {
  if (ferm.stockAmount >= ferm.amount) {
    return 'text-green-600 dark:text-green-400'
  }
  if (ferm.onOrder && (ferm.stockAmount + ferm.orderAmount) >= ferm.amount) {
    return 'text-amber-600 dark:text-amber-400'
  }
  // red-700, not red-600: a short row is tinted `bg-red-50`, and red-600 on
  // that tint is 4.4:1 (red-700 is 5.9:1).
  return 'text-red-700 dark:text-red-400'
}

// The row's `color` is the batch fermentable's, stored in SRM; it is shown in
// EBC, and the swatch steps are EBC, so it is converted first (#427).
const grainEbcLabel = (stored?: number) => {
  const ebc = storedColourToEbc(stored)
  return ebc === null ? '—' : `${Math.round(ebc)} EBC`
}

const getGrainColor = (stored?: number) => {
  const ebc = storedColourToEbc(stored) ?? 0
  if (ebc <= 5) return '#f5e6a3'
  if (ebc <= 15) return '#e8c35a'
  if (ebc <= 30) return '#d4a017'
  if (ebc <= 60) return '#a86f08'
  if (ebc <= 120) return '#6b3a00'
  return '#3d1c00'
}
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <div class="flex items-center justify-between">
        <CardTitle class="flex items-center gap-2">
          <Icon :name="must ? 'mdi:food-apple' : 'mdi:grain'" class="h-5 w-5 text-amber-600" />
          {{ title }}
        </CardTitle>
        <div class="flex items-center gap-3">
          <span v-if="must" class="text-sm text-muted-foreground" data-testid="must-total">Total: <strong>{{ mustTotal }}</strong></span>
          <span v-else class="text-sm text-muted-foreground">Total: <strong>{{ weight }}kg</strong></span>
        </div>
      </div>
    </CardHeader>
    <CardContent>
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead>
            <tr class="border-b text-left">
              <th class="pb-2 font-medium text-muted-foreground">Ingredient</th>
              <th class="pb-2 font-medium text-muted-foreground text-right">Required</th>
              <th v-if="must" class="pb-2 font-medium text-muted-foreground text-right">Strength</th>
              <template v-else>
                <th class="pb-2 font-medium text-muted-foreground text-right">%</th>
                <th class="pb-2 font-medium text-muted-foreground text-right">Color</th>
              </template>
              <th class="pb-2 font-medium text-muted-foreground text-right">On Hand</th>
              <th class="pb-2 font-medium text-muted-foreground text-center">Status</th>
              <th class="pb-2 font-medium text-muted-foreground text-center">Action</th>
            </tr>
          </thead>
          <tbody>
            <tr 
              v-for="(ferm, idx) in rows" 
              :key="idx"
              class="border-b last:border-0"
              :class="inLitres(ferm) ? {} : {
                'bg-red-50 dark:bg-red-900/10': ferm.stockAmount < ferm.amount && !ferm.onOrder,
                'bg-amber-50 dark:bg-amber-900/10': ferm.onOrder && (ferm.stockAmount + ferm.orderAmount) >= ferm.amount,
                'bg-orange-50 dark:bg-orange-900/10': ferm.onOrder && (ferm.stockAmount + ferm.orderAmount) < ferm.amount
              }"
            >
              <td class="py-2">
                <div class="flex items-center gap-2">
                  <div
                    v-if="!must"
                    class="w-3 h-3 rounded-full border"
                    :style="{ backgroundColor: getGrainColor(ferm.color) }"
                  ></div>
                  <button
                    :disabled="readOnly"
                    class="font-medium enabled:hover:underline text-left flex items-center gap-1 pointer-coarse:min-h-10 pointer-coarse:min-w-10"
                    :title="ferm.supplierProductId ? `Linked to product #${ferm.supplierProductId} · click to change` : `Click to link a supplier product`"
                    @click="emit('pair', ferm.name, 'fermentable', ferm.supplierProductId)"
                  >
                    {{ ferm.name }}
                    <Icon v-if="ferm.supplierProductId" name="lucide:link" class="h-3 w-3 text-green-500 flex-shrink-0" />
                    <Icon v-else name="lucide:link-2-off" class="h-3 w-3 text-muted-foreground/50 flex-shrink-0" />
                  </button>
                </div>
                <span class="text-xs text-muted-foreground">{{ ferm.type }}</span>
                <!-- A must: what the juice's label says, and a sweetener the
                     yeast leaves alone (the recipe page's badges). -->
                <span v-if="sourceOf(ferm)" class="ml-1 inline-flex flex-wrap gap-1 align-middle">
                  <Badge v-if="sourceOf(ferm)?.pasteurised" variant="outline" class="text-xs">pasteurised</Badge>
                  <Badge
                    v-if="sourceOf(ferm)?.has_preservatives"
                    variant="outline"
                    class="text-xs border-amber-400 text-amber-700 dark:text-amber-300"
                    :title="PRESERVATIVE_WARNING"
                    data-testid="must-row-preservatives"
                  >
                    <Icon name="lucide:alert-triangle" class="mr-1 h-3 w-3" />
                    preservatives
                  </Badge>
                  <Badge v-if="sourceOf(ferm)?.not_fermentable" variant="outline" class="text-xs">not fermented</Badge>
                </span>
              </td>
              <td class="py-2 text-right">
                <div class="flex items-center justify-end gap-1">
                  <Input 
                    v-model.number="ferm.amount"
                    type="number"
                    step="0.1"
                    min="0"
                    data-testid="fermentable-amount"
                    :aria-label="`${ferm.name} amount in ${unitOf(ferm)}`"
                    :disabled="readOnly"
                    class="h-7 w-20 text-sm text-right font-medium [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                    @input="emit('amount-input', idx, $event)"
                    @change="emit('amount-commit', idx, $event)"
                  />
                  <span class="text-muted-foreground w-6">{{ unitOf(ferm) }}</span>
                </div>
              </td>
              <td v-if="must" class="py-2 text-right whitespace-nowrap" data-testid="must-row-strength">{{ strengthOf(ferm) }}</td>
              <template v-else>
                <td class="py-2 text-right">{{ ferm.percentage }}%</td>
                <td class="py-2 text-right">{{ grainEbcLabel(ferm.color) }}</td>
              </template>
              <!-- A juice has no stock or shopping list behind it. -->
              <td v-if="inLitres(ferm)" colspan="3" class="py-2 text-center text-xs text-muted-foreground" data-testid="must-row-untracked">
                not tracked in stock
              </td>
              <template v-else>
              <td class="py-2 text-right">
                <div class="flex flex-col items-end">
                  <span :class="getStockClass(ferm)">
                    {{ ferm.stockAmount }}kg
                  </span>
                  <div v-if="ferm.onOrder" class="flex items-center gap-1 mt-1">
                    <span class="text-xs text-amber-600 dark:text-amber-400">+</span>
                    <!-- Saved on the shopping list when the box is left (#628). -->
                    <Input
                      v-model.number="ferm.orderAmount"
                      type="number"
                      step="0.1"
                      min="0"
                      data-testid="fermentable-order-amount"
                      :aria-label="`${ferm.name} on order, in kg`"
                      :disabled="readOnly"
                      class="h-5 w-14 text-xs text-right text-amber-600 dark:text-amber-400 [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                      @change="emit('order-amount-commit', idx, $event)"
                    />
                    <span class="text-xs text-amber-600 dark:text-amber-400">kg</span>
                  </div>
                </div>
              </td>
              <td class="py-2 text-center">
                <div class="flex items-center justify-center">
                  <!-- Sufficient stock -->
                  <Badge 
                    v-if="ferm.stockAmount >= ferm.amount"
                    variant="default"
                    class="text-xs bg-green-600"
                  >
                    <Icon name="mdi:check" class="h-3 w-3" />
                  </Badge>
                  <!-- On order and will be sufficient -->
                  <Badge
                    v-else-if="ferm.onOrder && (ferm.stockAmount + ferm.orderAmount) >= ferm.amount"
                    variant="default"
                    class="text-xs bg-amber-500"
                    :class="{ 'cursor-pointer hover:bg-amber-600': !readOnly }"
                    :title="readOnly ? 'On order' : 'On order — click to unmark'"
                    @click="readOnly || emit('quick-unmark', idx)"
                  >
                    <Icon name="mdi:truck-delivery" class="h-3 w-3 mr-1" />
                    Incoming
                  </Badge>
                  <!-- On order but still not enough -->
                  <Badge
                    v-else-if="ferm.onOrder"
                    variant="default"
                    class="text-xs bg-orange-500"
                    :class="{ 'cursor-pointer hover:bg-orange-600': !readOnly }"
                    :title="readOnly ? 'On order but still short' : 'On order but still short — click to unmark'"
                    @click="readOnly || emit('quick-unmark', idx)"
                  >
                    <Icon name="mdi:truck-delivery" class="h-3 w-3 mr-1" />
                    -{{ (ferm.amount - ferm.stockAmount - ferm.orderAmount).toFixed(2) }}kg
                  </Badge>
                  <!-- Not enough, not on order -->
                  <Badge
                    v-else
                    variant="destructive"
                    class="text-xs"
                    :class="{ 'cursor-pointer hover:bg-red-700': !readOnly }"
                    :title="readOnly ? 'Missing' : 'Missing — click to mark as ordered'"
                    @click="readOnly || emit('quick-mark', idx)"
                  >
                    -{{ (ferm.amount - ferm.stockAmount).toFixed(2) }}kg
                  </Badge>
                </div>
              </td>
              <td class="py-2 text-center">
                <Button
                  v-if="!readOnly && !ferm.onOrder"
                  variant="ghost"
                  size="sm"
                  class="h-7 w-7 p-0"
                  @click="emit('order', idx)"
                  :title="'Add ' + ferm.name + ' to shopping list'"
                >
                  <Icon name="mdi:cart-plus" class="h-4 w-4 text-muted-foreground hover:text-primary" />
                </Button>
                <Button
                  v-else-if="!readOnly"
                  variant="ghost"
                  size="sm"
                  class="h-7 w-7 p-0"
                  @click="emit('remove-order', idx)"
                  :title="'Remove ' + ferm.name + ' from shopping list'"
                >
                  <Icon name="mdi:cart-remove" class="h-4 w-4 text-amber-600 hover:text-red-500" />
                </Button>
              </td>
              </template>
            </tr>
          </tbody>
        </table>
      </div>
      <!-- Inventory Summary -->
      <div v-if="needShoppingCount > 0" class="mt-3 p-2 bg-amber-50 dark:bg-amber-900/20 rounded-lg border border-amber-200 dark:border-amber-800">
        <div class="flex items-center gap-2 text-amber-700 dark:text-amber-400">
          <Icon name="mdi:alert" class="h-4 w-4" />
          <span class="text-sm font-medium">Missing {{ plural(needShoppingCount, 'ingredient') }} for this batch</span>
        </div>
      </div>
      <!-- On Order Summary -->
      <div v-if="onOrderCount > 0" class="mt-3 p-2 bg-amber-50 dark:bg-amber-900/20 rounded-lg border border-amber-200 dark:border-amber-800">
        <div class="flex items-center gap-2 text-amber-700 dark:text-amber-400">
          <Icon name="mdi:truck-delivery" class="h-4 w-4" />
          <span class="text-sm font-medium">{{ plural(onOrderCount, 'item') }} on shopping list / incoming</span>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
