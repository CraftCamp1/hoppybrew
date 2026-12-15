/**
 * The products page pages through the whole catalogue (#705).
 *
 * With the shops scraped (#690) there are about 8,000 products. The page
 * asked for 1,000 and said "1000 of 1000"; the grouped view stopped at
 * 5,000 rows. Now the server filters, sorts and pages: the page asks for 50
 * at a time, says how many the filters leave out of how many there are, and
 * keeps the filters and page in its URL.
 *
 * The real page with the real composables, behind a stubbed `fetch`.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'

import { useCurrency } from '@/composables/useCurrency'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import { useViewMode } from '@/composables/useViewMode'
import ProductsPage from '@/pages/products/index.vue'
import ProductFilters from '@/components/products/ProductFilters.vue'
import ProductPager from '@/components/products/ProductPager.vue'
import ProductTable from '@/components/products/ProductTable.vue'
import ProductCatalogHeader from '@/components/products/ProductCatalogHeader.vue'
import { Icon, NuxtLink } from '../stubs/nuxt-components'

const product = (id: number) => ({
  id, supplier_id: 2, name: `Malt ${id}`, category: 'fermentable', currency: 'EUR', price: 2,
  in_stock: true, match_status: 'pending', product_url: `https://x.test/${id}`,
})

const STATS = {
  total: 8000,
  categories: { fermentable: 1500, hop: 600 },
  matched: 10, in_stock: 7000, out_of_stock: 800, gone: 200,
}

let wrapper: VueWrapper<any> | null = null
let fetchMock: ReturnType<typeof vi.fn>
let routeQuery: Record<string, string> = {}
let replace: ReturnType<typeof vi.fn>
/** How many products the list answers have in all. */
let listTotal = 1139

const requests = (pathname: string) =>
  fetchMock.mock.calls
    .map(([input]) => new URL(String(input)))
    .filter((url) => url.pathname === pathname)
    .map((url) => Object.fromEntries(url.searchParams))

const mountPage = async () => {
  wrapper = mount(ProductsPage, {
    global: { stubs: { Icon, NuxtLink }, config: { warnHandler: () => {} } },
  })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  localStorage.clear()
  routeQuery = {}
  listTotal = 1139
  replace = vi.fn()
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('scrollTo', vi.fn())
  vi.stubGlobal('useSupplierScraper', useSupplierScraper)
  vi.stubGlobal('useCurrency', useCurrency)
  vi.stubGlobal('useViewMode', useViewMode)
  vi.stubGlobal('useRoute', () => ({ path: '/products', query: routeQuery, params: {} }))
  vi.stubGlobal('useRouter', () => ({ push: vi.fn(), replace, back: vi.fn() }))
  fetchMock = vi.fn(async (input: any) => {
    const url = new URL(String(input))
    const limit = Number(url.searchParams.get('limit') || 50)
    const skip = Number(url.searchParams.get('skip') || 0)
    // A page shows only a few rows here (mounting 50 table rows is slow);
    // the export's thousand-row pages are full, so it has to ask again.
    const count = Math.max(0, Math.min(limit === 1000 ? limit : 3, listTotal - skip))
    const body =
      url.pathname === '/api/supplier-products'
        ? { products: Array.from({ length: count }, (_, i) => product(skip + i + 1)), total: listTotal }
        : url.pathname === '/api/supplier-products/stats'
          ? STATS
          : url.pathname === '/api/supplier-products/grouped'
            ? { products: [{ base_name: 'pilsner', name: 'Pilsner', supplier_id: 2, variants: [], variant_count: 0 }], total: 950 }
            : url.pathname === '/api/suppliers'
              ? [{ id: 2, name: 'Example Homebrew Shop', country_code: 'SK' }]
              : {}
    return { ok: true, status: 200, statusText: 'OK', json: async () => body }
  })
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('the products page with the whole catalogue', () => {
  it('asks for one page and counts all of it', async () => {
    const page = await mountPage()

    expect(requests('/api/supplier-products')).toEqual([
      { limit: '50', skip: '0', sort_by: 'name', sort_order: 'asc' },
    ])
    expect(requests('/api/supplier-products/stats')).toEqual([{}])
    // Not "50 of 50" (or "1000 of 1000"): the filtered total of the catalogue.
    expect(page.get('[data-testid="list-page-count"]').text()).toBe('1139 of 8000 products')
    expect(page.findAll('tbody tr')).toHaveLength(3)
    expect(page.get('[data-testid="product-pager-range"]').text()).toContain('1–50 of 1139 products')
  })

  it('turns the page through the server, and writes it to the URL', async () => {
    const page = await mountPage()
    fetchMock.mockClear()

    page.findComponent(ProductPager).vm.$emit('update:page', 22)
    await flushPromises()

    expect(requests('/api/supplier-products')).toEqual([
      { limit: '50', skip: '1100', sort_by: 'name', sort_order: 'asc' },
    ])
    expect(replace).toHaveBeenLastCalledWith({ query: { page: '23' } })
  })

  it('starts again at the first page when a filter changes', async () => {
    routeQuery = { page: '4' }
    const page = await mountPage()
    expect(requests('/api/supplier-products')[0].skip).toBe('150')
    fetchMock.mockClear()

    page.findComponent(ProductFilters).vm.$emit('update:selectedAvailability', 'in_stock')
    await flushPromises()

    expect(requests('/api/supplier-products')).toEqual([
      { limit: '50', skip: '0', availability: 'in_stock', sort_by: 'name', sort_order: 'asc' },
    ])
  })

  it('keeps the links into the page working', async () => {
    routeQuery = { supplier: '2', category: 'hop', search: 'citra' }
    await mountPage()

    expect(requests('/api/supplier-products')).toEqual([
      { limit: '50', skip: '0', supplier_id: '2', category: 'hop', search: 'citra', sort_by: 'name', sort_order: 'asc' },
    ])
    // The counts are asked under the same filters: the cards count the
    // selected supplier's products, the category tree (#711) the rest too.
    expect(requests('/api/supplier-products/stats')).toEqual([
      { supplier_id: '2', category: 'hop', search: 'citra' },
    ])
  })

  it('searches once the typing stops', async () => {
    const page = await mountPage()
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    fetchMock.mockClear()

    const filters = page.findComponent(ProductFilters)
    filters.vm.$emit('update:searchQuery', 'p')
    filters.vm.$emit('update:searchQuery', 'pa')
    filters.vm.$emit('update:searchQuery', 'pale')
    await flushPromises()
    expect(requests('/api/supplier-products')).toEqual([])

    vi.advanceTimersByTime(300)
    await flushPromises()
    expect(requests('/api/supplier-products')).toEqual([
      { limit: '50', skip: '0', search: 'pale', sort_by: 'name', sort_order: 'asc' },
    ])
  })

  it('sorts on the server from a column head', async () => {
    const page = await mountPage()
    fetchMock.mockClear()

    page.findComponent(ProductTable).vm.$emit('toggle-sort', 'price')
    await flushPromises()

    expect(requests('/api/supplier-products')).toEqual([
      { limit: '50', skip: '0', sort_by: 'price', sort_order: 'asc' },
    ])
  })

  it('pages the grouped view by group', async () => {
    const page = await mountPage()
    fetchMock.mockClear()

    page.findComponent(ProductFilters).vm.$emit('update:viewMode', 'grouped')
    await flushPromises()

    expect(requests('/api/supplier-products/grouped')).toEqual([
      { limit: '48', skip: '0', sort_by: 'name', sort_order: 'asc', sections: 'true' },
    ])
    expect(requests('/api/supplier-products')).toEqual([])
    expect(page.findComponent(ProductCatalogHeader).text()).toContain('950 product groups · 8000 products')
    expect(page.get('[data-testid="product-pager-range"]').text()).toContain('1–48 of 950 groups')
  })

  it('exports every product under the filters, not only the page', async () => {
    listTotal = 1500
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => 'blob:csv' }))
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const page = await mountPage()
    fetchMock.mockClear()

    page.findComponent(ProductCatalogHeader).vm.$emit('export')
    await flushPromises()

    expect(requests('/api/supplier-products')).toEqual([
      { limit: '1000', skip: '0', sort_by: 'name', sort_order: 'asc' },
      { limit: '1000', skip: '1000', sort_by: 'name', sort_order: 'asc' },
    ])
    expect(click).toHaveBeenCalledTimes(1)
    click.mockRestore()
  })
})
