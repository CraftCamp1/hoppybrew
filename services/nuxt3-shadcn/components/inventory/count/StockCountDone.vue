<script setup lang="ts">
/**
 * The stock count's last step: how many items were adjusted, already right
 * or not counted, and each adjustment the ledger made. Extracted from
 * pages/inventory/count.vue (#66).
 */
import { Button } from '@/components/ui/button'
import type { StockCountLineResult, StockCountResult } from '~/composables/useInventoryLedger'
import { formatCountNumber } from '@/composables/stockCount'
import {
  STOCK_COUNT_DOWN_TONE as downTone,
  STOCK_COUNT_UP_TONE as upTone,
  formatCountChange as difference,
  formatCountQuantity as quantity,
} from '@/composables/stockCountView'

defineProps<{
  result: StockCountResult | null
  notCounted: number
  adjustedLines: StockCountLineResult[]
}>()

const emit = defineEmits<{ again: [] }>()
</script>

<template>
  <section class="space-y-4" data-testid="count-done">
    <div class="flex items-start gap-3">
      <Icon name="lucide:circle-check" class="mt-0.5 h-7 w-7 shrink-0 text-green-600 dark:text-green-400" />
      <div>
        <h2 class="text-lg font-semibold">Stock count saved</h2>
        <p class="mt-1 text-sm text-muted-foreground" data-testid="count-done-summary">
          <span class="font-medium text-foreground">{{ result?.adjusted ?? 0 }}</span> adjusted · <span class="font-medium text-foreground">{{ result?.unchanged ?? 0 }}</span> already right · <span class="font-medium text-foreground">{{ notCounted }}</span> not counted
        </p>
      </div>
    </div>

    <ul v-if="adjustedLines.length" class="space-y-2">
      <li v-for="line in adjustedLines" :key="line.stock_item_id" class="flex items-center justify-between gap-3 rounded-lg border p-3" :data-testid="`done-row-${line.stock_item_id}`">
        <div class="min-w-0">
          <p class="break-words font-medium leading-snug">{{ line.name }}</p>
          <p class="text-sm tabular-nums text-muted-foreground">
            {{ formatCountNumber(line.previous_quantity) }} → <span class="font-semibold text-foreground">{{ quantity(line.counted_quantity, line.unit) }}</span>
          </p>
        </div>
        <span class="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-1 text-sm font-semibold tabular-nums" :class="line.difference > 0 ? upTone : downTone">
          <Icon v-if="line.difference > 0" name="lucide:trending-up" class="h-4 w-4" />
          <Icon v-else name="lucide:trending-down" class="h-4 w-4" />
          {{ difference(line) }}
        </span>
      </li>
    </ul>
    <p v-else class="text-sm text-muted-foreground">Nothing needed adjusting.</p>

    <div class="grid gap-2 sm:grid-cols-2">
      <Button as-child class="h-11">
        <NuxtLink to="/inventory/manage" data-testid="count-done-inventory">Back to inventory</NuxtLink>
      </Button>
      <Button variant="outline" class="h-11" data-testid="count-again" @click="emit('again')">Count more items</Button>
    </div>
  </section>
</template>
