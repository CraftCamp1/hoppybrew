/**
 * The product view's composables (#66), split out of
 * pages/products/[id]/index.vue: useProductDetail (load, one-off detail
 * refresh, price history, listings, inventory, Add to Shopping List, Delete)
 * and useProductAliases (the debounced alias save). Each runs inside a tiny
 * host component with `fetch` stubbed, so the requests are the real ones.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'

import { useProductAliases, type ProductDetailToast } from '@/composables/useProductAliases'
import { useProductDetail } from '@/composables/useProductDetail'
import { calendarDay } from '@/composables/calendarDay'
import { specGlobals } from '../utils/specGlobals'

let hosts: Array<{ unmount: () => void }> = []
const withSetup = <T>(fn: () => T): T => {
  let result!: T
  hosts.push(mount(defineComponent({ setup() { result = fn(); return () => h('div') } })))
  return result
}

interface Sent { method: string; url: string; body: unknown }
let sent: Sent[]
let replies: Array<{ method: string; path: string; status: number; body?: unknown }>
let push: ReturnType<typeof vi.fn>
let toast: ProductDetailToast & { success: ReturnType<typeof vi.fn>; error: ReturnType<typeof vi.fn> }

const PRODUCT = {
  id: 1, supplier_id: 1, name: 'Pilsner Malt', category: 'malt', price: 38.9, currency: 'EUR',
  image_url: 'https://x/pils.jpg', description: 'Base malt.', package_size: '25 kg',
  product_data: { aliases: ['Pils'], source: 'scraper' }, match_status: 'matched',
}

beforeEach(() => {
  sent = []
  replies = []
  push = vi.fn()
  toast = { success: vi.fn<(message: string) => void>(), error: vi.fn<(message: string) => void>() }
  specGlobals.useRouter = vi.fn(() => ({ push }))
  specGlobals.useNuxtApp = vi.fn(() => ({ $toast: toast }))
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubGlobal('confirm', vi.fn(() => true))
  vi.stubGlobal('fetch', vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const url = String(input)
    const method = (init.method || 'GET').toUpperCase()
    sent.push({ method, url, body: init.body ? JSON.parse(String(init.body)) : null })
    const i = replies.findIndex((r) => r.method === method && url.includes(r.path))
    const reply = i >= 0 ? replies.splice(i, 1)[0] : { status: 200, body: [] as unknown[] }
    const text = JSON.stringify(reply.body ?? null)
    return {
      ok: reply.status < 400,
      status: reply.status,
      statusText: '',
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => reply.body ?? null,
      text: async () => text,
      clone() { return this },
    }
  }))
})

afterEach(() => {
  for (const host of hosts) host.unmount()
  hosts = []
  specGlobals.useNuxtApp = vi.fn(() => ({ $toast: undefined }))
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const load = async (product: Record<string, unknown> = PRODUCT) => {
  replies.push({ method: 'GET', path: '/api/suppliers', status: 200, body: { suppliers: [{ id: 1, name: 'Example Homebrew Shop', country_code: 'SK', currency: 'EUR', website_url: 'https://shop.example.com', is_active: true }, { id: 2, name: 'Other Example Shop', country_code: 'SK', currency: 'EUR', website_url: 'https://hm.example', is_active: true }] } })
  replies.push({ method: 'GET', path: `/api/supplier-products/${product.id}`, status: 200, body: product })
  replies.push({ method: 'GET', path: '/price-history', status: 200, body: [
    { price: 38.9, currency: 'EUR', recorded_at: '2026-11-29T09:30:00Z' },
    { price: 36.5, currency: 'EUR', recorded_at: '2026-11-11T09:30:00Z' },
  ] })
  replies.push({ method: 'GET', path: '/comparisons', status: 200, body: [
    { id: 2, name: 'Pilsner Malt Weyermann', supplier_id: 2, match_score: 46.7, match_reasons: ['Similar name'] },
  ] })
  replies.push({ method: 'GET', path: '/inventory/items', status: 200, body: [
    { id: 1, name: 'Sack A', current_stock: 25000, current_stock_unit: 'g', nearest_expiry: '2027-06-30' },
    { id: 2, name: 'Sack B', current_stock: 12500, current_stock_unit: 'g', nearest_expiry: '2027-03-15' },
  ] })
  const page = withSetup(() => useProductDetail(Number(product.id)))
  await flushPromises()
  return page
}
const paths = () => sent.map((s) => `${s.method} ${s.url.replace('http://localhost:8000', '')}`)

describe('useProductDetail', () => {
  it('loads the product, its history, listings and inventory in the old order', async () => {
    const page = await load()
    expect(paths()).toEqual([
      'GET /api/suppliers',
      'GET /api/supplier-products/1',
      'GET /api/supplier-products/1/price-history',
      'GET /supplier-products/1/comparisons?limit=12',
      // With the brewer's day, which "nearest expiry" is judged by (#628).
      `GET /api/inventory/items?product_id=1&limit=50&today=${calendarDay(new Date())}`,
    ])
    expect(page.product.value?.name).toBe('Pilsner Malt')
    expect(page.supplier.value?.name).toBe('Example Homebrew Shop')
    expect(page.priceChange.value).toMatchObject({ percentage: '6.6', isIncrease: true })
    expect(page.similarProducts.value).toEqual([
      { product: expect.objectContaining({ id: 2 }), score: 47, reasons: ['Similar name'] },
    ])
    expect(page.getSupplierName(2)).toBe('Other Example Shop')
    expect(page.getSupplierName(undefined)).toBe('Unknown')
    expect(page.inventorySummary.value).toEqual({ totalStock: 37500, unit: 'g', nearestExpiry: '2027-03-15' })
    expect(page.editableAliases.value).toEqual(['Pils'])
  })

  // Opening the page sent POST /refresh-details -- an outside fetch and a
  // write -- whenever a detail was missing (#681). Now only GETs on load, and
  // the page offers Refresh details instead.
  it.each([
    ['a Czech description', { description: 'Světlý slad' }],
    ['no image', { image_url: null }],
    ['no package size', { package_size: null }],
    ['nothing missing', {}],
  ])('sends no write on load with %s', async (_label, fields) => {
    const page = await load({ ...PRODUCT, ...fields })
    expect(sent.every((s) => s.method === 'GET')).toBe(true)
    expect(page.detailsNeedRefresh.value).toBe(Object.keys(fields).length > 0)
  })

  it('refreshes the details when asked, and says so', async () => {
    const page = await load({ ...PRODUCT, description: 'Světlý slad' })
    replies.push({ method: 'POST', path: '/refresh-details', status: 200, body: { ...PRODUCT, description: 'Light malt.' } })
    const refresh = page.refreshDetails()
    expect(page.refreshingDetails.value).toBe(true)
    await refresh
    expect(paths().at(-1)).toBe('POST /api/supplier-products/1/refresh-details')
    expect(page.product.value?.description).toBe('Light malt.')
    expect(page.detailsNeedRefresh.value).toBe(false)
    expect(page.refreshingDetails.value).toBe(false)
    expect(toast.success).toHaveBeenCalledWith('Details refreshed from the supplier’s page')
  })

  it('says why a refresh was refused and keeps the product as it was', async () => {
    const page = await load({ ...PRODUCT, image_url: null })
    replies.push({ method: 'POST', path: '/refresh-details', status: 400, body: { detail: 'Product URL not allowed: host could not be resolved' } })
    await page.refreshDetails()
    expect(toast.error).toHaveBeenCalledWith('Product URL not allowed: host could not be resolved')
    expect(page.product.value?.image_url).toBeNull()
    expect(page.refreshingDetails.value).toBe(false)
  })

  it('goes back to the catalog for a product that is not there', async () => {
    replies.push({ method: 'GET', path: '/api/supplier-products/9', status: 404, body: { detail: 'not found' } })
    withSetup(() => useProductDetail(9))
    await flushPromises()
    expect(push).toHaveBeenCalledWith('/products')
  })

  it('shows a refused listing request as the card error', async () => {
    replies.push({ method: 'GET', path: '/comparisons', status: 500, body: { detail: 'boom' } })
    const page = await load()
    expect(page.comparisonError.value).toBe('Failed to load comparison products')
    expect(page.similarProducts.value).toEqual([])
  })

  it('adds to the shopping list with the dialog values', async () => {
    const page = await load()
    page.shoppingListQuantity.value = 5
    page.openAddToListDialog()
    expect(page.shoppingListQuantity.value).toBe(1)
    expect(page.showAddDialog.value).toBe(true)
    page.shoppingListQuantity.value = 3
    page.shoppingListPriority.value = 'high'
    page.shoppingListReason.value = 'Next pils'
    replies.push({ method: 'POST', path: '/wanted/from-product/1', status: 200, body: { id: 1 } })
    await page.handleAddToShoppingList()
    expect(paths().at(-1)).toBe('POST /api/inventory/wanted/from-product/1?quantity=3&priority=high&reason=Next+pils')
    expect(page.showAddDialog.value).toBe(false)
    expect(toast.success).toHaveBeenCalledWith('Added Pilsner Malt to shopping list')
  })

  it('keeps the dialog open and says why when the add is refused', async () => {
    const page = await load()
    page.openAddToListDialog()
    replies.push({ method: 'POST', path: '/wanted/from-product/1', status: 500, body: { detail: 'Internal Server Error' } })
    await page.handleAddToShoppingList()
    expect(page.showAddDialog.value).toBe(true)
    expect(toast.error).toHaveBeenCalledWith('Internal Server Error')
    expect(page.addingToList.value).toBe(false)
  })

  // The product has price history, which a delete takes with it only when
  // the confirmation said so (#681).
  it('deletes only after confirming, naming the price history, then goes back', async () => {
    const page = await load()
    ;(globalThis.confirm as any).mockReturnValueOnce(false)
    await page.handleDelete()
    expect(sent.some((s) => s.method === 'DELETE')).toBe(false)
    expect(confirm).toHaveBeenCalledWith(
      'Are you sure you want to delete "Pilsner Malt"? Its price history (2 records) is deleted with it.')
    await page.handleDelete()
    expect(paths().at(-1)).toBe('DELETE /api/supplier-products/1?delete_price_history=true')
    expect(push).toHaveBeenLastCalledWith('/products')
    page.handleEdit()
    expect(push).toHaveBeenLastCalledWith('/products/1/edit')
  })

  it('a product without price history is deleted without the flag', async () => {
    replies.push({ method: 'GET', path: '/price-history', status: 200, body: [] })
    replies.push({ method: 'GET', path: '/api/supplier-products/1', status: 200, body: PRODUCT })
    const page = withSetup(() => useProductDetail(1))
    await flushPromises()
    await page.handleDelete()
    expect(confirm).toHaveBeenCalledWith('Are you sure you want to delete "Pilsner Malt"?')
    expect(paths().at(-1)).toBe('DELETE /api/supplier-products/1')
  })
})

describe('useProductAliases', () => {
  type Update = Parameters<typeof useProductAliases>[0]['updateProduct']
  const setup = (updateProduct: Update) => {
    const product = ref<any>({ id: 1, product_data: { aliases: ['Pils'], source: 'scraper' } })
    const aliases = withSetup(() => useProductAliases({ product, updateProduct, toast }))
    return { product, aliases }
  }

  it('saves half a second after the last change, keeping the other product_data', async () => {
    vi.useFakeTimers()
    const updateProduct = vi.fn<Update>(async (_id, updates) => ({ id: 1, ...updates }) as never)
    const { product, aliases } = setup(updateProduct)
    aliases.newAlias.value = ' pils, Bohemian Pils '
    aliases.addAliasFromInput()
    expect(aliases.editableAliases.value).toEqual(['Bohemian Pils', 'Pils'])
    expect(aliases.newAlias.value).toBe('')
    aliases.removeAlias('Pils')
    await vi.advanceTimersByTimeAsync(499)
    expect(updateProduct).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1)
    expect(updateProduct).toHaveBeenCalledTimes(1)
    expect(updateProduct).toHaveBeenCalledWith(1, { product_data: { aliases: ['Bohemian Pils'], source: 'scraper' } })
    expect(product.value.product_data.aliases).toEqual(['Bohemian Pils'])
  })

  it('does nothing for a blank input or an unchanged list', async () => {
    vi.useFakeTimers()
    const updateProduct = vi.fn<Update>()
    const { aliases } = setup(updateProduct)
    aliases.newAlias.value = '   '
    aliases.addAliasFromInput()
    aliases.newAlias.value = 'PILS'
    aliases.addAliasFromInput()
    await vi.advanceTimersByTimeAsync(600)
    expect(updateProduct).not.toHaveBeenCalled()
  })

  it('puts the saved list back and says why when the save throws', async () => {
    vi.useFakeTimers()
    const updateProduct = vi.fn<Update>(async () => { throw new Error('No connection') })
    const { aliases } = setup(updateProduct)
    aliases.newAlias.value = 'Extra'
    aliases.addAliasFromInput()
    await vi.advanceTimersByTimeAsync(500)
    expect(aliases.editableAliases.value).toEqual(['Pils'])
    expect(toast.error).toHaveBeenCalledWith('No connection')
    expect(aliases.savingAliases.value).toBe(false)
  })
})
