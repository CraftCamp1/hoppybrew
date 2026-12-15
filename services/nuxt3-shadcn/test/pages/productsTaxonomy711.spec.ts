/**
 * The products page's category tree and tag chips (#711): they plug into
 * the same server filters and counts as the rest of the page (#705), keep
 * their choice in the URL, and the grouped view comes in the tree's
 * sections.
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
import ProductCategoryTree from '@/components/products/ProductCategoryTree.vue'
import ProductTagChips from '@/components/products/ProductTagChips.vue'
import ProductGroupedView from '@/components/products/ProductGroupedView.vue'
import { Icon, NuxtLink } from '../stubs/nuxt-components'

const product = (id: number) => ({
  id, supplier_id: 2, name: `Malt ${id}`, category: 'fermentable', currency: 'EUR', price: 2,
  in_stock: true, match_status: 'pending', product_url: `https://x.test/${id}`,
})

const STATS = {
  total: 8000,
  categories: { fermentable: 1500, hop: 600 },
  matched: 10, in_stock: 7000, out_of_stock: 800, gone: 200,
  taxonomy: {
    version: 1,
    categories: [
      { key: 'kegging', label: 'Kegging', count: 202, subcategories: [
        { key: 'kegs', label: 'Kegs', count: 51 }, { key: 'couplers', label: 'Couplers', count: 61 },
      ] },
      { key: 'fittings', label: 'Fittings', count: 251, subcategories: [
        { key: 'tri-clamp', label: 'Tri-clamp', count: 43 },
      ] },
    ],
    tags: [{ key: 'ball-lock', label: 'Ball lock', count: 40 }, { key: 'co2', label: 'CO2', count: 30 }],
  },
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
            ? {
                products: [
                  { base_name: 'keg', name: 'Keg 19 l', supplier_id: 2, variants: [{ product_id: 4, in_stock: true, price: 90 }], variant_count: 1, taxonomy_category: 'kegging', taxonomy_subcategory: 'kegs' },
                  { base_name: 'coupler', name: 'Coupler', supplier_id: 2, variants: [{ product_id: 5, in_stock: true, price: 20 }], variant_count: 1, taxonomy_category: 'kegging', taxonomy_subcategory: 'couplers' },
                ],
                total: 2,
              }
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

describe('the category tree and tags on the products page', () => {
  it('shows the tree and the chips from the counts', async () => {
    const page = await mountPage()
    const tree = page.get('[data-testid="product-category-aside"]')
    expect(tree.classes()).toEqual(expect.arrayContaining(['hidden', 'xl:block', 'xl:sticky']))
    expect(tree.text()).toContain('Kegging202')
    expect(page.get('[data-testid="product-tag-chips"]').text()).toContain('Ball lock 40')
  })

  it('asks for a chosen category, and counts under it, from the first page', async () => {
    routeQuery = { page: '3' }
    const page = await mountPage()
    fetchMock.mockClear()

    page.findComponent(ProductCategoryTree).vm.$emit('select', 'kegging', 'couplers')
    await flushPromises()

    expect(requests('/api/supplier-products')).toEqual([
      { limit: '50', skip: '0', group: 'kegging', subcategory: 'couplers', sort_by: 'name', sort_order: 'asc' },
    ])
    expect(requests('/api/supplier-products/stats')).toEqual([{ group: 'kegging', subcategory: 'couplers' }])
    expect(replace).toHaveBeenLastCalledWith({ query: { group: 'kegging', sub: 'couplers' } })
  })

  it('asks for every tag chosen, and not the counts again for a new page', async () => {
    const page = await mountPage()
    fetchMock.mockClear()

    const chips = page.findComponent(ProductTagChips)
    chips.vm.$emit('toggle', 'ball-lock')
    await flushPromises()
    chips.vm.$emit('toggle', 'co2')
    await flushPromises()

    const url = new URL(String(fetchMock.mock.calls.at(-2)![0]))
    expect(url.pathname).toBe('/api/supplier-products')
    expect(url.searchParams.getAll('tag')).toEqual(['ball-lock', 'co2'])
    expect(replace).toHaveBeenLastCalledWith({ query: { tags: 'ball-lock,co2' } })
    expect(requests('/api/supplier-products/stats')).toHaveLength(2)

    // A new page is the same filters: the counts are not asked again.
    page.findComponent(ProductPager).vm.$emit('update:page', 1)
    await flushPromises()
    expect(requests('/api/supplier-products/stats')).toHaveLength(2)
    expect(requests('/api/supplier-products').at(-1)!.skip).toBe('50')
  })

  it('takes the category and tags from a link', async () => {
    routeQuery = { group: 'fittings', sub: 'tri-clamp', tags: 'tc-1.5' }
    await mountPage()
    const [list] = fetchMock.mock.calls
      .map(([input]) => new URL(String(input)))
      .filter((url) => url.pathname === '/api/supplier-products')
    expect(list.searchParams.get('group')).toBe('fittings')
    expect(list.searchParams.get('subcategory')).toBe('tri-clamp')
    expect(list.searchParams.getAll('tag')).toEqual(['tc-1.5'])
  })

  it('shows the grouped view in the tree sections, named from the counts', async () => {
    const page = await mountPage()
    page.findComponent(ProductFilters).vm.$emit('update:viewMode', 'grouped')
    await flushPromises()

    expect(requests('/api/supplier-products/grouped')[0].sections).toBe('true')
    const headings = page.findComponent(ProductGroupedView).findAll('[data-testid="grouped-section-heading"]')
    expect(headings.map((h) => h.text().replace(/\s+/g, ' '))).toEqual([
      'Kegging › Kegs51 products', 'Kegging › Couplers61 products',
    ])
  })
})
