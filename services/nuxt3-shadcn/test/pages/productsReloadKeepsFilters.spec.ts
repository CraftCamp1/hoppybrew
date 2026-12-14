/**
 * The products page reloads its list under the active filters (#528).
 *
 * After a delete, a bulk delete or a CSV import the page asked for
 * `GET /api/supplier-products?limit=1000` -- the whole catalogue -- whatever
 * supplier or match status was selected, so the filtered list came back
 * unfiltered. Every reload now goes through `refreshProducts`, which builds
 * the request from the filters (`useProductFilters().productListQuery`);
 * since #705 that is one page, filtered and sorted by the server.
 *
 * The real page is mounted with the real composables, behind a stubbed
 * `fetch`; the children are driven through their emits.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'

import { useCurrency } from '@/composables/useCurrency'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import { useViewMode } from '@/composables/useViewMode'
import ProductsPage from '@/pages/products/index.vue'
import ProductTable from '@/components/products/ProductTable.vue'
import ProductFilters from '@/components/products/ProductFilters.vue'
import ProductBulkActionsBar from '@/components/products/ProductBulkActionsBar.vue'
import ProductImportDialog from '@/components/products/ProductImportDialog.vue'
import { Icon, NuxtLink } from '../stubs/nuxt-components'

const PRODUCTS = [
  { id: 5, supplier_id: 2, name: 'Pilsner', category: 'fermentable', currency: 'EUR', price: 18, in_stock: true, match_status: 'matched', product_url: 'https://x.test/5' },
  { id: 6, supplier_id: 2, name: 'Munich', category: 'fermentable', currency: 'EUR', price: 20, in_stock: true, match_status: 'matched', product_url: 'https://x.test/6' },
]

let wrapper: VueWrapper<any> | null = null
let fetchMock: ReturnType<typeof vi.fn>

/** The query of each product-list request, oldest first. */
const listRequests = () =>
  fetchMock.mock.calls
    .map(([input, init]) => ({ url: new URL(String(input)), method: init?.method || 'GET' }))
    .filter(({ url, method }) => method === 'GET' && url.pathname === '/api/supplier-products')
    .map(({ url }) => Object.fromEntries(url.searchParams))

async function mountFiltered() {
  wrapper = mount(ProductsPage, {
    global: {
      stubs: { Icon, NuxtLink },
      // The page's auto-imported shadcn parts (Alert, Button) are not
      // registered here and do not matter to the reloads.
      config: { warnHandler: () => {} },
    },
  })
  await flushPromises()
  // Supplier 2 came from the URL; pick "matched" in the filter bar.
  wrapper.findComponent(ProductFilters).vm.$emit('update:selectedMatchStatus', 'matched')
  await flushPromises()
  fetchMock.mockClear()
  return wrapper
}

// One page under the filters (#705): the server filters, sorts and pages.
const filteredRequest = {
  limit: '50', skip: '0', supplier_id: '2', match_status: 'matched', sort_by: 'name', sort_order: 'asc',
}

beforeEach(() => {
  localStorage.clear()
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useSupplierScraper', useSupplierScraper)
  vi.stubGlobal('useCurrency', useCurrency)
  vi.stubGlobal('useViewMode', useViewMode)
  vi.stubGlobal('useRoute', () => ({ path: '/products', query: { supplier: '2' }, params: {} }))
  vi.stubGlobal('confirm', () => true)
  fetchMock = vi.fn(async (input: any) => {
    const path = new URL(String(input)).pathname
    const body =
      path === '/api/supplier-products'
        ? { products: PRODUCTS, total: PRODUCTS.length }
        : path === '/api/suppliers'
          ? [{ id: 2, name: 'Malt House', country_code: 'CZ' }]
          : {}
    return { ok: true, status: 200, statusText: 'OK', json: async () => body }
  })
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

describe('the products page after a change to the catalogue', () => {
  it('loads under the filters to begin with', async () => {
    wrapper = mount(ProductsPage, {
      global: { stubs: { Icon, NuxtLink }, config: { warnHandler: () => {} } },
    })
    await flushPromises()
    expect(listRequests()).toEqual([
      { limit: '50', skip: '0', supplier_id: '2', sort_by: 'name', sort_order: 'asc' },
    ])
  })

  it('keeps the filters when it reloads after a delete', async () => {
    const page = await mountFiltered()

    page.findComponent(ProductTable).vm.$emit('delete', PRODUCTS[0])
    await flushPromises()

    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'DELETE')).toBe(true)
    expect(listRequests()).toEqual([filteredRequest])
  })

  it('keeps the filters when it reloads after a bulk delete', async () => {
    const page = await mountFiltered()

    page.findComponent(ProductTable).vm.$emit('toggle-select', 5)
    page.findComponent(ProductTable).vm.$emit('toggle-select', 6)
    await flushPromises()
    page.findComponent(ProductBulkActionsBar).vm.$emit('delete-selected')
    await flushPromises()

    expect(fetchMock.mock.calls.filter(([, init]) => init?.method === 'DELETE')).toHaveLength(2)
    expect(listRequests()).toEqual([filteredRequest])
  })

  it('keeps the filters when it reloads after an import', async () => {
    const page = await mountFiltered()

    const dialog = page.findComponent(ProductImportDialog)
    dialog.vm.$emit('update:supplierId', 2)
    const file = new File(['name,url\nPilsner,https://x.test/5\n'], 'products.csv', { type: 'text/csv' })
    dialog.vm.$emit('file-select', { target: { files: [file] } })
    dialog.vm.$emit('confirm')
    await flushPromises()

    expect(
      fetchMock.mock.calls.some(([input]) => String(input).includes('/api/suppliers/2/import-csv'))
    ).toBe(true)
    expect(listRequests()).toEqual([filteredRequest])
  })
})
