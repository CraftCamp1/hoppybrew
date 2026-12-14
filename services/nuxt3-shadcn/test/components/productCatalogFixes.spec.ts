/**
 * The Product Catalog bugs of #528, one block each:
 *
 * 1. The Malts card counted "malt" and "fermentable" products but filtered by
 *    "fermentable" alone, so a product the Add Product form had saved as
 *    "malt" was counted and never listed. The live catalogue stores all its
 *    malts as "fermentable" (59 of 249 on 10 Dec 2026, none as "malt").
 * 2. The grouped view printed every variant's price as if it were EUR (the
 *    grouped endpoint gives a variant no currency) and dropped the size's
 *    unit: the scrapers store "1" and "kg" in two columns.
 * 3. At 390 px the header's five buttons overflowed; icon-only buttons had no
 *    accessible name.
 * 4. The match-status filter offered "needs_review", which is not a status,
 *    under its raw name, and had no low_confidence or manually_linked.
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { reactive } from 'vue'
import ProductStatsCards from '@/components/products/ProductStatsCards.vue'
import ProductGroupedView from '@/components/products/ProductGroupedView.vue'
import ProductCatalogHeader from '@/components/products/ProductCatalogHeader.vue'
import ProductFilters from '@/components/products/ProductFilters.vue'
import ProductTable from '@/components/products/ProductTable.vue'
import ProductGrid from '@/components/products/ProductGrid.vue'
import {
  PRODUCT_MATCH_STATUSES,
  productCategoryIcon,
  variantSizeLabel,
} from '@/composables/productCatalog'
import { useProductFilters } from '@/composables/useProductFilters'
import type { GroupedProduct } from '@/composables/useSupplierProducts'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import type { SupplierProduct } from '@/composables/useSupplierScraper'
import { Icon, NuxtLink } from '../stubs/nuxt-components'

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
  displayCurrency: 'DKK',
  formatPrice: (price?: number | null, currency?: string) => `${currency} ${price}`,
  formatPriceWithOriginal: (price?: number | null, currency?: string) =>
    currency === 'DKK'
      ? { display: `DKK ${price}`, original: null, converted: false }
      : { display: `DKK (from ${currency}) ${price}`, original: `${currency} ${price}`, converted: true },
  getCountryFlag: (code: string) => `[${code}]`,
  getMatchStatusColor: () => 'bg-yellow-100',
  getMatchStatusLabel: (status: string) => status,
}

describe('the Malts card (#528)', () => {
  // The server counts by family (#705): "malt", "Malts" and "fermentable"
  // products all come back as "fermentable", which the card shows and the
  // category filter sends (the server takes the family again).
  const stats = {
    total: 4,
    categories: { fermentable: 3, hop: 1 },
    matched: 0,
    in_stock: 4,
    out_of_stock: 0,
    gone: 0,
  }

  it('lists every malt it counts', async () => {
    const cards = mount(ProductStatsCards, { props: { stats }, global })
    const malts = cards.findAll('.cursor-pointer')[0]
    expect(malts.text()).toContain('Malts')
    await malts.trigger('click')
    const [[category]] = cards.emitted('filter-category') as [[string]]

    // What the page does with the click: the request names the family.
    const filters = useProductFilters()
    filters.selectedCategory.value = category

    expect(category).toBe('fermentable')
    expect(malts.get('[data-testid="list-stat-value"]').text()).toBe('3')
    expect(filters.productListQuery().category).toBe('fermentable')
  })

  it('gives a fermentable the wheat icon, as a malt', () => {
    expect(productCategoryIcon('fermentable').icon).toBe('lucide:wheat')
    expect(productCategoryIcon('malt').icon).toBe('lucide:wheat')
  })
})

describe('the grouped view (#528)', () => {
  const size = { package_size_value: null, price_per_unit: null, product_url: null }
  const group: GroupedProduct = {
    supplier_id: 1,
    base_name: 'pilsner malt',
    name: 'Pilsner Malt',
    category: null,
    manufacturer: null,
    image_url: null,
    price_min: 3.2,
    price_max: 120,
    variant_count: 3,
    variants: [
      { ...size, product_id: 7, package_size: '500', package_unit: 'g', price: 3.2, in_stock: true },
      { ...size, product_id: 8, package_size: '1', package_unit: 'kg', price: 120, in_stock: true },
      { ...size, product_id: 9, package_size: '25 kg', package_unit: 'kg', price: 45, in_stock: false },
    ],
  }

  const mountGrouped = () =>
    mount(ProductGroupedView, {
      props: {
        groupedProducts: [group],
        loading: false,
        error: null,
        formatters,
        // Each variant's own product: the 1 kg bag is priced in CZK.
        currencyByProductId: { 7: 'EUR', 8: 'CZK', 9: 'DKK' },
      },
      global,
    })

  it('shows each price in the display currency, from its own currency', () => {
    const variants = mountGrouped().findAll('[data-testid="grouped-variant"]')
    expect(variants[0].text()).toContain('DKK (from EUR) 3.2')
    expect(variants[0].text()).toContain('(EUR 3.2)')
    expect(variants[1].text()).toContain('DKK (from CZK) 120')
    expect(variants[1].text()).toContain('(CZK 120)')
    // Already in the display currency: no original beside it.
    expect(variants[2].text()).toContain('DKK 45')
    expect(variants[2].text()).not.toContain('(')
  })

  it('prints each size with its unit', () => {
    const variants = mountGrouped().findAll('[data-testid="grouped-variant"]')
    expect(variants[0].text()).toContain('500 g')
    expect(variants[1].text()).toContain('1 kg')
    // A size that already says its unit is not given it twice.
    expect(variants[2].text()).toContain('25 kg')
    expect(variants[2].text()).not.toContain('25 kg kg')
  })

  it('labels a size with or without a unit', () => {
    expect(variantSizeLabel({ package_size: '11.5', package_unit: 'g' })).toBe('11.5 g')
    expect(variantSizeLabel({ package_size: 100, package_unit: null })).toBe('100')
    expect(variantSizeLabel({ package_size: '5kg', package_unit: 'kg' })).toBe('5kg')
    expect(variantSizeLabel({ package_size: null, package_unit: 'kg' })).toBe('—')
  })
})

describe('the header at phone width (#528)', () => {
  const passThrough = { template: '<div><slot /></div>' }
  const menuItem = {
    emits: ['click'],
    template: '<div role="menuitem" @click="$emit(\'click\')"><slot /></div>',
  }
  const mountHeader = () =>
    mount(ProductCatalogHeader, {
      props: {
        shownCount: 3,
        totalCount: 5,
        loading: false,
        exporting: false,
        matching: false,
        refreshingImages: false,
      },
      global: {
        stubs: {
          Icon,
          // Rendered inline and open, so the menu's items can be read.
          DropdownMenu: passThrough,
          DropdownMenuTrigger: passThrough,
          DropdownMenuContent: passThrough,
          DropdownMenuItem: menuItem,
        },
      },
    })

  it('keeps only Add Product as a button below sm, the rest in a menu', () => {
    const header = mountHeader()
    const row = header.get('[data-testid="product-actions-row"]')
    const menu = header.get('[data-testid="product-actions-menu"]')

    // The row of four is hidden on a phone; the menu only shows there.
    expect(row.classes()).toEqual(expect.arrayContaining(['hidden', 'sm:flex', 'sm:flex-wrap']))
    expect(menu.classes()).toContain('sm:hidden')
    const items = menu.findAll('[role="menuitem"]').map((i) => i.text())
    expect(items).toEqual(['Import CSV', 'Export CSV', 'Match All', 'Load Images'])

    // Add Product is outside both, and the buttons' row wraps.
    const add = header.findAll('button').find((b) => b.text() === 'Add Product')!
    expect(row.element.contains(add.element)).toBe(false)
    expect(menu.element.contains(add.element)).toBe(false)
    expect(add.element.parentElement!.classList).toContain('flex-wrap')
  })

  it('runs each action from the menu', async () => {
    const header = mountHeader()
    for (const item of header.get('[data-testid="product-actions-menu"]').findAll('[role="menuitem"]')) {
      await item.trigger('click')
    }
    expect(Object.keys(header.emitted())).toEqual(
      expect.arrayContaining(['import', 'export', 'match-all', 'refresh-images'])
    )
  })

  it('names the menu button', () => {
    const trigger = mountHeader().get('[data-testid="product-actions-menu"] button')
    expect(trigger.text()).toBe('')
    expect(trigger.attributes('aria-label')).toBe('More product actions')
  })
})

describe('every icon-only button on the products page has a name (#528)', () => {
  /** Buttons with no text of their own must carry an aria-label. */
  const unnamed = (wrapper: ReturnType<typeof mount>) =>
    wrapper
      .findAll('button')
      .filter((b) => b.text().trim() === '' && !b.attributes('aria-label'))
      .map((b) => b.html())

  const rows = [product(1, { name: 'Pilsner' }), product(2, { name: 'Citra' })]

  it('in the filter bar', () => {
    const filters = mount(ProductFilters, {
      props: {
        suppliers: [],
        categories: [],
        matchStatuses: PRODUCT_MATCH_STATUSES,
        displayCurrency: 'EUR',
        supportedCurrencies: [{ code: 'EUR', symbol: '€' }],
        getCountryFlag: formatters.getCountryFlag,
        getMatchStatusLabel: formatters.getMatchStatusLabel,
        searchQuery: 'x',
        selectedSupplier: 'all',
        selectedCategory: 'all',
        selectedMatchStatus: 'all',
        viewMode: 'table',
      },
      global,
    })
    expect(unnamed(filters)).toEqual([])
    expect(filters.find('button[aria-label="Clear filters"]').exists()).toBe(true)
    expect(filters.get('button[aria-label="Table view"]').attributes('aria-pressed')).toBe('true')
  })

  it('in the table and the grid', () => {
    const shared = { products: rows, suppliers: [], selectedProducts: reactive(new Set<number>()), formatters }
    const table = mount(ProductTable, {
      props: { ...shared, sortBy: 'name', sortOrder: 'asc', selectAll: false },
      global,
    })
    const grid = mount(ProductGrid, { props: shared, global })
    expect(unnamed(table)).toEqual([])
    expect(unnamed(grid)).toEqual([])
    expect(table.find('button[aria-label="Delete Citra"]').exists()).toBe(true)
    expect(grid.find('button[aria-label="Edit Pilsner"]').exists()).toBe(true)
  })
})

describe('the match-status filter (#528)', () => {
  const { getMatchStatusLabel } = useSupplierScraper()

  it('offers every status a product can have, by name', () => {
    expect(PRODUCT_MATCH_STATUSES).toEqual(
      expect.arrayContaining(['pending', 'matched', 'low_confidence', 'manually_linked', 'no_match'])
    )
    for (const status of PRODUCT_MATCH_STATUSES) {
      expect(getMatchStatusLabel(status), status).not.toBe(status)
    }
  })

  it('does not offer "needs_review", which no product has', () => {
    expect(PRODUCT_MATCH_STATUSES).not.toContain('needs_review')
  })
})
