/**
 * The stock count's composables (#66), split out of pages/inventory/count.vue:
 * the count and its draft (useStockCount), the steps after counting
 * (useStockCountSteps) and Add an item (useStockCountAddItem), plus the look
 * helpers in stockCountView.ts. The ledger is a fake; the draft goes to
 * jsdom's localStorage.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick, ref } from 'vue'

import type { StockItem } from '@/composables/useInventoryLedger'
import { STOCK_COUNT_DRAFT_KEY } from '@/composables/stockCount'
import {
  formatCountChange,
  formatCountQuantity,
  newStockCountItem,
  stockCountDraftWhen,
  stockCountUnitFor,
} from '@/composables/stockCountView'
import { useStockCount } from '@/composables/useStockCount'
import { useStockCountAddItem } from '@/composables/useStockCountAddItem'
import { useStockCountSteps } from '@/composables/useStockCountSteps'

const withSetup = <T>(fn: () => T): T => {
  let result!: T
  mount(defineComponent({ setup() { result = fn(); return () => h('div') } }))
  return result
}

const stock = (id: number, name: string, category: string, current_stock: number, default_unit = 'g'): StockItem =>
  ({ id, name, category, default_unit, current_stock, is_active: true, created_at: '', updated_at: '' }) as StockItem

const ITEMS = [stock(1, 'Pilsner Malt', 'fermentable', 25, 'kg'), stock(2, 'Cascade', 'hop', 300), stock(3, 'US-05', 'yeast', 4, 'pkg')]

const fakeLedger = (opts: { failSave?: boolean; pages?: StockItem[][] } = {}) => {
  const calls: string[] = []
  const pages = opts.pages ?? [ITEMS]
  let page = 0
  const ledger: any = {
    fetchStockItems: vi.fn(async (params: any) => {
      calls.push(`items ${params.offset}`)
      return pages[page++ % pages.length]
    }),
    recordStockCount: vi.fn(async (body: any) => {
      calls.push(`count ${JSON.stringify(body)}`)
      if (opts.failSave) throw new Error('Stock item 2 not found')
      return { adjusted: 1, unchanged: 0, items: [{ stock_item_id: 1, name: 'Pilsner Malt', previous_quantity: 25, counted_quantity: 24, difference: -1, unit: 'kg', transaction_id: 9 }] }
    }),
    createStockItem: vi.fn(async (body: any) => {
      calls.push(`create ${JSON.stringify(body)}`)
      return stock(4, body.name, body.category, 5, body.default_unit)
    }),
  }
  return { ledger, calls }
}

beforeEach(() => localStorage.clear())
afterEach(() => vi.useRealTimers())

describe('stockCountView', () => {
  it('writes quantities and changes with their unit', () => {
    expect(formatCountQuantity(1.5, 'kg')).toBe('1.5 kg')
    expect(formatCountQuantity(2, '')).toBe('2')
    expect(formatCountChange({ difference: -0.5, unit: 'kg' })).toMatch(/0\.5 kg$/)
    expect(formatCountChange({ difference: null, unit: 'g' })).toMatch(/0 g$/)
  })

  it('opens Add an item in the category on screen, with its usual unit', () => {
    expect(newStockCountItem('  Citra ', 'hop')).toEqual({ name: 'Citra', category: 'hop', default_unit: 'g' })
    expect(newStockCountItem('', 'all')).toEqual({ name: '', category: 'fermentable', default_unit: 'kg' })
    expect(stockCountUnitFor('yeast')).toBe('pkg')
    expect(stockCountUnitFor('equipment')).toBe('g')
  })

  it('says when a draft was last changed, or nothing', () => {
    expect(stockCountDraftWhen(undefined)).toBe('')
    expect(stockCountDraftWhen('2026-12-10T18:00:00Z')).not.toBe('')
  })
})

describe('useStockCount', () => {
  it('reads the list in pages of 500 until a short page', async () => {
    const full = Array.from({ length: 500 }, (_, i) => stock(i + 10, `Item ${i}`, 'misc', 1))
    const { ledger, calls } = fakeLedger({ pages: [full, ITEMS] })
    const count = withSetup(() => useStockCount(ledger))
    await count.start()
    expect(calls).toEqual(['items 0', 'items 500'])
    expect(count.items.value).toHaveLength(503)
    expect(count.loading.value).toBe(false)
  })

  it('keeps the count in localStorage once there is no draft waiting', async () => {
    const count = withSetup(() => useStockCount(fakeLedger().ledger))
    await count.start()
    count.setCount(1, '24')
    await nextTick()
    const draft = JSON.parse(localStorage.getItem(STOCK_COUNT_DRAFT_KEY)!)
    expect(draft.entries).toEqual({ 1: '24' })
    expect(count.progress.value.counted).toBe(1)
    count.clearRow(count.rows.value[0])
    expect(count.hasEntries.value).toBe(false)
  })

  it('offers a draft found on arrival, and writes nothing until it is decided', async () => {
    localStorage.setItem(STOCK_COUNT_DRAFT_KEY, JSON.stringify({ version: 1, entries: { 2: '250', 99: '1' }, note: 'winter', updatedAt: '2026-12-10T18:00:00Z' }))
    const count = withSetup(() => useStockCount(fakeLedger().ledger))
    await count.start()
    expect(count.pendingDraftCount.value).toBe(2)
    const stored = localStorage.getItem(STOCK_COUNT_DRAFT_KEY)
    count.setCount(3, '4')
    await nextTick()
    expect(localStorage.getItem(STOCK_COUNT_DRAFT_KEY)).toBe(stored)
    count.continueDraft()
    expect(count.entries.value).toEqual({ 2: '250' })
    expect(count.droppedFromDraft.value).toBe(1)
    expect(count.note.value).toBe('winter')
  })

  it('discards a draft found on arrival', async () => {
    localStorage.setItem(STOCK_COUNT_DRAFT_KEY, JSON.stringify({ version: 1, entries: { 2: '250' }, updatedAt: '2026-12-10T18:00:00Z' }))
    const count = withSetup(() => useStockCount(fakeLedger().ledger))
    await count.start()
    count.discardDraft()
    expect(count.pendingDraft.value).toBeNull()
    expect(localStorage.getItem(STOCK_COUNT_DRAFT_KEY)).toBeNull()
  })

  it('keeps a row just counted on screen under "only uncounted" until the filters change', async () => {
    const count = withSetup(() => useStockCount(fakeLedger().ledger))
    await count.start()
    count.onlyUncounted.value = true
    await nextTick()
    count.noneLeft(count.rows.value[1])
    expect(count.visibleRows.value.map((r) => r.id)).toContain(2)
    count.search.value = 'c'
    await nextTick()
    count.search.value = ''
    await nextTick()
    expect(count.visibleRows.value.map((r) => r.id)).not.toContain(2)
    count.sameAsApp(count.rows.value[2])
    expect(count.entries.value['3']).toBe('4')
    count.resetFilters()
    expect([count.search.value, count.category.value, count.onlyUncounted.value]).toEqual(['', 'all', false])
  })
})

describe('useStockCountSteps', () => {
  const setup = async (opts: { failSave?: boolean; readOnly?: boolean; confirmed?: boolean } = {}) => {
    const { ledger, calls } = fakeLedger(opts)
    const scrollToRow = vi.fn(async () => {})
    const toTop = vi.fn()
    const count = withSetup(() => useStockCount(ledger))
    const steps = useStockCountSteps({
      ledger,
      count,
      readOnly: ref(!!opts.readOnly),
      scrollToRow,
      toTop,
      confirm: () => opts.confirmed ?? true,
    })
    await count.start()
    calls.length = 0
    return { count, steps, calls, scrollToRow, toTop }
  }

  it('sends the first count that is not a number into view instead of reviewing', async () => {
    const { count, steps, scrollToRow } = await setup()
    count.search.value = 'cas'
    count.setCount(1, 'abc')
    steps.review()
    expect(steps.step.value).toBe('count')
    expect(count.search.value).toBe('')
    expect(scrollToRow).toHaveBeenCalledWith(1, true)
  })

  it('reviews with the day the count was started, saves, and empties the count', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-12-08T10:00:00'))
    const { count, steps, calls, toTop } = await setup()
    count.setCount(1, '24')
    await nextTick()
    vi.setSystemTime(new Date('2026-12-10T10:00:00'))
    steps.review()
    expect(steps.step.value).toBe('review')
    expect(steps.countDate.value).toBe('2026-12-08')
    expect(toTop).toHaveBeenCalled()
    await steps.save()
    await flushPromises()
    expect(calls[0]).toMatch(/^count \{"items":\[\{"stock_item_id":1,"counted_quantity":24\}\],"count_date":"2026-12-08"/)
    expect(calls[1]).toBe('items 0')
    expect(steps.step.value).toBe('done')
    expect(steps.notCounted.value).toBe(2)
    expect(steps.adjustedLines.value).toHaveLength(1)
    expect(count.entries.value).toEqual({})
    expect(localStorage.getItem(STOCK_COUNT_DRAFT_KEY)).toBeNull()
    steps.countAgain()
    expect(steps.step.value).toBe('count')
    expect(steps.result.value).toBeNull()
  })

  it('keeps the count when the save is refused, and reloads on request', async () => {
    const { count, steps, calls } = await setup({ failSave: true })
    count.setCount(1, '24')
    steps.review()
    await steps.save()
    expect(steps.saveError.value).toBe('Stock item 2 not found')
    expect(steps.step.value).toBe('review')
    expect(count.entries.value).toEqual({ 1: '24' })
    await steps.refreshAfterError()
    expect(calls.at(-1)).toBe('items 0')
    expect(steps.saveError.value).toBeNull()
    expect(steps.step.value).toBe('count')
  })

  it('does not save for a viewer, and starts over only when confirmed', async () => {
    const viewer = await setup({ readOnly: true })
    viewer.count.setCount(1, '24')
    await viewer.steps.save()
    expect(viewer.calls).toEqual([])
    const declined = await setup({ confirmed: false })
    declined.count.setCount(1, '24')
    declined.steps.startOver()
    expect(declined.count.hasEntries.value).toBe(true)
    const { count, steps } = await setup()
    count.setCount(1, '24')
    steps.startOver()
    expect(count.hasEntries.value).toBe(false)
  })
})

describe('useStockCountAddItem', () => {
  it('adds the item with nothing on hand, clears the filters and goes to its row', async () => {
    const { ledger, calls } = fakeLedger()
    const toast = { success: vi.fn() }
    const scrollToRow = vi.fn(async () => {})
    const count = withSetup(() => useStockCount(ledger))
    const add = withSetup(() => useStockCountAddItem({ ledger, count, toast, scrollToRow }))
    await count.start()
    count.category.value = 'hop'
    add.openAddItem(' Citra ')
    expect(add.newItem.value).toEqual({ name: 'Citra', category: 'hop', default_unit: 'g' })
    add.newItem.value.category = 'yeast'
    await nextTick()
    expect(add.newItem.value.default_unit).toBe('pkg')
    add.unitChosen.value = true
    add.newItem.value.default_unit = 'g'
    add.newItem.value.category = 'misc'
    await nextTick()
    expect(add.newItem.value.default_unit).toBe('g')
    await add.addItem()
    expect(calls.at(-1)).toBe('create {"name":"Citra","category":"misc","default_unit":"g"}')
    expect(count.items.value.at(-1)).toMatchObject({ id: 4, current_stock: 0 })
    expect(add.showAddItem.value).toBe(false)
    expect(count.category.value).toBe('all')
    expect(toast.success).toHaveBeenCalledWith('Citra added. Type how much there is.')
    expect(scrollToRow).toHaveBeenCalledWith(4, true)
  })

  it('shows why an add was refused, and adds nothing without a name', async () => {
    const { ledger } = fakeLedger()
    ledger.createStockItem = vi.fn(async () => { throw new Error('A stock item with this name exists') })
    const count = withSetup(() => useStockCount(ledger))
    const add = withSetup(() => useStockCountAddItem({ ledger, count, toast: undefined, scrollToRow: vi.fn(async () => {}) }))
    add.openAddItem('')
    await add.addItem()
    expect(ledger.createStockItem).not.toHaveBeenCalled()
    add.newItem.value.name = 'Cascade'
    await add.addItem()
    expect(add.addItemError.value).toBe('A stock item with this name exists')
    expect(add.addingItem.value).toBe(false)
  })
})
