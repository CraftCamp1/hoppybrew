/**
 * Start Brew Day and the stock: the list of what comes out of it first, the
 * brew started by its button, what was taken with an undo, and a brew day
 * that starts whatever the stock does.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'

import { useApi } from '@/composables/useApi'
import { useBatchDetail } from '@/composables/useBatchDetail'
import { useBatches } from '@/composables/useBatches'
import { STOCK_LIST_PATIENCE_MS } from '@/composables/useBatchStock'
import { useToast } from '@/composables/useToast'
import { specGlobals } from '../utils/specGlobals'

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '7' }, query: {} }),
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
}))

const BATCH = { id: 7, batch_name: 'Test Bitter', batch_size: 20, status: 'planning', recipe_id: 3 }
const MALT = {
  inventory_item_type: 'fermentable', inventory_item_id: 31, name: 'Pale Malt', amount: 5, unit: 'kg',
  on_hand: 6, stock_item: { id: 1, name: 'Pale Malt', unit: 'kg', on_hand: 6 }, matched_by: 'name', status: 'open',
}
const OATS = { ...MALT, inventory_item_id: 32, name: 'Oats', amount: 1, stock_item: null, matched_by: null }
const ITEM = { id: 1, name: 'Pale Malt', category: 'fermentable', default_unit: 'kg', current_stock: 6 }
const DONE = { already_consumed: [], covered_by_import: [], ledger_skipped: [], ledger_warnings: [] }
const REF = { inventory_item_type: 'fermentable', inventory_item_id: 31 }

const STOCK = 'GET /batches/7/stock'
const STATUS = 'PUT /batches/7/status'
const TAKE = 'POST /batches/7/consume-ingredients'
const RETURN = 'POST /batches/7/return-ingredients'

type Reply = { status: number; body?: unknown } | 'never'
let routes: Record<string, Reply>
let calls: { key: string; body: unknown }[]
let host: { unmount: () => void } | null = null

const keys = () => calls.map((c) => c.key)
const sent = (key: string) => calls.filter((c) => c.key === key).map((c) => c.body)
const toasts = () => useToast().toasts.value
const press = async (label: string) => {
  toasts().find((t) => t.action?.label === label)!.action!.run()
  await flushPromises()
}

async function page() {
  let detail!: ReturnType<typeof useBatchDetail>
  host = mount(defineComponent({ setup() { detail = useBatchDetail(); return () => h('div') } }))
  await flushPromises()
  calls.length = 0
  return detail
}

beforeEach(() => {
  calls = []
  routes = {
    'GET /batches/7': { status: 200, body: BATCH },
    [STATUS]: { status: 200, body: { ...BATCH, status: 'brewing' } },
    [STOCK]: { status: 200, body: [MALT, OATS] },
    'GET /inventory/items': { status: 200, body: [ITEM] },
    [TAKE]: { status: 200, body: DONE },
    [RETURN]: { status: 200, body: { returned: [REF], not_taken: [] } },
  }
  specGlobals.clearNuxtState?.()
  useToast().clear()
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
    const key = `${(init.method || 'GET').toUpperCase()} ${url.replace(/^\/api/, '').split('?')[0]}`
    calls.push({ key, body: init.body ? JSON.parse(String(init.body)) : null })
    const reply = routes[key] ?? { status: 200, body: [] }
    if (reply === 'never') return await new Promise<never>(() => {})
    return {
      ok: reply.status < 300,
      status: reply.status,
      statusText: 'x',
      headers: new Headers(),
      json: async () => reply.body,
      text: async () => JSON.stringify(reply.body),
    }
  }))
  vi.stubGlobal('useApiConfig', () => ({
    apiBaseUrl: '',
    normalizePath: (p: string) => p,
    buildUrl: (p: string) => p,
  }))
  vi.stubGlobal('useApi', useApi)
  vi.stubGlobal('useBatches', useBatches)
  vi.stubGlobal('useToast', useToast)
  vi.spyOn(console, 'error').mockImplementation(() => {})
})

afterEach(() => {
  host?.unmount()
  host = null
  vi.useRealTimers()
  useToast().clear()
})

describe('Start Brew Day with something in stock', () => {
  it('shows the list first; its button starts the brew and then takes', async () => {
    const detail = await page()
    await detail.startBrewDay()
    expect(detail.stock.open.value).toBe(true)
    expect(detail.stock.mode.value).toBe('start')
    expect(keys()).not.toContain(STATUS)

    routes['GET /batches/7'] = { status: 200, body: { ...BATCH, status: 'brewing' } }
    await detail.confirmStock()
    expect(keys().indexOf(STATUS)).toBeLessThan(keys().indexOf(TAKE))
    // The oats were not found, so nothing is taken for them.
    expect(sent(TAKE)).toEqual([
      { ingredients: [{ ...REF, quantity_used: 5, unit: 'kg', stock_item_id: 1 }] },
    ])
    expect(detail.stock.open.value).toBe(false)
    expect(detail.viewingPhase.value).toBe('brewing')
    expect(toasts().map((t) => t.message)).toEqual(['1 ingredient taken from stock.'])
  })

  it('"Undo" puts it back', async () => {
    const detail = await page()
    await detail.startBrewDay()
    await detail.confirmStock()
    await press('Undo')
    expect(sent(RETURN)).toEqual([{ ingredients: [REF] }])
    expect(toasts().at(-1)!.message).toBe('1 ingredient put back into stock.')
  })

  it('nothing ticked starts the brew and takes nothing', async () => {
    const detail = await page()
    await detail.startBrewDay()
    detail.stock.rows.value.forEach((row) => (row.take = false))
    await detail.confirmStock()
    expect(keys()).toContain(STATUS)
    expect(keys()).not.toContain(TAKE)
  })

  it('a refused start takes nothing', async () => {
    routes[STATUS] = { status: 400, body: { detail: 'Not now' } }
    const detail = await page()
    await detail.startBrewDay()
    await detail.confirmStock()
    expect(keys()).not.toContain(TAKE)
    expect(toasts().map((t) => t.title)).toEqual(['Could not change phase'])
  })

  it('a take that fails leaves the brew started, says so, and offers the list', async () => {
    routes[TAKE] = { status: 500, body: { detail: 'boom' } }
    const detail = await page()
    await detail.startBrewDay()
    routes['GET /batches/7'] = { status: 200, body: { ...BATCH, status: 'brewing' } }
    await detail.confirmStock()
    expect(detail.viewingPhase.value).toBe('brewing')
    expect(toasts()).toHaveLength(1)
    expect(toasts()[0].message).toBe('The brew day has started, but nothing was taken from stock.')
    await press('Open the list')
    expect(detail.stock.open.value).toBe(true)
    expect(detail.stock.mode.value).toBe('menu')
  })

  it('names what there was less of than was taken', async () => {
    routes[TAKE] = { status: 200, body: { ...DONE, ledger_warnings: [{ ...REF, stock_item_id: 1 }] } }
    const detail = await page()
    await detail.startBrewDay()
    await detail.confirmStock()
    expect(toasts()[0]).toMatchObject({ variant: 'warning' })
    expect(toasts()[0].message).toContain('There was less than that of Pale Malt.')
  })
})

describe('the brew day starts without the list', () => {
  it('when there is nothing to take', async () => {
    routes[STOCK] = { status: 200, body: [{ ...MALT, status: 'taken' }] }
    const detail = await page()
    await detail.startBrewDay()
    expect(detail.stock.open.value).toBe(false)
    expect(keys()).toContain(STATUS)
    expect(toasts()).toEqual([])
  })

  it('when the stock cannot be read, and says so', async () => {
    routes[STOCK] = { status: 500, body: { detail: 'boom' } }
    const detail = await page()
    await detail.startBrewDay()
    expect(keys()).toContain(STATUS)
    expect(toasts().map((t) => t.message)).toEqual([
      'The brew day has started, but your stock could not be read, so nothing was taken from it.',
    ])
  })

  it('when the stock takes too long to answer', async () => {
    routes[STOCK] = 'never'
    const detail = await page()
    vi.useFakeTimers()
    const starting = detail.startBrewDay()
    await vi.advanceTimersByTimeAsync(STOCK_LIST_PATIENCE_MS - 1)
    expect(keys()).not.toContain(STATUS)
    await vi.advanceTimersByTimeAsync(1)
    await starting
    expect(keys()).toContain(STATUS)
  })

  it('and pressing twice starts it once', async () => {
    routes[STOCK] = { status: 200, body: [] }
    const detail = await page()
    await Promise.all([detail.startBrewDay(), detail.startBrewDay()])
    expect(sent(STATUS)).toHaveLength(1)
  })
})

describe('"Stock for this batch" in the menu', () => {
  it('takes for a brew that was started without it, without touching its phase', async () => {
    routes['GET /batches/7'] = { status: 200, body: { ...BATCH, status: 'fermenting' } }
    const detail = await page()
    await detail.stock.openFromMenu()
    await detail.confirmStock()
    expect(sent(TAKE)).toHaveLength(1)
    expect(keys()).not.toContain(STATUS)
    expect(detail.stock.open.value).toBe(false)
    // The planning cards read their stock again.
    expect(detail.stock.revision.value).toBe(1)
  })

  it('keeps the list open when the take fails', async () => {
    routes[TAKE] = { status: 500, body: { detail: 'boom' } }
    const detail = await page()
    await detail.stock.openFromMenu()
    await detail.confirmStock()
    expect(detail.stock.open.value).toBe(true)
    expect(toasts()[0].message).toContain('Nothing was taken from stock')
  })

  it('says when it was taken already, with no undo of what another did', async () => {
    routes[TAKE] = { status: 200, body: { ...DONE, already_consumed: [REF] } }
    const detail = await page()
    await detail.stock.openFromMenu()
    await detail.confirmStock()
    expect(toasts().map((t) => [t.message, t.action])).toEqual([['This was already taken from stock.', undefined]])
  })
})
