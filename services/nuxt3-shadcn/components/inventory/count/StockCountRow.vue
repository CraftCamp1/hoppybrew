<script setup lang="ts">
/**
 * One item in the stock count: what the app says, the count box with its
 * unit, None left and Same as app, and how the count changes the item. What
 * is typed goes up as `set`; the box's focus and Enter go up too, because
 * moving between boxes is the page's. Extracted from pages/inventory/count.vue
 * (#66).
 */
import { Button } from '@/components/ui/button'
import type { StockCountRow } from '@/composables/stockCount'
import {
  STOCK_COUNT_CONTROL as control,
  STOCK_COUNT_DOWN_TONE as downTone,
  STOCK_COUNT_ROW_TONE as rowTone,
  STOCK_COUNT_UP_TONE as upTone,
  formatCountChange as difference,
  formatCountQuantity as quantity,
} from '@/composables/stockCountView'

defineProps<{ row: StockCountRow }>()

const emit = defineEmits<{
  set: [text: string]
  noneLeft: []
  same: []
  clear: []
  focusBox: [event: FocusEvent]
  next: [event: KeyboardEvent]
}>()
</script>

<template>
  <li :id="`count-row-${row.id}`" class="rounded-lg border p-3 md:grid md:grid-cols-[minmax(0,1fr)_22rem] md:items-center md:gap-4" :class="rowTone[row.status]" :data-testid="`count-row-${row.id}`" :data-status="row.status">
    <div class="flex items-start justify-between gap-2">
      <div class="min-w-0">
        <p class="break-words font-medium leading-snug">{{ row.name }}</p>
        <p class="text-sm text-muted-foreground">
          App says
          <span class="font-medium tabular-nums text-foreground" data-testid="count-on-hand">{{ quantity(row.onHand, row.unit) }}</span>
          <span v-if="row.storageLocation"> · {{ row.storageLocation }}</span>
        </p>
      </div>
      <div class="flex shrink-0 items-center gap-1">
        <span v-if="row.status === 'same'" class="inline-flex items-center gap-1 rounded-full px-2 py-1 text-xs font-medium" :class="upTone" data-testid="count-status">
          <Icon name="lucide:check" class="h-3.5 w-3.5" />
          Same
        </span>
        <span v-else-if="row.status === 'up'" class="inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-1 text-xs font-medium tabular-nums" :class="upTone" data-testid="count-status">
          <Icon name="lucide:trending-up" class="h-3.5 w-3.5" />
          {{ difference(row) }}
        </span>
        <span v-else-if="row.status === 'down'" class="inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-1 text-xs font-medium tabular-nums" :class="downTone" data-testid="count-status">
          <Icon name="lucide:trending-down" class="h-3.5 w-3.5" />
          {{ difference(row) }}
        </span>
        <button v-if="row.raw !== ''" type="button" class="-my-2 -mr-2 inline-flex h-11 w-11 items-center justify-center rounded-md text-muted-foreground hover:bg-accent hover:text-foreground" :aria-label="`Clear the count for ${row.name}`" data-testid="count-clear" @click="emit('clear')">
          <Icon name="lucide:x" class="h-4 w-4" />
        </button>
      </div>
    </div>

    <div>
      <div class="mt-2 grid grid-cols-[minmax(0,1fr)_auto_auto] items-center gap-2 md:mt-0">
        <div class="relative min-w-0">
          <input
            :value="row.raw"
            type="text"
            inputmode="decimal"
            enterkeyhint="next"
            autocomplete="off"
            autocorrect="off"
            spellcheck="false"
            placeholder="Count"
            data-count-input
            :aria-label="`Counted ${row.unit} of ${row.name}`"
            :aria-invalid="row.status === 'invalid'"
            :class="[control, 'w-full scroll-mb-36 scroll-mt-52 lg:scroll-mt-40 pl-3 pr-11 tabular-nums', row.status === 'invalid' ? 'border-destructive' : '']"
            :data-testid="`count-input-${row.id}`"
            @focus="emit('focusBox', $event)"
            @input="emit('set', ($event.target as HTMLInputElement).value)"
            @keydown.enter.prevent="emit('next', $event)" />
          <span class="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-sm text-muted-foreground">{{ row.unit }}</span>
        </div>
        <Button variant="outline" class="h-11 px-3" :aria-label="`None left of ${row.name}`" data-testid="count-none-left" @click="emit('noneLeft')">None left</Button>
        <Button variant="outline" class="h-11 px-3" :disabled="row.onHand < 0" :aria-label="`${row.name}: same as the app says`" data-testid="count-same" @click="emit('same')">Same<span class="hidden sm:inline">&nbsp;as app</span></Button>
      </div>
      <p v-if="row.error" class="mt-1 text-sm text-destructive" data-testid="count-row-error">{{ row.error }}</p>
      <p v-else-if="row.onHand < 0 && row.status === 'uncounted'" class="mt-1 text-xs text-muted-foreground">The app is below zero here, so there is nothing to confirm. Type what is there.</p>
    </div>
  </li>
</template>
