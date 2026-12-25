/**
 * What `useInventoryLedger`, `useBatches` and `useSupplierScraper` send and
 * hand back, pinned before they were split into modules (#66) and unchanged
 * after: the names each returns, the names each module exports, and for every
 * function the request it makes (method, URL, body, in order), the shared
 * state it leaves and the message a refusal carries.
 *
 * `fetch` (and `$fetch`) are stubbed, and `useApi` is the real one, so the
 * requests below are the ones the app sends.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, isRef, ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'

import { useApi } from '@/composables/useApi'
import { useToast } from '@/composables/useToast'
import * as ledgerModule from '@/composables/useInventoryLedger'
import * as batchesModule from '@/composables/useBatches'
import * as scraperModule from '@/composables/useSupplierScraper'
import { atBrewerTime, restoreClock } from '../utils/brewerClock'

interface Sent {
  method: string
  url: string
  body: unknown
}
let sent: Sent[]
/** The next answers, by `METHOD path`; anything else is a 200. */
let refusals: Map<string, { status: number; body: unknown }>

const LISTS = [
  /\/inventory\/items$/,
  /\/inventory\/wanted$/,
  /\/inventory\/transactions$/,
  /\/attachments$/,
  /\/tasks$/,
  /\/schedule$/,
  /\/batches$/,
  /\/logs$/,
  /\/unmatched$/,
  /\/price-history$/,
]

const bodyOf = (init?: RequestInit): unknown => {
  const raw = init?.body
  if (raw == null) return null
  if (typeof raw === 'string') {
    try {
      return JSON.parse(raw)
    } catch {
      return raw
    }
  }
  if (raw instanceof FormData) {
    return Object.fromEntries(
      [...raw.entries()].map(([k, v]) => [k, typeof v === 'string' ? v : `<file ${(v as File).name}>`])
    )
  }
  return String(raw)
}

const answerFor = (method: string, url: string) => {
  const path = new URL(url, 'http://x').pathname
  const refused = refusals.get(`${method} ${path}`)
  if (refused) {
    refusals.delete(`${method} ${path}`)
    return { ok: false, status: refused.status, body: refused.body }
  }
  if (method === 'DELETE') return { ok: true, status: 204, body: null }
  if (method === 'GET' && LISTS.some((re) => re.test(path))) return { ok: true, status: 200, body: [] }
  if (path.endsWith('/package')) return { ok: true, status: 200, body: { batch: { id: '7', status: 'packaging' } } }
  return { ok: true, status: 200, body: { id: 7, path, total: 12, unmatched_count: 3, pending_review_count: 1 } }
}

const fetchStub = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
  const url = String(input)
  const method = (init?.method || 'GET').toUpperCase()
  sent.push({ method, url: url.replace('http://localhost:8000', ''), body: bodyOf(init) })
  const a = answerFor(method, url)
  return {
    ok: a.ok,
    status: a.status,
    statusText: a.ok ? 'OK' : 'Refused',
    headers: new Headers({ 'content-type': 'application/json' }),
    json: () => Promise.resolve(a.body),
    text: () => Promise.resolve(JSON.stringify(a.body)),
    clone() {
      return this
    },
  }
})

const dollarFetchStub = vi.fn(async (url: string, opts?: { method?: string; body?: string }) => {
  sent.push({
    method: `$fetch ${opts?.method ?? 'GET'}`,
    url: url.replace('http://localhost:8000', ''),
    body: opts?.body ? JSON.parse(opts.body) : null,
  })
  return { id: 99 }
})

/** Run `fn`, and give back what it resolved or the message it rejected with. */
const settle = async (fn: () => unknown): Promise<unknown> => {
  try {
    const value = await fn()
    if (value === undefined) return '<undefined>'
    // `useApi` answers and the batch list's results hold refs: their values.
    if (value && typeof value === 'object' && !Array.isArray(value)) {
      const plain = Object.fromEntries(
        Object.entries(value).map(([k, v]) => [k, isRef(v) ? v.value : v])
      )
      return JSON.parse(JSON.stringify(plain))
    }
    return JSON.parse(JSON.stringify(value))
  } catch (e) {
    const err = e as Error & { status?: number }
    return { rejected: err.message, status: err.status ?? null }
  }
}

const hosts: Array<{ unmount: () => void }> = []
const withSetup = <T>(fn: () => T): T => {
  let result!: T
  hosts.push(mount(defineComponent({ setup() { result = fn(); return () => h('div') } })))
  return result
}

beforeEach(() => {
  sent = []
  refusals = new Map()
  fetchStub.mockClear()
  useToast().clear()
  ;(globalThis as { clearNuxtState?: () => void }).clearNuxtState?.()
  ;(globalThis as Record<string, unknown>).useApi = useApi
  ;(globalThis as Record<string, unknown>).useApiConfig = vi.fn(() => ({
    apiBaseUrl: 'http://localhost:8000',
    buildUrl: (path: string) => `http://localhost:8000${path.startsWith('/') ? path : `/${path}`}`,
    normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
  }))
  vi.stubGlobal('fetch', fetchStub)
  vi.stubGlobal('$fetch', dollarFetchStub)
  atBrewerTime('2026-12-12T20:30:00Z')
})

afterEach(() => {
  while (hosts.length) hosts.pop()!.unmount()
  vi.unstubAllGlobals()
  restoreClock()
  useToast().clear()
})

describe('useInventoryLedger', () => {
  it('exports the same names', () => {
    expect(Object.keys(ledgerModule).sort()).toEqual([
      'adjustmentRequestBody',
      'markAsOrderedRequestBody',
      'markAsShippedRequestBody',
      'purchaseRequestBody',
      'receiveOrderRequestBody',
      'usageRequestBody',
      'useInventoryLedger',
      'wantedItemRequestBody',
      'wantedItemUpdateRequestBody',
    ])
  })

  it('returns the same functions, in the same order', () => {
    expect(Object.keys(ledgerModule.useInventoryLedger())).toEqual([
      'fetchStockItems',
      'fetchStockItem',
      // Added after the split: a batch's ingredients with their stock.
      'fetchBatchStock',
      'createStockItem',
      'createStockItemFromProduct',
      'updateStockItem',
      'deleteStockItem',
      'fetchTransactions',
      'recordPurchase',
      'recordUsage',
      'recordAdjustment',
      'recordStockCount',
      'fetchWantedItems',
      'fetchWantedItem',
      'fetchOrderItems',
      'addToShoppingList',
      'addProductToShoppingList',
      'updateWantedItem',
      'markAsOrdered',
      'markAsShipped',
      'receiveOrder',
      // Added by #701 after the split: a line that is not goods, received without stock.
      'receiveWithoutStock',
      'deleteWantedItem',
      'fetchOrderAttachments',
      'uploadOrderAttachment',
      'deleteOrderAttachment',
      // Added by #715.2: Edit Order's rename, which takes the files along.
      'renameOrder',
      'fetchDashboard',
      'fetchCostAnalysis',
      'fetchItemCostHistory',
      'useStockItems',
      'useShoppingList',
    ])
  })

  it('sends the same request from every function', async () => {
    const l = ledgerModule.useInventoryLedger()
    const results: Record<string, unknown> = {}
    const calls: Array<[string, () => unknown]> = [
      ['fetchStockItems()', () => l.fetchStockItems()],
      ['fetchStockItems(all)', () => l.fetchStockItems({ category: 'hop', product_id: 0, search: 'cit', low_stock_only: true, active_only: false, limit: 5, offset: 10 })],
      ['fetchStockItem', () => l.fetchStockItem(3)],
      ['fetchStockItem(tx)', () => l.fetchStockItem(3, true)],
      ['fetchBatchStock', () => l.fetchBatchStock(7)],
      ['createStockItem', () => l.createStockItem({ name: 'Citra', category: 'hop', default_unit: 'g' })],
      ['createStockItemFromProduct', () => l.createStockItemFromProduct(4)],
      ['updateStockItem', () => l.updateStockItem(3, { notes: 'cold' })],
      ['deleteStockItem', () => l.deleteStockItem(3)],
      ['fetchTransactions()', () => l.fetchTransactions()],
      ['fetchTransactions(all)', () => l.fetchTransactions({ stock_item_id: 3, transaction_type: 'use', batch_id: 2, from_date: '2026-01-01', to_date: '2026-12-31', limit: 5, offset: 5 })],
      ['recordPurchase', () => l.recordPurchase({ stock_item_id: 3, quantity: 100, unit: 'g', unit_cost: 0.05, currency: '', supplier_id: '', manufacture_date: '', order_id: 0, notes: 'x' })],
      ['recordUsage', () => l.recordUsage({ stock_item_id: 3, batch_id: 0, quantity: 10, unit: 'g', lot_number: '' })],
      ['recordAdjustment', () => l.recordAdjustment({ stock_item_id: 3, new_quantity: 5, unit: 'g', reason: 'count', location: '' })],
      ['recordStockCount', () => l.recordStockCount({ items: [{ stock_item_id: 3, counted_quantity: 4 }], count_date: '2026-12-12' })],
      ['fetchWantedItems()', () => l.fetchWantedItems()],
      ['fetchWantedItems(all)', () => l.fetchWantedItems({ status: 'ordered', category: 'hop', priority: 'high' })],
      ['fetchWantedItem', () => l.fetchWantedItem(8)],
      ['fetchOrderItems', () => l.fetchOrderItems()],
      ['addToShoppingList', () => l.addToShoppingList({ custom_name: 'Oats', quantity: 2, unit: 'kg', category: '', priority: '', estimated_cost: '', recipe_id: 0, notes: '' })],
      ['addProductToShoppingList', () => l.addProductToShoppingList(5)],
      ['addProductToShoppingList(all)', () => l.addProductToShoppingList(5, 3, 'urgent', 'brew day')],
      ['updateWantedItem', () => l.updateWantedItem(8, { quantity: 3, order_cost: '', status: 'ordered', notes: undefined })],
      ['markAsOrdered', () => l.markAsOrdered(8, { supplier_id: '2', order_reference: 'PO-1', order_cost: '' })],
      ['markAsShipped', () => l.markAsShipped(8, { tracking_number: 'T1', expected_delivery: '' })],
      ['receiveOrder', () => l.receiveOrder(8, { received_quantity: 2, unit: 'kg', unit_cost: 1.5, expiry_date: '', create_stock_item: false })],
      ['deleteWantedItem', () => l.deleteWantedItem(8)],
      ['fetchOrderAttachments', () => l.fetchOrderAttachments('PO 1/2')],
      ['uploadOrderAttachment', () => l.uploadOrderAttachment('PO 1/2', new File(['x'], 'invoice.pdf'), 'receipt', 'paid')],
      ['deleteOrderAttachment', () => l.deleteOrderAttachment('PO 1/2', 6)],
      ['renameOrder', () => l.renameOrder('PO 1/2', 3, 'PO 2/3')],
      ['fetchDashboard', () => l.fetchDashboard()],
      ['fetchCostAnalysis()', () => l.fetchCostAnalysis()],
      ['fetchCostAnalysis(all)', () => l.fetchCostAnalysis({ from_date: '2026-01-01', to_date: '2026-06-30' })],
      ['fetchItemCostHistory', () => l.fetchItemCostHistory(3)],
    ]
    for (const [name, call] of calls) {
      const before = sent.length
      results[name] = { result: await settle(call), sent: sent.slice(before) }
    }
    expect(results).toMatchSnapshot()
  })

  it('words a refusal the same way', async () => {
    const l = ledgerModule.useInventoryLedger()
    refusals.set('GET /api/inventory/items/1', { status: 404, body: { detail: 'Stock item not found' } })
    refusals.set('POST /api/inventory/wanted', { status: 422, body: { detail: [{ msg: 'Field required' }] } })
    refusals.set('POST /api/inventory/wanted/2/order', { status: 409, body: { detail: [{ loc: ['x'] }] } })
    refusals.set('PUT /api/inventory/wanted/2', { status: 400, body: { detail: { code: 'bad' } } })
    refusals.set('DELETE /api/inventory/wanted/2', { status: 500, body: { message: 'Database down' } })
    refusals.set('GET /api/inventory/dashboard', { status: 503, body: null })
    refusals.set('POST /api/inventory/orders/PO/attachments', { status: 413, body: null })
    expect({
      item: await settle(() => l.fetchStockItem(1)),
      add: await settle(() => l.addToShoppingList({ quantity: 1 })),
      order: await settle(() => l.markAsOrdered(2, { supplier_id: 1 })),
      update: await settle(() => l.updateWantedItem(2, { quantity: 1 })),
      remove: await settle(() => l.deleteWantedItem(2)),
      dashboard: await settle(() => l.fetchDashboard()),
      upload: await settle(() => l.uploadOrderAttachment('PO', new File(['x'], 'big.pdf'))),
    }).toMatchSnapshot()
  })

  it('loads the reactive lists the same way', async () => {
    // Fake the debounce timers and keep the brewer's clock: replacing the fake
    // timers without 'Date' let the real date into the URLs' \`today=\`, so the
    // snapshot only matched on the day it was recorded.
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'] })
    vi.setSystemTime(new Date('2026-12-12T20:30:00Z'))
    const search = ref('')
    const { stock, shopping } = withSetup(() => {
      const l = ledgerModule.useInventoryLedger()
      return {
        stock: l.useStockItems({ category: 'hop', search, lowStockOnly: true }),
        shopping: l.useShoppingList({ status: 'wanted' }),
      }
    })
    await flushPromises()
    search.value = 'ci'
    await flushPromises()
    search.value = 'cit'
    await flushPromises()
    vi.advanceTimersByTime(300)
    await flushPromises()
    refusals.set('GET /api/inventory/wanted', { status: 500, body: { detail: 'down' } })
    await shopping.reload()
    vi.useRealTimers()
    expect({
      sent,
      stock: { items: stock.items.value, loading: stock.loading.value, error: stock.error.value },
      shopping: { items: shopping.items.value, loading: shopping.loading.value, error: shopping.error.value },
    }).toMatchSnapshot()
  })
})

describe('useBatches', () => {
  it('exports the same names', () => {
    expect(Object.keys(batchesModule).sort()).toEqual(['useBatches'])
  })

  it('returns the same names, in the same order', () => {
    expect(Object.keys(batchesModule.useBatches())).toEqual([
      'batches',
      'currentBatch',
      'loading',
      'error',
      'refresh',
      'fetchAll',
      'fetchOne',
      'reloadOne',
      'create',
      'update',
      'updateStatus',
      'updateConditioning',
      'updateCarbonationPlan',
      'updateBrewVolumes',
      'saveIngredientAmount',
      'scale',
      'packageBatch',
      'fetchPackageDefaults',
      'fetchWorkflowHistory',
      'fetchValidTransitions',
      'remove',
      'getActiveBatches',
      'getBatchesByStatus',
      'fetchTasks',
      'fetchAllTasks',
      'createTask',
      'updateTask',
      'deleteTask',
      'reorderTasks',
      'fetchSchedule',
      'saveSchedule',
      'startBatch',
      'createBatchFromForm',
      'saveBrewDayState',
    ])
  })

  it('sends the same request from every function and leaves the same state', async () => {
    const b = batchesModule.useBatches()
    const results: Record<string, unknown> = {}
    const state = () => ({
      batches: JSON.parse(JSON.stringify(b.batches.value)),
      currentBatch: JSON.parse(JSON.stringify(b.currentBatch.value)),
      loading: b.loading.value,
      error: b.error.value,
    })
    const calls: Array<[string, () => unknown]> = [
      ['fetchAll', () => b.fetchAll()],
      ['create', () => b.create({ recipe_id: '1', batch_name: 'Pale', batch_number: 1, batch_size: 20, brewer: 'x', brew_date: '2026-12-12' } as never)],
      ['fetchOne', () => b.fetchOne('7')],
      ['reloadOne', () => b.reloadOne(7)],
      ['update', () => b.update(7, { notes: 'n' })],
      ['updateStatus', () => b.updateStatus('7', { status: 'brewing' } as never)],
      ['updateConditioning', () => b.updateConditioning('7', { conditioning_method: 'forced' } as never)],
      ['updateBrewVolumes', () => b.updateBrewVolumes('7', { mash_volume: 30 } as never)],
      ['saveIngredientAmount', () => b.saveIngredientAmount(7, 'hops', 12, 30)],
      ['scale', () => b.scale(7, 25)],
      ['packageBatch', () => b.packageBatch('7', { packaging_date: '2026-12-12' } as never)],
      ['fetchPackageDefaults', () => b.fetchPackageDefaults()],
      ['fetchWorkflowHistory', () => b.fetchWorkflowHistory('7')],
      ['fetchValidTransitions', () => b.fetchValidTransitions('7')],
      ['getActiveBatches', () => b.getActiveBatches()],
      ['getBatchesByStatus', () => b.getBatchesByStatus('packaging')],
      ['fetchTasks', () => b.fetchTasks(7)],
      ['fetchAllTasks', () => b.fetchAllTasks()],
      ['createTask', () => b.createTask(7, { title: 'Dry hop' } as never)],
      ['updateTask', () => b.updateTask(7, 3, { completed: true } as never)],
      ['deleteTask', () => b.deleteTask(7, 3)],
      ['reorderTasks', () => b.reorderTasks(7, [3, 1, 2])],
      ['fetchSchedule', () => b.fetchSchedule(7)],
      ['saveSchedule', () => b.saveSchedule(7, [{ id: 1 }] as never)],
      ['startBatch', () => b.startBatch({ recipe_id: 1 })],
      ['createBatchFromForm', () => b.createBatchFromForm({ recipe_id: 2 })],
      ['saveBrewDayState', () => b.saveBrewDayState(7, { step: 3 })],
      ['remove', () => b.remove('7')],
      ['refresh', () => b.refresh()],
    ]
    for (const [name, call] of calls) {
      const before = sent.length
      const result = await settle(call)
      results[name] = { result, sent: sent.slice(before), state: state() }
    }
    expect(results).toMatchSnapshot()
  })

  it('handles a refusal the same way', async () => {
    const b = batchesModule.useBatches()
    refusals.set('PUT /batches/7', { status: 422, body: { detail: 'Bad name' } })
    refusals.set('PATCH /batches/7/ingredients/hops/12', { status: 404, body: { detail: 'No such row' } })
    refusals.set('POST /batches/7/scale', { status: 422, body: { detail: [{ msg: 'Too big', loc: ['body'] }] } })
    refusals.set('PUT /batches/7/status', { status: 400, body: { detail: 'Invalid status transition' } })
    refusals.set('POST /batches/7/package', { status: 409, body: { detail: 'Not conditioning' } })
    refusals.set('POST /batches', { status: 400, body: { detail: 'No recipe' } })
    const out = {
      update: await settle(() => b.update(7, { notes: 'n' })),
      amount: await settle(() => b.saveIngredientAmount(7, 'hops', 12, 30)),
      scale: await settle(() => b.scale(7, 900)),
      status: await settle(async () => {
        const r = await b.updateStatus('7', { status: 'packaging' } as never)
        return { data: r.data, error: r.error.value }
      }),
      package: await settle(async () => {
        const r = await b.packageBatch('7', {} as never)
        return { data: r.data.value, error: r.error.value }
      }),
      form: await settle(() => b.createBatchFromForm({})),
      error: b.error.value,
      loading: b.loading.value,
      toasts: useToast().toasts.value.map((t) => `${t.variant}: ${t.message}`),
      sent,
    }
    expect(out).toMatchSnapshot()
  })
})

describe('useSupplierScraper', () => {
  it('exports the same names', () => {
    expect(Object.keys(scraperModule).sort()).toEqual(['useSupplierScraper'])
  })

  it('returns the same names, in the same order', () => {
    expect(Object.keys(scraperModule.useSupplierScraper())).toEqual([
      'suppliers',
      'selectedSupplier',
      'products',
      'scraperLogs',
      'loading',
      'error',
      'stats',
      'productTotals',
      'fetchProductStats',
      'fetchSuppliers',
      'getSupplier',
      'createSupplier',
      'updateSupplier',
      'deleteSupplier',
      'getSupplierDeleteImpact',
      'getScraperConfig',
      'createScraperConfig',
      'saveScraperConfig',
      'triggerScrape',
      'fetchScraperLogs',
      'importCsv',
      'fetchProducts',
      'fetchUnmatchedProducts',
      'getProduct',
      'createProduct',
      'updateProduct',
      'refreshProductDetails',
      'deleteProduct',
      'fetchProductPriceHistory',
      'findMatches',
      'linkProduct',
      'matchAllProducts',
      'getMatchStatusColor',
      'getMatchStatusLabel',
      'formatPrice',
      'getCountryFlag',
    ])
  })

  it('sends the same request from every function and leaves the same state', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const s = scraperModule.useSupplierScraper()
    const state = () => ({
      suppliers: JSON.parse(JSON.stringify(s.suppliers.value)),
      selectedSupplier: JSON.parse(JSON.stringify(s.selectedSupplier.value)),
      products: JSON.parse(JSON.stringify(s.products.value)),
      scraperLogs: JSON.parse(JSON.stringify(s.scraperLogs.value)),
      loading: s.loading.value,
      error: s.error.value,
      stats: s.stats.value,
    })
    const results: Record<string, unknown> = {}
    const calls: Array<[string, () => unknown]> = [
      ['fetchProductStats', () => s.fetchProductStats()],
      ['fetchSuppliers', () => s.fetchSuppliers()],
      ['fetchSuppliers(active)', () => s.fetchSuppliers(true)],
      ['getSupplier', () => s.getSupplier(7)],
      ['createSupplier', () => s.createSupplier({ name: 'Example Homebrew Shop', website_url: 'https://m.example', is_active: true } as never)],
      ['updateSupplier', () => s.updateSupplier(7, { id: 7, name: 'Example Homebrew Shop 2', created_at: 'x' } as never)],
      ['getScraperConfig', () => s.getScraperConfig(7)],
      ['createScraperConfig', () => s.createScraperConfig(7, { scraper_type: 'html', selectors: {} } as never)],
      ['saveScraperConfig', () => s.saveScraperConfig(7, { id: 1, supplier_id: 7, selectors: { a: 'b' } } as never)],
      ['triggerScrape', () => s.triggerScrape(7)],
      ['triggerScrape(full)', () => s.triggerScrape(7, { fullScrape: true, fetchDetails: true, categories: ['hops'] })],
      ['fetchScraperLogs', () => s.fetchScraperLogs(7, 5)],
      ['importCsv', () => s.importCsv(7, new File(['a,b'], 'p.csv'))],
      ['fetchProducts()', () => s.fetchProducts()],
      ['fetchProducts(all)', () => s.fetchProducts({ supplier_id: 7, category: 'hop', match_status: 'pending', in_stock: false, needs_review: true, limit: 20 })],
      ['fetchUnmatchedProducts', () => s.fetchUnmatchedProducts(7)],
      ['getProduct', () => s.getProduct(9)],
      ['createProduct', () => s.createProduct({ supplier_id: 7, name: 'Citra' } as never)],
      ['updateProduct', () => s.updateProduct(9, { name: 'Citra 2' })],
      ['refreshProductDetails', () => s.refreshProductDetails(9)],
      ['fetchProductPriceHistory', () => s.fetchProductPriceHistory(9)],
      ['findMatches', () => s.findMatches(7, 9)],
      ['linkProduct', () => s.linkProduct(7, 9, 'hop', 3)],
      ['matchAllProducts', () => s.matchAllProducts(7)],
      ['deleteProduct', () => s.deleteProduct(7)],
      ['deleteSupplier', () => s.deleteSupplier(7)],
      ['display', () => ({
        colors: ['pending', 'matched', 'no_match', 'low_confidence', 'manually_linked', 'other'].map(s.getMatchStatusColor),
        labels: ['pending', 'matched', 'no_match', 'low_confidence', 'manually_linked', 'other'].map(s.getMatchStatusLabel),
        prices: [s.formatPrice(), s.formatPrice(3.5), s.formatPrice(3.5, 'CZK')],
        flags: [s.getCountryFlag('sk'), s.getCountryFlag('DK')],
      })],
    ]
    for (const [name, call] of calls) {
      const before = sent.length
      const result = await settle(call)
      results[name] = { result, sent: sent.slice(before), state: state() }
    }
    expect(results).toMatchSnapshot()
  })

  it('handles a refusal the same way', async () => {
    const errors = vi.spyOn(console, 'error').mockImplementation(() => {})
    const s = scraperModule.useSupplierScraper()
    for (const [key, status, body] of [
      ['GET /api/supplier-products', 500, null],
      ['GET /api/suppliers', 500, null],
      ['GET /api/suppliers/7', 404, { detail: 'nope' }],
      ['POST /api/suppliers', 409, { detail: 'Supplier exists' }],
      ['GET /api/suppliers/7/scraper-config', 404, null],
      ['POST /api/suppliers/7/scraper-config', 422, { detail: 'Bad selectors' }],
      ['PUT /api/suppliers/7/scraper-config', 422, { detail: 'x' }],
      ['POST /api/suppliers/7/scrape', 400, { detail: 'No active scraper configuration found' }],
      ['POST /api/suppliers/7/import-csv', 413, null],
      ['GET /api/supplier-products/9', 404, null],
      ['POST /api/suppliers/7/products/9/link', 500, null],
      ['DELETE /api/supplier-products/9', 409, { detail: 'In use' }],
    ] as const) {
      refusals.set(key, { status, body })
    }
    const out: Record<string, unknown> = {}
    out.stats = await settle(() => s.fetchProductStats())
    out.list = await settle(() => s.fetchSuppliers())
    out.listError = s.error.value
    out.one = await settle(() => s.getSupplier(7))
    out.create = await settle(() => s.createSupplier({ name: 'Example Homebrew Shop' } as never))
    out.config = await settle(() => s.getScraperConfig(7))
    out.createConfig = await settle(() => s.createScraperConfig(7, {} as never))
    out.createConfigError = s.error.value
    out.saveConfig = await settle(() => s.saveScraperConfig(7, {}))
    out.scrape = await settle(() => s.triggerScrape(7))
    out.csv = await settle(() => s.importCsv(7, new File(['x'], 'big.csv')))
    out.product = await settle(() => s.getProduct(9))
    out.link = await settle(() => s.linkProduct(7, 9, 'misc', 1, false))
    out.linkError = s.error.value
    out.remove = await settle(() => s.deleteProduct(9))
    out.state = { loading: s.loading.value, error: s.error.value, stats: s.stats.value }
    out.logged = errors.mock.calls.map((c) => String(c[0]))
    out.sent = sent
    expect(out).toMatchSnapshot()
  })
})
