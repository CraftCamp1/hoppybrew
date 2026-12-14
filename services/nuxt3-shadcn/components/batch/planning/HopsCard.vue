<script setup lang="ts">
import { plural } from '~/lib/plural'
/**
 * The Hops card of the planning phase (#24): amounts, alpha, use and time,
 * IBU, what is on hand and on order, and the shopping-list actions.
 *
 * Extracted from BatchPlanningPhase.vue (#66). The rows belong to
 * `useBatchIngredientRows` in the parent and come in as `v-model:rows`: the
 * amount inputs edit a row in place, exactly as they did before the split.
 * Everything else is an event for the parent: `amount-input` (the input's
 * own handler, which rounds to whole grams), `amount-commit` (the box was
 * left with a new value: the parent saves it, #604), `pair`, `order`,
 * `remove-order`.
 */
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import type { HopPlanningRow } from '@/composables/useBatchIngredientRows'

defineProps<{
  /** Total hop weight in g. */
  weight: number
  /** The recipe's IBU. */
  ibu: number
  onOrderCount: number
  /** A viewer: the amounts are shown, not edited (the API refuses the write). */
  readOnly?: boolean
}>()

const rows = defineModel<HopPlanningRow[]>('rows', { required: true })

const emit = defineEmits<{
  'amount-input': [idx: number, event: Event]
  'amount-commit': [idx: number, event: Event]
  pair: [name: string, type: string, currentProductId: number | undefined]
  order: [idx: number]
  'remove-order': [idx: number]
}>()

// Get stock class for hops
function getHopStockClass(hop: HopPlanningRow) {
  if (hop.stockAmount >= hop.amount) {
    return 'text-green-600 dark:text-green-400 font-medium'
  } else if (hop.onOrder && (hop.stockAmount + hop.orderAmount) >= hop.amount) {
    return 'text-amber-600 dark:text-amber-400'
  } else {
    // red-700 for the same reason as getStockClass: the row is tinted.
    return 'text-red-700 dark:text-red-400'
  }
}

const getHopUseBadgeVariant = (use: string) => {
  switch (use) {
    case 'Boil': return 'default'
    case 'Whirlpool': return 'secondary'
    case 'Dry Hop': return 'outline'
    default: return 'default'
  }
}
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <div class="flex items-center justify-between">
        <CardTitle class="flex items-center gap-2">
          <Icon name="lucide:hop" class="h-5 w-5 text-green-600" />
          Hops
        </CardTitle>
        <div class="flex items-center gap-3">
          <span class="text-sm text-muted-foreground">Total: <strong>{{ weight }}g</strong></span>
          <span class="text-sm text-muted-foreground">IBU: <strong>{{ ibu }}</strong></span>
        </div>
      </div>
    </CardHeader>
    <CardContent>
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead>
            <tr class="border-b text-left">
              <th class="pb-2 font-medium text-muted-foreground">Hop</th>
              <th class="pb-2 font-medium text-muted-foreground text-right">Amount</th>
              <th class="pb-2 font-medium text-muted-foreground text-right">Alpha</th>
              <th class="pb-2 font-medium text-muted-foreground text-center">Use</th>
              <th class="pb-2 font-medium text-muted-foreground text-right">Time</th>
              <th class="pb-2 font-medium text-muted-foreground text-right">IBU</th>
              <th class="pb-2 font-medium text-muted-foreground text-right">On Hand</th>
              <th class="pb-2 font-medium text-muted-foreground text-center">Status</th>
              <th class="pb-2 font-medium text-muted-foreground text-center">Action</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(hop, idx) in rows"
              :key="idx"
              class="border-b last:border-0"
              :class="{
                'bg-green-100/50 dark:bg-green-900/30': hop.use === 'Dry Hop' && hop.stockAmount >= hop.amount,
                'bg-red-50 dark:bg-red-900/10': hop.stockAmount < hop.amount && !hop.onOrder,
                'bg-amber-50 dark:bg-amber-900/10': hop.onOrder && (hop.stockAmount + hop.orderAmount) >= hop.amount,
                'bg-orange-50 dark:bg-orange-900/10': hop.onOrder && (hop.stockAmount + hop.orderAmount) < hop.amount
              }"
            >
              <td class="py-2 font-medium">
                <button
                  :disabled="readOnly"
                  class="font-medium enabled:hover:underline text-left flex items-center gap-1 pointer-coarse:min-h-10 pointer-coarse:min-w-10"
                  :title="hop.supplierProductId ? `Linked to product #${hop.supplierProductId} · click to change` : `Click to link a supplier product`"
                  @click="emit('pair', hop.name, 'hop', hop.supplierProductId)"
                >
                  {{ hop.name }}
                  <Icon v-if="hop.supplierProductId" name="lucide:link" class="h-3 w-3 text-green-500 flex-shrink-0" />
                  <Icon v-else name="lucide:link-2-off" class="h-3 w-3 text-muted-foreground/50 flex-shrink-0" />
                </button>
              </td>
              <td class="py-2 text-right">
                <div class="flex items-center justify-end gap-1">
                  <Input
                    v-model.number="hop.amount"
                    type="number"
                    step="1"
                    min="0"
                    data-testid="hop-amount"
                    :aria-label="`${hop.name} amount in g`"
                    :disabled="readOnly"
                    class="h-7 w-16 text-sm text-right font-medium [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                    @input="emit('amount-input', idx, $event)"
                    @change="emit('amount-commit', idx, $event)"
                  />
                  <span class="text-muted-foreground w-4">g</span>
                </div>
              </td>
              <td class="py-2 text-right">{{ hop.alpha }}%</td>
              <td class="py-2 text-center">
                <Badge
                  :variant="getHopUseBadgeVariant(hop.use)"
                  class="text-xs"
                >
                  {{ hop.use }}
                </Badge>
              </td>
              <td class="py-2 text-right">{{ hop.time }} {{ hop.use === 'Dry Hop' ? 'days' : 'min' }}</td>
              <td class="py-2 text-right font-medium">{{ hop.ibu || '-' }}</td>
              <td class="py-2 text-right">
                <div class="flex flex-col items-end">
                  <span :class="getHopStockClass(hop)">
                    {{ hop.stockAmount }}g
                  </span>
                  <div v-if="hop.onOrder" class="flex items-center gap-1 mt-1">
                    <span class="text-xs text-amber-600 dark:text-amber-400">+</span>
                    <span class="text-xs text-amber-600 dark:text-amber-400">{{ hop.orderAmount }}g</span>
                  </div>
                </div>
              </td>
              <td class="py-2 text-center">
                <div class="flex items-center justify-center">
                  <!-- Sufficient stock -->
                  <Badge
                    v-if="hop.stockAmount >= hop.amount"
                    variant="default"
                    class="text-xs bg-green-600"
                  >
                    <Icon name="mdi:check" class="h-3 w-3" />
                  </Badge>
                  <!-- On order and will be sufficient -->
                  <Badge
                    v-else-if="hop.onOrder && (hop.stockAmount + hop.orderAmount) >= hop.amount"
                    variant="default"
                    class="text-xs bg-amber-500"
                  >
                    <Icon name="mdi:truck-delivery" class="h-3 w-3 mr-1" />
                    Incoming
                  </Badge>
                  <!-- On order but still not enough -->
                  <Badge
                    v-else-if="hop.onOrder"
                    variant="default"
                    class="text-xs bg-orange-500"
                  >
                    -{{ hop.amount - hop.stockAmount - hop.orderAmount }}g
                  </Badge>
                  <!-- Not enough, not on order -->
                  <Badge
                    v-else
                    variant="destructive"
                    class="text-xs"
                  >
                    -{{ hop.amount - hop.stockAmount }}g
                  </Badge>
                </div>
              </td>
              <td class="py-2 text-center">
                <Button
                  v-if="!readOnly && !hop.onOrder"
                  variant="ghost"
                  size="sm"
                  class="h-7 w-7 p-0"
                  @click="emit('order', idx)"
                  :title="'Add ' + hop.name + ' to shopping list'"
                >
                  <Icon name="mdi:cart-plus" class="h-4 w-4 text-muted-foreground hover:text-primary" />
                </Button>
                <Button
                  v-else-if="!readOnly"
                  variant="ghost"
                  size="sm"
                  class="h-7 w-7 p-0"
                  @click="emit('remove-order', idx)"
                  :title="'Remove ' + hop.name + ' from shopping list'"
                >
                  <Icon name="mdi:cart-remove" class="h-4 w-4 text-amber-500 hover:text-destructive" />
                </Button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- Shopping list summary for hops -->
      <div v-if="onOrderCount > 0" class="mt-3 p-2 bg-amber-100/50 dark:bg-amber-900/20 rounded-md flex items-center gap-2">
        <Icon name="mdi:truck-delivery" class="h-4 w-4 text-amber-600" />
        <span class="text-sm text-amber-700 dark:text-amber-400">{{ plural(onOrderCount, 'item') }} on shopping list / incoming</span>
      </div>
    </CardContent>
  </Card>
</template>
