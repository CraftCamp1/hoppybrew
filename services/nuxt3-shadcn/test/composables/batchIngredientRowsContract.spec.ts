/**
 * What `useBatchIngredientRows` exports, holds and sends, pinned before it
 * was split into `composables/batchIngredientRows/` (#66).
 *
 * The composable is driven through everything the planning card does with
 * it, against a small in-memory ledger: the stock snapshot (and a failed
 * one), the three hydrations with the shopping list matched by name, the
 * saved product links, a previewed size, typing and leaving the malt and hop
 * boxes (saved, the same again, refused, not an amount, a viewer, a row not
 * on the batch yet, typed over while saving), the quick mark and unmark, the
 * on-order box, the cart buttons, linking and unlinking a product, and a
 * failed shopping-list read. At each step the snapshot holds every value the
 * composable returns, every ledger call with its arguments, every save and
 * every toast. It was recorded with the original file; the split must give
 * the same snapshot. Recorded again where what is on hand became the server's
 * answer for the batch, not a lookup here in all of the stock.
 */
import { flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { isRef, ref } from 'vue'

import * as rowsModule from '@/composables/useBatchIngredientRows'
import { useBatchIngredientRows } from '@/composables/useBatchIngredientRows'

// What the server answers for each ingredient of the batch: the stock item is
// its to find, by link or name. 'Loose Malt' is not on the batch yet.
const STOCK = [
  { inventory_item_type: 'fermentable', inventory_item_id: 31, name: 'Pale Ale Malt', on_hand: 3.5, status: 'open' },
  { inventory_item_type: 'fermentable', inventory_item_id: 32, name: 'Crystal 60', on_hand: 0.4, status: 'open' },
  { inventory_item_type: 'fermentable', inventory_item_id: 33, name: 'Wheat', on_hand: 1, status: 'taken' },
  { inventory_item_type: 'hop', inventory_item_id: 41, name: 'Magnum', on_hand: 50, status: 'open' },
  { inventory_item_type: 'hop', inventory_item_id: 42, name: 'Citra', on_hand: 120.4, status: 'open' },
  { inventory_item_type: 'hop', inventory_item_id: 43, name: 'Saaz', on_hand: 0, status: 'imported' },
  { inventory_item_type: 'misc', inventory_item_id: 51, name: 'Irish Moss', on_hand: 2000, status: 'open' },
  { inventory_item_type: 'misc', inventory_item_id: 52, name: 'Gypsum', on_hand: 30, status: 'open' },
]

const WANTED = [
  { id: 71, custom_name: 'Pale Ale Malt', category: 'fermentable', quantity: 2, status: 'wanted', product_id: 801 },
  { id: 72, custom_name: 'Pale Ale Malt', category: 'fermentable', quantity: 3, status: 'ordered', product_id: 802 },
  { id: 73, custom_name: 'Pale Ale Malt', category: 'fermentable', quantity: 9, status: 'received' },
  { id: 74, custom_name: 'Crystal 60', category: 'fermentable', quantity: 1, status: 'cancelled' },
  { id: 75, custom_name: 'Citra', category: 'hop', quantity: 100, status: 'wanted', product_id: 803 },
  { id: 76, custom_name: 'Citra', category: 'hop', status: 'shipped' },
  { id: 77, custom_name: 'Irish Moss', category: 'misc', quantity: 5, status: 'wanted' },
  { id: 78, custom_name: 'Magnum', category: 'fermentable', quantity: 1, status: 'wanted' },
]

const BATCH = {
  id: 7,
  batch_name: 'Citrus IPA',
  batch_size: 20,
  inventory_fermentables: [
    { id: 31, name: 'Pale Ale Malt', amount: 4.5, color: 3, type: 'Grain' },
    { id: 32, name: 'Crystal 60', amount: 0.5, color: 60 },
    { id: 33, name: 'Wheat', amount: 0.004 },
    { name: 'Loose Malt', amount: 1 },
    { id: 34 },
  ],
  inventory_hops: [
    { id: 41, name: 'Magnum', amount: 20, alpha: 12, use: 'Boil', time: 60, ibu: 30 },
    { id: 42, name: 'Citra', amount: 45.6, alpha: 13, use: 'Dry Hop', time: 3 },
    { id: 43, name: 'Saaz', amount: 10, use: 'Boil', time: 15 },
    { id: 44, name: 'Late', amount: 5, use: 'Boil' },
    { id: 45 },
  ],
  inventory_miscs: [
    { id: 51, name: 'Irish Moss', amount: 2.5, unit: 'kg', use: 'Boil', time: 15, type: 'Fining' },
    { id: 52, name: 'Gypsum', amount: 3.333, unit: 'g', type: 'Water Agent', use: 'Mash' },
    { id: 53, name: 'Yeast Nutrient', amount: 1, unit: 'tsp', use: 'boil', time: 10, type: 'water_agent' },
    { id: 54, name: 'Coriander', amount: 12, use: 'Boil', time: 60 },
    { id: 55 },
  ],
  ingredient_sourcing: {
    fermentable: { 'Crystal 60': 901 },
    hop: { Citra: 904 },
    misc: { Gypsum: 905 },
  },
}

/** A refusal without a message of its own. */
class Refusal extends Error {}

let log: unknown[] = []
let fail: Set<string> = new Set()
let saveAnswers: (string | null)[] = []
let saveHold: Promise<void> | null = null
let canEdit = true
let nextWantedId = 900

const call = (name: string, ...args: unknown[]) => {
  log.push([name, JSON.parse(JSON.stringify(args))])
  if (fail.has(name)) throw fail.has(`${name}:message`) ? new Error(`${name} refused`) : new Refusal()
}

const ledger = {
  fetchBatchStock: vi.fn(async (batchId: unknown) => {
    call('fetchBatchStock', batchId)
    return structuredClone(STOCK)
  }),
  fetchWantedItems: vi.fn(async (params: unknown) => {
    call('fetchWantedItems', params)
    return structuredClone(WANTED)
  }),
  addToShoppingList: vi.fn(async (body: unknown) => {
    call('addToShoppingList', body)
    return { id: nextWantedId++ }
  }),
  deleteWantedItem: vi.fn(async (id: number) => {
    call('deleteWantedItem', id)
  }),
  updateWantedItem: vi.fn(async (id: number, body: unknown) => {
    call('updateWantedItem', id, body)
  }),
}

const amounts = {
  save: vi.fn(async (kind: string, id: number, amount: number) => {
    log.push(['save', kind, id, amount])
    if (saveHold) await saveHold
    return saveAnswers.length ? (saveAnswers.shift() as string | null) : null
  }),
  canEdit: () => canEdit,
  toast: {
    error: (message: string) => {
      log.push(['toast.error', message])
    },
  },
}

const errors: unknown[] = []

/** The box's event, with what the box holds. */
const box = (value: unknown) => ({ target: { value } }) as unknown as Event

function setup(batch = structuredClone(BATCH)) {
  const batchRef = ref<Record<string, unknown>>(batch)
  const scaleFactor = ref(1)
  const rows = useBatchIngredientRows(batchRef, scaleFactor, ledger as never, amounts)
  const snap = (label: string) => {
    const values: Record<string, unknown> = {}
    for (const [key, value] of Object.entries(rows)) {
      if (typeof value === 'function') continue
      values[key] = isRef(value) ? value.value : value
    }
    const out = { label, values: JSON.parse(JSON.stringify(values)), log, errors: errors.map(String) }
    log = []
    errors.length = 0
    return out
  }
  return { batchRef, scaleFactor, rows, snap }
}

async function loadAll(rows: ReturnType<typeof setup>['rows']) {
  await rows.fetchStockSnapshot()
  rows.hydrateFermentablesFromBatch()
  rows.hydrateHopsFromBatch()
  rows.hydrateMiscsFromBatch()
  rows.applySourcingFromBatch()
  await flushPromises()
}

beforeEach(() => {
  log = []
  fail = new Set()
  saveAnswers = []
  saveHold = null
  canEdit = true
  nextWantedId = 900
  errors.length = 0
  vi.spyOn(console, 'error').mockImplementation((...args: unknown[]) => {
    errors.push(args.map(String).join(' '))
  })
})

afterEach(() => {
  vi.restoreAllMocks()
})

describe('useBatchIngredientRows contract', () => {
  it('exports the same names', () => {
    expect(Object.keys(rowsModule).sort()).toMatchSnapshot()
    expect(rowsModule.shownAmount('fermentables', 4.567)).toBe(4.57)
    expect(
      [0, 0.004, 0.005, 2.5, 3.333, Number.NaN, Infinity, -1].map((n) => [
        rowsModule.shownAmount('fermentables', n),
        rowsModule.shownAmount('hops', n),
      ])
    ).toMatchSnapshot()
    expect([new Error('nope'), Object.assign(new Error('x'), { message: '' }), null, 'x', { message: 'm' }].map(rowsModule.failureReason)).toMatchSnapshot()
    const a = { batch_item_id: 1 }
    const b = { batch_item_id: 1 }
    const c = {}
    expect(rowsModule.currentRow([a], a)).toBe(a)
    expect(rowsModule.currentRow([b], a)).toBe(b)
    expect(rowsModule.currentRow([b], c as never)).toBeUndefined()
    expect(rowsModule.currentRow([], a)).toBeUndefined()
  })

  it('returns the same names, in the same order', () => {
    const { rows } = setup()
    expect(Object.keys(rows)).toMatchSnapshot()
  })

  it('loads, previews a size, types, saves and orders as before', async () => {
    const { rows, scaleFactor, batchRef, snap } = setup()
    const steps: unknown[] = []

    steps.push(snap('fresh'))
    await loadAll(rows)
    steps.push(snap('loaded'))

    // A second hydration does not read the shopping list twice in a row
    // before it is synced, and a synced list is not read again.
    rows.hydrateHopsFromBatch()
    await flushPromises()
    steps.push(snap('hops hydrated again'))

    scaleFactor.value = 1.5
    await flushPromises()
    steps.push(snap('size 1.5 previewed'))

    // Typing: the totals follow, nothing is saved.
    rows.fermentablesData.value[0].amount = 7
    rows.onFermentableAmountChange(0, box('7'))
    rows.onFermentableAmountChange(1, box(''))
    rows.onFermentableAmountChange(1, box('-1'))
    rows.onFermentableAmountChange(99, box('1'))
    rows.onHopAmountChange(0, box('33.4'))
    rows.onHopAmountChange(1, box('abc'))
    await flushPromises()
    steps.push(snap('typed'))

    // A typed row keeps what it holds through another preview.
    scaleFactor.value = 2
    await flushPromises()
    steps.push(snap('size 2 previewed while typed'))

    scaleFactor.value = 1
    await flushPromises()
    steps.push(snap('back to size 1'))

    await rows.commitFermentableAmount(0, box('7'))
    await flushPromises()
    steps.push(snap('malt saved'))

    await rows.commitFermentableAmount(0, box('7'))
    steps.push(snap('malt left with the same amount'))

    saveAnswers = ['The amount was not saved: no']
    await rows.commitHopAmount(0, box('33.4'))
    await flushPromises()
    steps.push(snap('hop refused'))

    await rows.commitHopAmount(1, box('nope'))
    await rows.commitFermentableAmount(1, box(''))
    await rows.commitFermentableAmount(99, box('3'))
    steps.push(snap('not amounts'))

    canEdit = false
    await rows.commitFermentableAmount(2, box('2'))
    canEdit = true
    steps.push(snap('viewer'))

    await rows.commitFermentableAmount(3, box('2'))
    steps.push(snap('row not on the batch'))

    // Typed over while the save is out: the answer leaves the new digits.
    let release: () => void = () => {}
    saveHold = new Promise<void>((resolve) => (release = resolve))
    saveAnswers = ['refused while typing']
    const pending = rows.commitHopAmount(2, box('12'))
    rows.onHopAmountChange(2, box('13'))
    release()
    await pending
    saveHold = null
    await flushPromises()
    steps.push(snap('refused while typed over'))

    saveHold = new Promise<void>((resolve) => (release = resolve))
    const pending2 = rows.commitHopAmount(2, box('14'))
    rows.onHopAmountChange(2, box('15'))
    release()
    await pending2
    saveHold = null
    await flushPromises()
    steps.push(snap('saved while typed over'))

    // Re-read from the batch while a typed amount is not saved.
    batchRef.value = { ...batchRef.value, updated_at: 'x' }
    rows.hydrateFermentablesFromBatch()
    rows.hydrateHopsFromBatch()
    rows.hydrateMiscsFromBatch()
    rows.applySourcingFromBatch()
    await flushPromises()
    steps.push(snap('re-read with typed amounts'))

    expect(steps).toMatchSnapshot()
  })

  it('marks, unmarks and changes what is on order as before', async () => {
    const { rows, snap } = setup()
    const steps: unknown[] = []
    await loadAll(rows)
    snap('loaded')

    await rows.quickMarkOrdered(1)
    steps.push(snap('crystal marked'))

    fail = new Set(['addToShoppingList'])
    await rows.quickMarkOrdered(2)
    steps.push(snap('mark refused'))
    fail = new Set(['addToShoppingList', 'addToShoppingList:message'])
    await rows.quickMarkOrdered(2)
    steps.push(snap('mark refused with a reason'))
    fail = new Set()
    await rows.quickMarkOrdered(99)

    // The on-order box.
    await rows.commitFermentableOrderAmount(0, box('6'))
    steps.push(snap('order amount raised'))
    await rows.commitFermentableOrderAmount(0, box('6'))
    steps.push(snap('order amount the same'))
    await rows.commitFermentableOrderAmount(0, box('1'))
    steps.push(snap('order amount below the other rows'))
    await rows.commitFermentableOrderAmount(0, box(''))
    await rows.commitFermentableOrderAmount(0, box('-2'))
    steps.push(snap('order amount not a number'))
    canEdit = false
    await rows.commitFermentableOrderAmount(0, box('8'))
    canEdit = true
    steps.push(snap('order amount, viewer'))
    await rows.commitFermentableOrderAmount(2, box('3'))
    steps.push(snap('order amount, not on the list'))
    fail = new Set(['updateWantedItem', 'updateWantedItem:message'])
    await rows.commitFermentableOrderAmount(0, box('7.12345'))
    steps.push(snap('order amount refused'))
    fail = new Set()
    await rows.commitFermentableOrderAmount(0, box('7.12345'))
    steps.push(snap('order amount rounded and saved'))
    await rows.commitFermentableOrderAmount(99, box('1'))

    // Off the list.
    fail = new Set(['deleteWantedItem'])
    await rows.quickUnmarkOrdered(0)
    await rows.removeHopFromShoppingList(1)
    await rows.removeMiscFromShoppingList(0)
    steps.push(snap('removals refused'))
    fail = new Set()
    await rows.quickUnmarkOrdered(0)
    await rows.removeFromShoppingList(1)
    await rows.removeHopFromShoppingList(1)
    await rows.removeMiscFromShoppingList(0)
    await rows.removeMiscFromShoppingList(1)
    await rows.removeHopFromShoppingList(99)
    steps.push(snap('removed'))

    // Re-read meanwhile: the answer lands on the new row.
    let release: () => void = () => {}
    const hold = new Promise<void>((resolve) => (release = resolve))
    ledger.addToShoppingList.mockImplementationOnce(async (body: unknown) => {
      call('addToShoppingList', body)
      await hold
      return { id: 950 }
    })
    const pending = rows.quickMarkOrdered(0)
    rows.hydrateFermentablesFromBatch()
    release()
    await pending
    await flushPromises()
    steps.push(snap('marked while re-read'))

    expect(steps).toMatchSnapshot()
  })

  it('links and unlinks supplier products as before', async () => {
    const { rows, snap } = setup()
    const steps: unknown[] = []
    await loadAll(rows)
    snap('loaded')
    await rows.linkSupplierProduct('fermentable', 'Pale Ale Malt', 901)
    await rows.linkSupplierProduct('hop', 'Magnum', 904)
    await rows.linkSupplierProduct('misc', 'Irish Moss', 905)
    await rows.linkSupplierProduct('misc', 'Gypsum', 999)
    await rows.linkSupplierProduct('yeast', 'Pale Ale Malt', 1)
    await rows.linkSupplierProduct('hop', 'Nobody', 1)
    steps.push(snap('linked'))
    await rows.unlinkSupplierProduct('fermentable', 'Crystal 60')
    await rows.unlinkSupplierProduct('hop', 'Citra')
    await rows.unlinkSupplierProduct('misc', 'Gypsum')
    await rows.unlinkSupplierProduct('misc', 'Nobody')
    await rows.unlinkSupplierProduct('other', 'Citra')
    steps.push(snap('unlinked'))
    expect(steps).toMatchSnapshot()
  })

  it('copes with a failed stock read, a failed shopping-list read and an empty batch', async () => {
    const steps: unknown[] = []
    fail = new Set(['fetchBatchStock', 'fetchWantedItems'])
    const { rows, snap } = setup()
    await loadAll(rows)
    steps.push(snap('both reads failed'))
    fail = new Set()
    rows.hydrateMiscsFromBatch()
    await flushPromises()
    steps.push(snap('list read again after a failure'))

    const empty = setup({} as never)
    await loadAll(empty.rows)
    empty.scaleFactor.value = 3
    await flushPromises()
    steps.push(empty.snap('empty batch'))

    const none = setup(null as never)
    none.rows.hydrateFermentablesFromBatch()
    none.rows.hydrateHopsFromBatch()
    none.rows.hydrateMiscsFromBatch()
    none.rows.applySourcingFromBatch()
    await flushPromises()
    steps.push(none.snap('no batch'))
    expect(steps).toMatchSnapshot()
  })
})
