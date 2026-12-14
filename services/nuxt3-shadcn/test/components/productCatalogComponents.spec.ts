/**
 * The Product Catalog pieces with logic of their own (#66): the stats cards
 * (counts and shortcuts), the filter bar (clear button, view toggle,
 * currency), the table (selection, sort, row actions) and the grouped view.
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { reactive } from 'vue'
import ProductStatsCards from '@/components/products/ProductStatsCards.vue'
import ProductFilters from '@/components/products/ProductFilters.vue'
import ProductTable from '@/components/products/ProductTable.vue'
import ProductGroupedView from '@/components/products/ProductGroupedView.vue'
import { Icon, NuxtLink } from '../stubs/nuxt-components'
import type { SupplierProduct } from '@/composables/useSupplierScraper'

const global = { stubs: { Icon, NuxtLink } }

const product = (id: number, overrides: Partial<SupplierProduct> = {}): SupplierProduct => ({
  id,
  supplier_id: 1,
  product_url: `https://example.com/${id}`,
  name: `Product ${id}`,
  currency: 'EUR',
  in_stock: true,
  match_status: 'pending',
  manually_reviewed: false,
  ...overrides,
})

const formatters = {
  displayCurrency: 'EUR',
  formatPrice: (price?: number | null, currency?: string) => `${currency} ${price}`,
  formatPriceWithOriginal: (price?: number | null, currency?: string) => ({
    display: `EUR ${price}`,
    original: `${currency} ${price}`,
    converted: true,
  }),
  getCountryFlag: (code: string) => `[${code}]`,
  getMatchStatusColor: () => 'bg-yellow-100',
  getMatchStatusLabel: (status: string) => status.toUpperCase(),
}

describe('ProductStatsCards', () => {
  // The whole catalogue's counts, from GET /supplier-products/stats (#705).
  const stats = {
    total: 8000,
    categories: { fermentable: 1200, hop: 640, yeast: 210, equipment: 900 },
    matched: 75,
    in_stock: 7000,
    out_of_stock: 800,
    gone: 200,
  }

  it('counts malts (and fermentables), hops, yeasts, matched and all', () => {
    const wrapper = mount(ProductStatsCards, { props: { stats }, global })
    const counts = wrapper.findAll('[data-testid="list-stat-value"]').map((s) => s.text())
    expect(counts).toEqual(['1200', '640', '210', '75', '8000'])
  })

  it('shows zeros until the counts arrive', () => {
    const wrapper = mount(ProductStatsCards, { props: { stats: null }, global })
    const counts = wrapper.findAll('[data-testid="list-stat-value"]').map((s) => s.text())
    expect(counts).toEqual(['0', '0', '0', '0', '0'])
  })

  it('turns a click into a filter', async () => {
    const wrapper = mount(ProductStatsCards, { props: { stats }, global })
    const cards = wrapper.findAll('.cursor-pointer')
    await cards[0].trigger('click')
    await cards[3].trigger('click')
    await cards[4].trigger('click')
    expect(wrapper.emitted('filter-category')).toEqual([['fermentable']])
    expect(wrapper.emitted('filter-match-status')).toEqual([['matched']])
    expect(wrapper.emitted('clear-filters')).toHaveLength(1)
  })
})

describe('ProductFilters', () => {
  const props = (overrides: Record<string, unknown> = {}) => ({
    suppliers: [{ id: 1, name: 'Malt House', country_code: 'CZ' }] as any,
    categories: ['hop', 'malt'],
    matchStatuses: ['pending', 'matched'],
    displayCurrency: 'EUR',
    supportedCurrencies: [{ code: 'EUR', symbol: '€' }],
    getCountryFlag: formatters.getCountryFlag,
    getMatchStatusLabel: formatters.getMatchStatusLabel,
    searchQuery: '',
    selectedSupplier: 'all',
    selectedCategory: 'all',
    selectedMatchStatus: 'all',
    viewMode: 'table' as const,
    ...overrides,
  })

  /** The view toggle (three buttons) plus, when filtering, the clear button. */
  const buttons = (wrapper: ReturnType<typeof mount>) =>
    wrapper.findAll('button').filter((b) => !b.attributes('role'))

  it('offers the clear button only while something is filtered', () => {
    expect(buttons(mount(ProductFilters, { props: props(), global }))).toHaveLength(3)
    for (const filtered of [
      { searchQuery: 'malt' },
      { selectedSupplier: '1' },
      { selectedCategory: 'hop' },
      { selectedMatchStatus: 'matched' },
    ]) {
      const wrapper = mount(ProductFilters, { props: props(filtered), global })
      expect(buttons(wrapper), JSON.stringify(filtered)).toHaveLength(4)
    }
  })

  it('switches the view and clears through the page', async () => {
    const wrapper = mount(ProductFilters, { props: props({ searchQuery: 'x' }), global })
    const [, grid, grouped, clear] = buttons(wrapper)
    await grid.trigger('click')
    await grouped.trigger('click')
    await clear.trigger('click')
    expect(wrapper.emitted('update:viewMode')).toEqual([['grid'], ['grouped']])
    expect(wrapper.emitted('clear-filters')).toHaveLength(1)
  })

  it('writes the search box to the page', async () => {
    const wrapper = mount(ProductFilters, { props: props(), global })
    await wrapper.get('input').setValue('pale')
    expect(wrapper.emitted('update:searchQuery')).toEqual([['pale']])
  })
})

describe('ProductTable', () => {
  const props = (overrides: Record<string, unknown> = {}) => ({
    products: [
      product(1, { name: 'Pilsner', price: 450, currency: 'CZK', last_seen_at: undefined }),
      product(2, { name: 'Citra', price: 12, supplier_id: 2, in_stock: false }),
    ],
    suppliers: [
      { id: 1, name: 'Malt House', country_code: 'CZ' },
      { id: 2, name: 'Hop Shop', country_code: 'DE' },
    ] as any,
    sortBy: 'name' as const,
    sortOrder: 'asc' as const,
    selectAll: false,
    selectedProducts: reactive(new Set([2])),
    formatters,
    ...overrides,
  })

  it('prints each product with its price, supplier and status', () => {
    const wrapper = mount(ProductTable, { props: props(), global })
    const rows = wrapper.findAll('tbody tr')
    expect(rows).toHaveLength(2)
    expect(rows[0].text()).toContain('Pilsner')
    expect(rows[0].text()).toContain('CZK 450')
    // Shown in another currency: the original price is beside it.
    expect(rows[0].text()).toContain('(CZK 450)')
    expect(rows[0].text()).toContain('[CZ]')
    expect(rows[0].text()).toContain('Malt House')
    expect(rows[0].text()).toContain('PENDING')
    expect(rows[1].text()).toContain('Out')
    expect(rows[1].text()).toContain('Hop Shop')
  })

  it('marks the selected rows', () => {
    const wrapper = mount(ProductTable, { props: props(), global })
    const rows = wrapper.findAll('tbody tr')
    expect(rows[0].classes()).not.toContain('bg-muted/30')
    expect(rows[1].classes()).toContain('bg-muted/30')
  })

  it('shows the sort arrow on the sorted column, and asks to re-sort', async () => {
    const wrapper = mount(ProductTable, {
      props: props({ sortBy: 'price', sortOrder: 'desc' }),
      global,
    })
    const heads = wrapper.findAll('th')
    expect(heads[3].find('[data-icon="lucide:chevron-down"]').exists()).toBe(true)
    expect(heads[2].find('[data-icon^="lucide:chevron"]').exists()).toBe(false)
    await heads[6].trigger('click')
    expect(wrapper.emitted('toggle-sort')).toEqual([['supplier']])
  })

  // #711: the name and the picture open the product; the row (and so its
  // price) is not a link any more.
  it('opens a product from its name and picture, not from the row', async () => {
    const wrapper = mount(ProductTable, { props: props(), global })
    const row = wrapper.findAll('tbody tr')[0]
    expect(row.get('[data-testid="product-row-name"]').attributes('href')).toBe('/products/1')
    expect(row.get('[data-testid="product-row-name"]').text()).toBe('Pilsner')
    expect(row.get('[data-testid="product-row-image"]').attributes('href')).toBe('/products/1')
    // The price cell holds no link.
    expect(row.findAll('td')[3].find('a').exists()).toBe(false)
    expect(row.classes()).not.toContain('cursor-pointer')
    await row.trigger('click')
    expect(wrapper.emitted('view')).toBeUndefined()
  })

  it('selects from the checkbox, and edits and deletes from the buttons', async () => {
    const wrapper = mount(ProductTable, { props: props(), global })
    const row = wrapper.findAll('tbody tr')[0]
    await row.get('input[type="checkbox"]').setValue(true)
    const actions = row.findAll('td').at(-1)!.findAll('button')
    await actions[0].trigger('click')
    await actions[1].trigger('click')
    expect(wrapper.emitted('toggle-select')).toEqual([[1]])
    expect(wrapper.emitted('edit')![0][0]).toMatchObject({ id: 1 })
    expect(wrapper.emitted('delete')![0][0]).toMatchObject({ id: 1 })
  })
})

describe('ProductGroupedView', () => {
  // Same currency in and out: no original beside the price.
  const sameCurrency = {
    ...formatters,
    formatPriceWithOriginal: (price?: number | null) => ({
      display: `€${price}`,
      original: null,
      converted: false,
    }),
  }

  it('shows loading, then the error, then the empty line', () => {
    const base = { groupedProducts: [], formatters: sameCurrency }
    expect(
      mount(ProductGroupedView, { props: { ...base, loading: true, error: null }, global })
        .find('[data-icon="lucide:loader-2"]').exists()
    ).toBe(true)
    expect(
      mount(ProductGroupedView, { props: { ...base, loading: false, error: 'HTTP 500' }, global })
        .text()
    ).toContain('HTTP 500')
    expect(
      mount(ProductGroupedView, { props: { ...base, loading: false, error: null }, global })
        .text()
    ).toContain('No grouped products.')
  })

  it('lists each size, each a link to its own product; the price is only text', () => {
    const wrapper = mount(ProductGroupedView, {
      props: {
        groupedProducts: [
          {
            supplier_id: 1,
            base_name: 'pilsner',
            name: 'Pilsner Malt',
            category: null,
            manufacturer: null,
            image_url: null,
            variant_count: 2,
            price_min: 18.4,
            price_max: 18.4,
            variants: [
              { product_id: 7, package_size: '5 kg', package_unit: 'kg', package_size_value: 5, price: 18.4, price_per_unit: null, in_stock: true, product_url: null },
              { product_id: 8, package_size: null, package_unit: null, package_size_value: null, price: null, price_per_unit: null, in_stock: false, product_url: null },
            ],
          },
        ],
        loading: false,
        error: null,
        formatters: sameCurrency,
      },
      global,
    })
    expect(wrapper.get('ul').attributes('aria-label')).toBe('2 sizes')
    const variants = wrapper.findAll('[data-testid="grouped-variant"]')
    expect(variants[0].text()).toContain('€18.4')
    expect(variants[1].text()).toContain('—')
    expect(variants.map((v) => v.get('a').attributes('href'))).toEqual(['/products/7', '/products/8'])
    // Only the size is the link, not the price.
    expect(variants[0].get('a').text()).not.toContain('€18.4')
    // The name opens the group's first size.
    expect(wrapper.get('[data-testid="grouped-card-name"]').attributes('href')).toBe('/products/7')
  })
})
