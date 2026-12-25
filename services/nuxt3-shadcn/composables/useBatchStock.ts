/**
 * Taking a batch's ingredients out of stock, and putting them back.
 *
 * One list (BatchStockDialog) opened from two places: Start Brew Day, where it
 * is what the start takes, and "Stock for this batch" in the batch's menu,
 * where what was taken can be put back and a brew that was started without it
 * can still take it. The server takes a line once, however often it is sent.
 *
 * Starting the brew never waits for stock: with nothing to take, or a list
 * that cannot be read, the brew day starts and stock is left as it is.
 */
import { computed, ref } from 'vue'
import {
  linesToTake,
  pickRows,
  shortItems,
  type StockChoice,
  type StockPickRow,
} from '@/composables/batchStockList'
import type { BatchStockLine } from '@/composables/inventoryLedger/types'
import { useInventory, type BatchLineRef, type ConsumeLine } from '@/composables/useInventory'
import { useInventoryLedger } from '@/composables/useInventoryLedger'
import { useToast } from '@/composables/useToast'
import { plural } from '@/lib/plural'
import { tx } from '@/lib/translate'

/** Longer than this for the list, and the brew day starts without it. */
export const STOCK_LIST_PATIENCE_MS = 6000

const refOf = (line: BatchLineRef): BatchLineRef => ({
  inventory_item_type: line.inventory_item_type,
  inventory_item_id: line.inventory_item_id,
})
const same = (a: BatchLineRef, b: BatchLineRef) =>
  a.inventory_item_type === b.inventory_item_type && a.inventory_item_id === b.inventory_item_id
const ingredients = (n: number) => plural(n, 'ingredient')

export function useBatchStock(batchId: string) {
  const { consumeIngredients, returnIngredients } = useInventory()
  const ledger = useInventoryLedger()
  const toast = useToast()

  /** Whether the list is open, and what its button does. */
  const open = ref(false)
  const mode = ref<'start' | 'menu'>('menu')
  const loading = ref(false)
  const busy = ref(false)
  const failed = ref(false)
  const lines = ref<BatchStockLine[]>([])
  const stock = ref<StockChoice[]>([])
  const rows = ref<StockPickRow[]>([])
  /** Bumped when stock changed here, so the planning cards read theirs again. */
  const revision = ref(0)

  const done = computed(() => lines.value.filter((line) => line.status !== 'open'))
  const short = computed(() => shortItems(rows.value, stock.value))
  const toTake = computed(() =>
    linesToTake(rows.value, (id) => stock.value.find((item) => item.id === id)?.unit ?? '')
  )

  async function read() {
    const [batchLines, items] = await Promise.all([
      ledger.fetchBatchStock(batchId),
      ledger.fetchStockItems({ active_only: true, limit: 500 }),
    ])
    return {
      lines: batchLines ?? [],
      stock: (items ?? []).map((item) => ({
        id: item.id,
        name: item.name,
        category: item.category,
        unit: item.default_unit,
        onHand: Number(item.current_stock) || 0,
      })),
    }
  }

  function show(answer: Awaited<ReturnType<typeof read>>) {
    lines.value = answer.lines
    // With the server's own matches, which can be items no longer in use.
    const known = new Set(answer.stock.map((item) => item.id))
    const retired = answer.lines.flatMap(({ stock_item: item, inventory_item_type: category }) => {
      if (!item || known.has(item.id)) return []
      known.add(item.id)
      return [{ id: item.id, name: item.name, category, unit: item.unit, onHand: item.on_hand }]
    })
    stock.value = [...answer.stock, ...retired]
    rows.value = pickRows(answer.lines)
  }

  async function load() {
    loading.value = true
    failed.value = false
    try {
      show(await read())
    } catch {
      failed.value = true
    } finally {
      loading.value = false
    }
  }

  /** "Stock for this batch" in the batch's menu. */
  async function openFromMenu() {
    mode.value = 'menu'
    lines.value = []
    rows.value = []
    open.value = true
    await load()
  }

  /**
   * Start Brew Day was pressed: `list` when the list was opened, whose button
   * starts it; `nothing` when there is nothing to take; `failed` when the list
   * could not be read in time.
   */
  async function offer(): Promise<'list' | 'nothing' | 'failed'> {
    let timer: ReturnType<typeof setTimeout> | undefined
    try {
      const answer = await Promise.race([
        read(),
        new Promise<never>((_resolve, reject) => {
          timer = setTimeout(() => reject(new Error('slow')), STOCK_LIST_PATIENCE_MS)
        }),
      ])
      const kinds = new Set(answer.stock.map((item) => item.category))
      const offered = answer.lines.some(
        (line) => line.status === 'open' && (line.stock_item || kinds.has(line.inventory_item_type))
      )
      if (!offered) return 'nothing'
      show(answer)
    } catch {
      return 'failed'
    } finally {
      clearTimeout(timer)
    }
    failed.value = false
    mode.value = 'start'
    open.value = true
    return 'list'
  }

  /** Say that stock is as it was, with the way to take it after all. */
  function notTaken(message: string) {
    toast.error(message, { duration: 12000, action: { label: tx('Open the list'), run: openFromMenu } })
  }

  /** Take these lines; says what was taken, with an undo. */
  async function take(wanted: ConsumeLine[], started = false): Promise<boolean> {
    if (!wanted.length) return true
    const { data, error } = await consumeIngredients(batchId, wanted)
    const answer = data.value
    if (error.value || !answer) {
      notTaken(
        started
          ? tx('The brew day has started, but nothing was taken from stock.')
          : tx('Nothing was taken from stock: {0}', [error.value ?? tx('no answer')])
      )
      return false
    }
    const before = [...answer.already_consumed, ...answer.covered_by_import]
    const taken = wanted.filter((line) => !before.some((other) => same(other, line))).map(refOf)
    revision.value++
    if (!taken.length) {
      toast.info(tx('This was already taken from stock.'))
      return true
    }
    const below = [
      ...new Set(
        answer.ledger_warnings.map(
          (w) => stock.value.find((item) => item.id === w.stock_item_id)?.name ?? w.name ?? ''
        )
      ),
    ].filter(Boolean)
    const message = tx('{0} taken from stock.', [ingredients(taken.length)])
    const options = { duration: 12000, action: { label: tx('Undo'), run: () => putBack(taken) } }
    if (below.length) {
      toast.warning(
        tx('{0} There was less than that of {1}. Count it when you can.', [message, below.join(', ')]),
        options
      )
    } else {
      toast.success(message, options)
    }
    return true
  }

  /** Put lines this batch took back into stock. */
  async function putBack(wanted: BatchLineRef[]) {
    if (!wanted.length || busy.value) return
    busy.value = true
    try {
      const { data, error } = await returnIngredients(batchId, wanted.map(refOf))
      if (error.value || !data.value) {
        toast.error(tx('Nothing was put back into stock: {0}', [error.value ?? tx('no answer')]))
        return
      }
      revision.value++
      toast.success(tx('{0} put back into stock.', [ingredients(data.value.returned.length)]))
      if (open.value) await load()
    } finally {
      busy.value = false
    }
  }

  /** The menu list's "Take from stock". */
  async function takeNow() {
    if (busy.value || !toTake.value.length) return
    busy.value = true
    try {
      if (await take(toTake.value)) open.value = false
    } finally {
      busy.value = false
    }
  }

  return {
    open, mode, loading, busy, failed, stock, rows, revision, done, short, toTake,
    load, openFromMenu, offer, take, takeNow, putBack, notTaken,
  }
}
