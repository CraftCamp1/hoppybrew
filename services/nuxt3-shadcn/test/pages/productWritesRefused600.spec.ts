/**
 * The product catalog and the product edit page when a write is refused
 * (#600 items 2 and 3).
 *
 * `deleteProduct`, `updateProduct` and `matchAllProducts` set the shared
 * `loading` and `error`: a delete blanked the catalog while it ran, a refused
 * one swapped the catalog for an alert, a refused save swapped the edit form
 * for one, and Match All said nothing either way. They now reject with the
 * server's sentence, and the pages say it where the brewer is looking.
 *
 * The real pages with the real composables, behind a stubbed `fetch`; the
 * catalog's children are driven through their emits.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'

import { useCurrency } from '@/composables/useCurrency'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import { useViewMode } from '@/composables/useViewMode'
import ProductsPage from '@/pages/products/index.vue'
import EditPage from '@/pages/products/[id]/edit.vue'
import ProductTable from '@/components/products/ProductTable.vue'
import ProductBulkActionsBar from '@/components/products/ProductBulkActionsBar.vue'
import ProductCatalogHeader from '@/components/products/ProductCatalogHeader.vue'
import MatchAllDialog from '@/components/suppliers/MatchAllDialog.vue'
import { Icon, NuxtLink } from '../stubs/nuxt-components'

const PRODUCTS = [
  { id: 5, supplier_id: 2, name: 'Pilsner', category: 'fermentable', currency: 'EUR', price: 18, in_stock: true, match_status: 'matched', product_url: 'https://x.test/5' },
  { id: 6, supplier_id: 2, name: 'Munich', category: 'fermentable', currency: 'EUR', price: 20, in_stock: true, match_status: 'matched', product_url: 'https://x.test/6' },
]

interface Reply { method: string; path: string; status: number; body?: unknown; hold?: Promise<void> }
let wrapper: VueWrapper<any> | null = null
let fetchMock: ReturnType<typeof vi.fn>
let replies: Reply[]
let toast: { success: ReturnType<typeof vi.fn>; error: ReturnType<typeof vi.fn> }
let push: ReturnType<typeof vi.fn>

const STUBS = {
  Icon,
  NuxtLink,
  Alert: { template: '<div class="alert"><slot /></div>' },
  AlertTitle: { template: '<div><slot /></div>' },
  AlertDescription: { template: '<div class="alert-description"><slot /></div>' },
  Button: { props: ['disabled'], emits: ['click'], template: '<button :disabled="disabled" @click="$emit(\'click\')"><slot /></button>' },
}

beforeEach(() => {
  localStorage.clear()
  replies = []
  toast = { success: vi.fn(), error: vi.fn() }
  push = vi.fn()
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useSupplierScraper', useSupplierScraper)
  vi.stubGlobal('useCurrency', useCurrency)
  vi.stubGlobal('useViewMode', useViewMode)
  vi.stubGlobal('useNuxtApp', () => ({ $toast: toast }))
  vi.stubGlobal('useRouter', () => ({ push }))
  vi.stubGlobal('useRoute', () => ({ path: '/products', query: { supplier: '2' }, params: { id: '5' } }))
  vi.stubGlobal('confirm', () => true)
  fetchMock = vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const url = new URL(String(input))
    const method = (init.method || 'GET').toUpperCase()
    const i = replies.findIndex((r) => r.method === method && url.pathname === r.path)
    let status = 200
    let body: unknown = {}
    if (i >= 0) {
      const reply = replies.splice(i, 1)[0]
      if (reply.hold) await reply.hold
      status = reply.status
      body = reply.body ?? null
    } else if (url.pathname === '/api/supplier-products') {
      body = { products: PRODUCTS, total: PRODUCTS.length }
    } else if (url.pathname === '/api/suppliers') {
      body = { suppliers: [{ id: 2, name: 'Malt House', country_code: 'CZ' }] }
    } else if (url.pathname === '/api/supplier-products/5') {
      body = PRODUCTS[0]
    } else if (url.pathname.endsWith('/price-history')) {
      body = []
    }
    return { ok: status < 400, status, statusText: '', json: async () => body }
  })
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const mountCatalog = async () => {
  wrapper = mount(ProductsPage, { global: { stubs: STUBS, config: { warnHandler: () => {} } } })
  await flushPromises()
  return wrapper
}

describe('the product catalog', () => {
  it('a refused delete is a toast, and the catalog stays', async () => {
    const page = await mountCatalog()
    replies.push({ method: 'DELETE', path: '/api/supplier-products/5', status: 403, body: { detail: 'Viewers cannot delete products' } })
    page.findComponent(ProductTable).vm.$emit('delete', PRODUCTS[0])
    await flushPromises()
    expect(toast.error).toHaveBeenCalledWith('Viewers cannot delete products')
    expect(page.find('.alert').exists()).toBe(false)
    expect(page.findComponent(ProductTable).exists()).toBe(true)
  })

  it('does not blank the catalog while a delete runs', async () => {
    const page = await mountCatalog()
    let release!: () => void
    replies.push({ method: 'DELETE', path: '/api/supplier-products/5', status: 204, hold: new Promise<void>((resolve) => { release = resolve }) })
    page.findComponent(ProductTable).vm.$emit('delete', PRODUCTS[0])
    await flushPromises()
    expect(page.findComponent(ProductTable).exists()).toBe(true)
    release()
    await flushPromises()
  })

  it('a bulk delete says how many were refused and why, and the catalog stays', async () => {
    const page = await mountCatalog()
    page.findComponent(ProductTable).vm.$emit('toggle-select', 5)
    page.findComponent(ProductTable).vm.$emit('toggle-select', 6)
    await flushPromises()
    replies.push({ method: 'DELETE', path: '/api/supplier-products/6', status: 409, body: { detail: 'Munich is on the shopping list' } })
    page.findComponent(ProductBulkActionsBar).vm.$emit('delete-selected')
    await flushPromises()
    expect(toast.success).toHaveBeenCalledWith('Deleted 1 product')
    expect(toast.error).toHaveBeenCalledWith('1 product not deleted: Munich is on the shopping list')
    expect(page.find('.alert').exists()).toBe(false)
    expect(page.findComponent(ProductTable).exists()).toBe(true)
  })

  it('a refused Match All is a toast, and the catalog stays', async () => {
    const page = await mountCatalog()
    replies.push({ method: 'POST', path: '/api/suppliers/2/match-all', status: 500, body: { detail: 'Matching failed' } })
    page.findComponent(ProductCatalogHeader).vm.$emit('match-all')
    await flushPromises()
    page.findComponent(MatchAllDialog).vm.$emit('confirm', 90)
    await flushPromises()
    expect(toast.error).toHaveBeenCalledWith('Matching failed')
    expect(page.find('.alert').exists()).toBe(false)
    expect(page.findComponent(ProductTable).exists()).toBe(true)
  })

  it('Match All says what it did and reloads the list', async () => {
    const page = await mountCatalog()
    fetchMock.mockClear()
    replies.push({ method: 'POST', path: '/api/suppliers/2/match-all', status: 200, body: { total: 2, matched: 1, auto_linked: 1, needs_review: 0, no_match: 1 } })
    page.findComponent(ProductCatalogHeader).vm.$emit('match-all')
    await flushPromises()
    page.findComponent(MatchAllDialog).vm.$emit('confirm', 90)
    await flushPromises()
    expect(toast.success).toHaveBeenCalledWith('Checked 2 products: 1 linked, 0 to review, 1 with no match')
    const lists = fetchMock.mock.calls.filter(([input, init]) => !init?.method && new URL(String(input)).pathname === '/api/supplier-products')
    expect(lists).toHaveLength(1)
  })
})

describe('Match All on the product catalog (#607 item 4)', () => {
  it('asks for the threshold for the filtered supplier, and sends it', async () => {
    const page = await mountCatalog()
    fetchMock.mockClear()
    page.findComponent(ProductCatalogHeader).vm.$emit('match-all')
    await flushPromises()
    const dialog = page.findComponent(MatchAllDialog)
    expect(dialog.props('open')).toBe(true)
    expect(dialog.props('supplierName')).toBe('Malt House')
    expect(fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST')).toEqual([])

    replies.push({ method: 'POST', path: '/api/suppliers/2/match-all', status: 200, body: { total: 2, matched: 2, auto_linked: 2, needs_review: 0, no_match: 0 } })
    dialog.vm.$emit('confirm', 80)
    await flushPromises()
    const [[input]] = fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST')
    expect(new URL(String(input)).searchParams.get('auto_link_threshold')).toBe('80')
    expect(toast.success).toHaveBeenCalledWith('Checked 2 products: 2 linked, 0 to review, 0 with no match')
  })
})

describe('the product edit page', () => {
  const mountEdit = async () => {
    wrapper = mount(EditPage, { global: { stubs: STUBS, config: { warnHandler: () => {} } } })
    await flushPromises()
    return wrapper
  }
  const form = (page: VueWrapper<any>) => page.find('#name')
  const save = async (page: VueWrapper<any>) => {
    const button = page.findAll('button').find((b) => b.text().includes('Save'))!
    await button.trigger('click')
    await flushPromises()
  }

  it('says why a save was refused and keeps the form', async () => {
    const page = await mountEdit()
    expect(form(page).exists()).toBe(true)
    replies.push({ method: 'PUT', path: '/api/supplier-products/5', status: 422, body: { detail: 'Price must be positive' } })
    await save(page)
    expect(page.text()).toContain('Price must be positive')
    expect(form(page).exists()).toBe(true)
    expect(push).not.toHaveBeenCalled()
  })

  it('does not swap the form for a spinner while it saves', async () => {
    const page = await mountEdit()
    let release!: () => void
    replies.push({ method: 'PUT', path: '/api/supplier-products/5', status: 200, body: PRODUCTS[0], hold: new Promise<void>((resolve) => { release = resolve }) })
    await save(page)
    expect(form(page).exists()).toBe(true)
    expect(page.text()).toContain('Saving...')
    release()
    await flushPromises()
    expect(push).toHaveBeenCalledWith('/products/5')
  })
})
