/**
 * Product view and Supplier Management follow-ups (#591), through the page
 * composables with `fetch` stubbed, so the requests are the real ones:
 *
 *  5. Delete on the product view did its work before the product had loaded:
 *     the confirm asked about "undefined" and accepting sent the DELETE. A
 *     refused DELETE still went back to the catalog.
 *  6. A refused scrape set the page-wide `error`, and the supplier list was
 *     replaced by the alert. It is now a toast; the list stays.
 *  7. Saving an alias set the page-wide `loading`, which blanked the product
 *     view while the save ran, and a refused save set `error` (the page
 *     became an alert) while `updateProduct` resolved null, so the alias
 *     list was never put back.
 *  8. Nothing opened the supplier Products dialog; it now opens with the
 *     supplier's products and recent scrapes, and a refused product list is
 *     said in the dialog rather than hiding the supplier list.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'

import { useProductDetail } from '@/composables/useProductDetail'
import { useSuppliersPage } from '@/composables/useSuppliersPage'
import { specGlobals } from '../utils/specGlobals'

let hosts: Array<{ unmount: () => void }> = []
const withSetup = <T>(fn: () => T): T => {
  let result!: T
  hosts.push(mount(defineComponent({ setup() { result = fn(); return () => h('div') } })))
  return result
}

interface Sent { method: string; url: string; body: unknown }
interface Reply { method: string; path: string; status: number; body?: unknown; hold?: Promise<void> }
let sent: Sent[]
let replies: Reply[]
let push: ReturnType<typeof vi.fn>
let toast: { success: ReturnType<typeof vi.fn>; error: ReturnType<typeof vi.fn> }

const SUPPLIERS = [
  { id: 1, name: 'Example Homebrew Shop', website_url: 'https://shop.example.com', country_code: 'SK', currency: 'EUR', is_active: true },
]
const PRODUCT = {
  id: 1, supplier_id: 1, name: 'Pilsner Malt', category: 'malt', price: 38.9, currency: 'EUR',
  image_url: 'https://x/pils.jpg', description: 'Base malt.', package_size: '25 kg',
  product_data: { aliases: ['Pils'], source: 'scraper' }, match_status: 'matched',
}

beforeEach(() => {
  sent = []
  replies = []
  push = vi.fn()
  toast = { success: vi.fn(), error: vi.fn() }
  localStorage.clear()
  specGlobals.useRouter = vi.fn(() => ({ push }))
  specGlobals.useNuxtApp = vi.fn(() => ({ $toast: toast }))
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubGlobal('confirm', vi.fn(() => true))
  vi.stubGlobal('fetch', vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const url = String(input)
    const method = (init.method || 'GET').toUpperCase()
    sent.push({ method, url, body: init.body ? JSON.parse(String(init.body)) : null })
    const i = replies.findIndex((r) => r.method === method && url.includes(r.path))
    const reply = i >= 0 ? replies.splice(i, 1)[0] : { status: 200, body: url.includes('/api/suppliers') ? { suppliers: SUPPLIERS } : [] as unknown[] }
    if ((reply as Reply).hold) await (reply as Reply).hold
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

// ---------------------------------------------------------------------------
// The product view
// ---------------------------------------------------------------------------

const loadProduct = async () => {
  replies.push({ method: 'GET', path: '/api/suppliers', status: 200, body: { suppliers: SUPPLIERS } })
  replies.push({ method: 'GET', path: '/api/supplier-products/1', status: 200, body: PRODUCT })
  const page = withSetup(() => useProductDetail(1))
  await flushPromises()
  return page
}

describe('Delete on the product view (#591 item 5)', () => {
  it('does nothing until the product has loaded: no "undefined" confirm, no DELETE', async () => {
    let release!: () => void
    replies.push({ method: 'GET', path: '/api/suppliers', status: 200, body: { suppliers: SUPPLIERS }, hold: new Promise<void>((resolve) => { release = resolve }) })
    const page = withSetup(() => useProductDetail(1))
    expect(page.product.value).toBeNull()
    expect(page.canAct.value).toBe(false)
    await page.handleDelete()
    expect(confirm).not.toHaveBeenCalled()
    expect(sent.some((s) => s.method === 'DELETE')).toBe(false)
    expect(push).not.toHaveBeenCalled()
    replies.push({ method: 'GET', path: '/api/supplier-products/1', status: 200, body: PRODUCT })
    release()
    await flushPromises()
    expect(page.canAct.value).toBe(true)
  })

  it('stays on the product and says why when the DELETE is refused', async () => {
    const page = await loadProduct()
    replies.push({ method: 'DELETE', path: '/api/supplier-products/1', status: 403, body: { detail: 'Viewers cannot delete products' } })
    await page.handleDelete()
    expect(sent.some((s) => s.method === 'DELETE')).toBe(true)
    expect(push).not.toHaveBeenCalledWith('/products')
    expect(toast.error).toHaveBeenCalledWith('Viewers cannot delete products')
    expect(page.error.value).toBeNull()
    expect(page.product.value?.name).toBe('Pilsner Malt')
  })
})

describe('saving an alias (#591 item 7)', () => {
  it('does not blank the page while it saves', async () => {
    const page = await loadProduct()
    vi.useFakeTimers()
    let release!: () => void
    replies.push({ method: 'PUT', path: '/api/supplier-products/1', status: 200, body: { ...PRODUCT, product_data: { aliases: ['Extra', 'Pils'], source: 'scraper' } }, hold: new Promise<void>((resolve) => { release = resolve }) })
    page.newAlias.value = 'Extra'
    page.addAliasFromInput()
    await vi.advanceTimersByTimeAsync(500)
    expect(page.savingAliases.value).toBe(true)
    expect(page.loading.value).toBe(false)
    release()
    await vi.advanceTimersByTimeAsync(0)
    await flushPromises()
    expect(page.savingAliases.value).toBe(false)
    expect(page.product.value?.product_data).toEqual({ aliases: ['Extra', 'Pils'], source: 'scraper' })
    const put = sent.find((s) => s.method === 'PUT')!
    expect(put.body).toEqual({ product_data: { aliases: ['Extra', 'Pils'], source: 'scraper' } })
  })

  it('puts the saved aliases back and says why when the save is refused, keeping the page', async () => {
    const page = await loadProduct()
    vi.useFakeTimers()
    replies.push({ method: 'PUT', path: '/api/supplier-products/1', status: 403, body: { detail: 'Viewers cannot change products' } })
    page.newAlias.value = 'Extra'
    page.addAliasFromInput()
    expect(page.editableAliases.value).toEqual(['Extra', 'Pils'])
    await vi.advanceTimersByTimeAsync(500)
    await flushPromises()
    expect(page.editableAliases.value).toEqual(['Pils'])
    expect(toast.error).toHaveBeenCalledWith('Viewers cannot change products')
    expect(page.error.value).toBeNull()
    expect(page.product.value?.name).toBe('Pilsner Malt')
  })
})

// ---------------------------------------------------------------------------
// Supplier Management
// ---------------------------------------------------------------------------

const loadSuppliers = async () => {
  replies.push({ method: 'GET', path: '/api/suppliers', status: 200, body: { suppliers: SUPPLIERS } })
  replies.push({ method: 'GET', path: '/api/supplier-products?limit=1', status: 200, body: { total: 249, products: [] } })
  const page = withSetup(() => useSuppliersPage())
  await flushPromises()
  return page
}

describe('a refused scrape (#591 item 6)', () => {
  it('is a toast, and the supplier list stays', async () => {
    const page = await loadSuppliers()
    replies.push({ method: 'POST', path: '/api/suppliers/1/scrape', status: 400, body: { detail: 'No active scraper configuration found for supplier 1' } })
    await page.handleScrape(page.suppliers.value[0])
    expect(page.error.value).toBeNull()
    expect(page.suppliers.value).toHaveLength(1)
    expect(toast.error).toHaveBeenCalledWith('No active scraper configuration found for supplier 1')
    expect(page.scraping.value).toBe(false)
  })

  it('says a scrape started when it did', async () => {
    const page = await loadSuppliers()
    replies.push({ method: 'POST', path: '/api/suppliers/1/scrape', status: 200, body: { message: 'Scraping started for Example Homebrew Shop', status: 'started' } })
    await page.handleScrape(page.suppliers.value[0])
    expect(toast.success).toHaveBeenCalledWith('Scraping started for Example Homebrew Shop')
    expect(page.error.value).toBeNull()
  })
})

describe('the supplier Products dialog (#591 item 8)', () => {
  it('opens with the supplier’s products and recent scrapes', async () => {
    const page = await loadSuppliers()
    replies.push({ method: 'GET', path: '/api/suppliers/1/products', status: 200, body: [{ id: 5, supplier_id: 1, name: 'Pilsner Malt', product_url: '' }] })
    replies.push({ method: 'GET', path: '/api/suppliers/1/logs', status: 200, body: [{ id: 9, status: 'success' }] })
    await page.openProductsDialog(page.suppliers.value[0])
    expect(page.showProductsDialog.value).toBe(true)
    expect(page.selectedSupplier.value?.id).toBe(1)
    expect(page.products.value.map((p) => p.name)).toEqual(['Pilsner Malt'])
    expect(page.scraperLogs.value).toEqual([{ id: 9, status: 'success' }])
    expect(page.productsError.value).toBeNull()
  })

  it('says in the dialog when the products cannot be read, and the list stays', async () => {
    const page = await loadSuppliers()
    replies.push({ method: 'GET', path: '/api/suppliers/1/products', status: 500, body: { detail: 'Internal Server Error' } })
    await page.openProductsDialog(page.suppliers.value[0])
    expect(page.showProductsDialog.value).toBe(true)
    expect(page.productsError.value).toBe('Internal Server Error')
    expect(page.error.value).toBeNull()
    expect(page.suppliers.value).toHaveLength(1)
  })
})
