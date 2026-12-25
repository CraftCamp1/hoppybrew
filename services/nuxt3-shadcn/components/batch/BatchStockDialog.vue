<template>
  <Dialog :open="open" @update:open="$emit('update:open', $event)">
    <DialogContent
      class="max-w-lg grid-cols-1 sm:max-h-[90dvh] sm:overflow-y-auto"
      data-testid="batch-stock-dialog"
    >
      <DialogHeader>
        <DialogTitle>{{ starting ? startLabel : 'Stock for this batch' }}</DialogTitle>
        <DialogDescription>
          {{
            starting
              ? 'This comes out of your stock when you start. Untick what you do not want to take.'
              : 'What this batch takes out of your stock.'
          }}
        </DialogDescription>
      </DialogHeader>

      <p v-if="loading" class="py-4 text-sm text-muted-foreground" role="status">Reading your stock…</p>
      <div v-else-if="failed" class="space-y-2" data-testid="batch-stock-failed">
        <p class="text-sm text-destructive">Your stock could not be read.</p>
        <Button variant="outline" @click="$emit('retry')">Try again</Button>
      </div>

      <div v-else class="min-w-0 space-y-4">
        <ul v-if="offered.length" class="divide-y" data-testid="batch-stock-rows">
          <li v-for="{ row, choices } in offered" :key="row.key" class="py-1" data-testid="batch-stock-row">
            <div class="flex items-center gap-1">
              <!-- The label is the tap target: 40px, the name included. -->
              <label class="flex min-h-10 min-w-0 flex-1 items-center gap-3 py-1" :class="{ 'cursor-pointer': row.itemId }">
                <input
                  v-model="row.take"
                  type="checkbox"
                  class="h-4 w-4 shrink-0 accent-primary"
                  :disabled="row.itemId == null"
                />
                <span class="min-w-0">
                  <span class="block break-words text-sm font-medium">{{ row.line.name || 'Unnamed ingredient' }}</span>
                  <span class="block break-words text-xs text-muted-foreground">{{ summary(row) }}</span>
                  <span v-if="isShort(row)" class="mt-0.5 flex items-center gap-1 text-xs text-warn" data-testid="batch-stock-short">
                    <Icon name="lucide:triangle-alert" class="h-3 w-3 shrink-0" aria-hidden="true" />
                    Only {{ held(row) }} in stock
                  </span>
                </span>
              </label>
              <Button
                variant="ghost"
                class="min-h-10 min-w-10 shrink-0"
                :aria-expanded="row.editing"
                :aria-label="`${row.itemId == null ? 'Choose stock for' : 'Change'} ${row.line.name}`"
                @click="row.editing = !row.editing"
              >
                {{ row.itemId == null ? 'Choose' : 'Change' }}
              </Button>
            </div>
            <div v-if="row.editing" class="flex flex-wrap items-center gap-2 pb-2 pl-7">
              <select
                class="h-10 min-w-0 flex-[1_1_10rem] rounded-md border border-input bg-card px-2 text-sm dark:bg-secondary"
                :aria-label="`Stock to take ${row.line.name} from`"
                :value="row.itemId ?? ''"
                @change="choose(row, choices, $event)"
              >
                <option value="">Not from stock</option>
                <option v-for="item in choices" :key="item.id" :value="item.id">
                  {{ item.name }} ({{ shownQuantity(item.onHand) }} {{ item.unit }})
                </option>
              </select>
              <template v-if="row.itemId != null">
                <Input
                  v-model="row.amount"
                  type="text"
                  inputmode="decimal"
                  autocomplete="off"
                  class="h-10 w-20 text-right"
                  :aria-label="`Amount of ${row.line.name} in ${row.unit}`"
                  @update:model-value="row.take = typedQuantity(row.amount) != null"
                />
                <span class="text-sm text-muted-foreground">{{ row.unit }}</span>
              </template>
            </div>
          </li>
        </ul>

        <p v-if="absent.length" class="break-words text-xs text-muted-foreground" data-testid="batch-stock-absent">
          Not in your stock: {{ absent.map((row) => row.line.name).join(', ') }}.
        </p>

        <section v-if="!starting && done.length" data-testid="batch-stock-done">
          <div class="flex items-center justify-between gap-2">
            <h3 class="text-sm font-medium">Taken from stock</h3>
            <Button
              v-if="returnable.length > 1"
              variant="ghost"
              class="min-h-10"
              :disabled="busy"
              @click="$emit('put-back', returnable)"
            >
              Put all back
            </Button>
          </div>
          <ul class="divide-y">
            <li
              v-for="line in done"
              :key="`${line.inventory_item_type}:${line.inventory_item_id}`"
              class="flex min-h-10 items-center justify-between gap-2 py-1"
            >
              <span class="min-w-0">
                <span class="block break-words text-sm">{{ line.name }}</span>
                <span class="block break-words text-xs text-muted-foreground">{{ takenText(line) }}</span>
              </span>
              <Button
                v-if="line.status === 'taken'"
                variant="ghost"
                class="min-h-10 shrink-0"
                :disabled="busy"
                :aria-label="`Put ${line.name} back`"
                @click="$emit('put-back', [line])"
              >
                Put back
              </Button>
            </li>
          </ul>
        </section>

        <p v-if="!rows.length && !done.length" class="text-sm text-muted-foreground">
          This batch has nothing that is kept in stock.
        </p>
      </div>

      <DialogFooter class="gap-2">
        <Button variant="outline" @click="$emit('update:open', false)">{{ starting ? 'Cancel' : 'Close' }}</Button>
        <Button v-if="starting" :disabled="busy" data-testid="batch-stock-confirm" @click="$emit('confirm')">
          {{ busy ? 'Starting…' : startLabel }}
        </Button>
        <Button
          v-else-if="offered.length"
          :disabled="busy || !takes"
          data-testid="batch-stock-confirm"
          @click="$emit('confirm')"
        >
          {{ busy ? 'Saving…' : 'Take from stock' }}
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
/**
 * What a batch takes out of stock (`useBatchStock`): each ingredient with the
 * stock item it comes from and how much, ticked; "Change" opens the two boxes.
 * On Start Brew Day its button starts the brew day; from the batch's menu it
 * also shows what was taken, to put back.
 *
 * An ingredient there is no stock of at all is only named, in one line: there
 * is nothing to choose for it.
 */
import { computed } from 'vue'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Icon } from '#components'
import {
  chooseItem,
  choicesFor,
  isTaken,
  shownQuantity,
  typedQuantity,
  type StockChoice,
  type StockPickRow,
} from '@/composables/batchStockList'
import type { BatchStockLine } from '@/composables/inventoryLedger/types'
import { tx } from '@/lib/translate'

const props = defineProps<{
  open: boolean
  mode: 'start' | 'menu'
  /** What the start button says: "Start Brew Day", or the drink's own words. */
  startLabel: string
  loading?: boolean
  failed?: boolean
  busy?: boolean
  stock: StockChoice[]
  /** The lines taken already, by this list or by an import. */
  done: BatchStockLine[]
  /** The stock items there is too little of for what is ticked. */
  short: Set<number>
}>()

/** The rows the person changes in place. */
const rows = defineModel<StockPickRow[]>('rows', { required: true })

defineEmits<{
  'update:open': [value: boolean]
  confirm: []
  retry: []
  'put-back': [lines: BatchStockLine[]]
}>()

const starting = computed(() => props.mode === 'start')
const withChoices = computed(() =>
  rows.value.map((row) => ({ row, choices: choicesFor(row.line, props.stock) }))
)
const offered = computed(() => withChoices.value.filter(({ choices }) => choices.length))
const absent = computed(() =>
  withChoices.value.filter(({ choices }) => !choices.length).map(({ row }) => row)
)
const takes = computed(() => rows.value.some(isTaken))
const returnable = computed(() => props.done.filter((line) => line.status === 'taken'))

const stockById = computed(() => {
  const items = new Map<number, StockChoice>()
  for (const item of props.stock) {
    if (!items.has(item.id)) items.set(item.id, item)
  }
  return items
})
const itemOf = (row: StockPickRow) =>
  row.itemId == null ? undefined : stockById.value.get(row.itemId)
const held = (row: StockPickRow) => {
  const item = itemOf(row)
  return item ? `${shownQuantity(item.onHand)} ${item.unit}` : ''
}
const isShort = (row: StockPickRow) =>
  isTaken(row) && row.itemId != null && props.short.has(row.itemId)

function summary(row: StockPickRow): string {
  const item = itemOf(row)
  if (!item) return tx('Not found in your stock')
  const amount = typedQuantity(row.amount)
  if (amount == null) return tx('From {0}. Type how much, in {1}.', [item.name, row.unit])
  return tx('{0} {1} from {2}', [shownQuantity(amount), row.unit, item.name])
}

function takenText(line: BatchStockLine): string {
  const taken = line.taken
  if (!taken) return ''
  const amount = `${shownQuantity(taken.quantity)} ${taken.unit ?? ''}`.trim()
  if (line.status === 'imported') return tx('{0}, taken by the Brewfather import', [amount])
  return taken.stock_item_name ? tx('{0} from {1}', [amount, taken.stock_item_name]) : tx('{0}, not from a stock item', [amount])
}

function choose(row: StockPickRow, choices: StockChoice[], event: Event) {
  const id = Number((event.target as HTMLSelectElement).value)
  chooseItem(row, choices.find((item) => item.id === id) ?? null)
}
</script>
