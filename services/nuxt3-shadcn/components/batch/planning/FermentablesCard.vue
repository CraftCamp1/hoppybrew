<script setup lang="ts">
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
 */
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import type { FermentablePlanningRow } from '@/composables/useBatchIngredientRows'
import { storedColourToEbc } from '@/lib/colour'

defineProps<{
  /** Total grain weight in kg, already formatted. */
  weight: string
  needShoppingCount: number
  onOrderCount: number
  /** A viewer: the amounts are shown, not edited (the API refuses the write). */
  readOnly?: boolean
}>()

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
          <Icon name="mdi:grain" class="h-5 w-5 text-amber-600" />
          Fermentables
        </CardTitle>
        <div class="flex items-center gap-3">
          <span class="text-sm text-muted-foreground">Total: <strong>{{ weight }}kg</strong></span>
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
              <th class="pb-2 font-medium text-muted-foreground text-right">%</th>
              <th class="pb-2 font-medium text-muted-foreground text-right">Color</th>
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
              :class="{
                'bg-red-50 dark:bg-red-900/10': ferm.stockAmount < ferm.amount && !ferm.onOrder,
                'bg-amber-50 dark:bg-amber-900/10': ferm.onOrder && (ferm.stockAmount + ferm.orderAmount) >= ferm.amount,
                'bg-orange-50 dark:bg-orange-900/10': ferm.onOrder && (ferm.stockAmount + ferm.orderAmount) < ferm.amount
              }"
            >
              <td class="py-2">
                <div class="flex items-center gap-2">
                  <div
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
              </td>
              <td class="py-2 text-right">
                <div class="flex items-center justify-end gap-1">
                  <Input 
                    v-model.number="ferm.amount"
                    type="number"
                    step="0.1"
                    min="0"
                    data-testid="fermentable-amount"
                    :aria-label="`${ferm.name} amount in kg`"
                    :disabled="readOnly"
                    class="h-7 w-20 text-sm text-right font-medium [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                    @input="emit('amount-input', idx, $event)"
                    @change="emit('amount-commit', idx, $event)"
                  />
                  <span class="text-muted-foreground w-6">kg</span>
                </div>
              </td>
              <td class="py-2 text-right">{{ ferm.percentage }}%</td>
              <td class="py-2 text-right">{{ grainEbcLabel(ferm.color) }}</td>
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
