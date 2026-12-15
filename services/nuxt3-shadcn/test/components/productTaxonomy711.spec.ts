/**
 * Our own product category tree on the products page (#711): the filters
 * and their URL, the tree and its phone sheet, the tag chips, the grouped
 * view cut into sections with full-width pictures, and the name and picture
 * as the links to a product (the price is not one).
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { reactive } from 'vue'
import ProductCategoryTree from '@/components/products/ProductCategoryTree.vue'
import ProductCategorySheet from '@/components/products/ProductCategorySheet.vue'
import ProductTagChips from '@/components/products/ProductTagChips.vue'
import ProductGroupedView from '@/components/products/ProductGroupedView.vue'
import ProductGrid from '@/components/products/ProductGrid.vue'
import { productQueryParams, useProductFilters } from '@/composables/useProductFilters'
import {
  groupSections,
  humanizeTaxonomyKey,
  indexTaxonomy,
  subcategoryLabel,
  tagLabel,
} from '@/composables/productTaxonomy'
import type {
  GroupedProduct,
  GroupedProductVariant,
  ProductTaxonomy,
} from '@/composables/useSupplierProducts'
import type { ScrapingSupplier, SupplierProduct } from '@/composables/useSupplierScraper'
import { Icon, NuxtLink } from '../stubs/nuxt-components'

const passThrough = { template: '<div><slot /></div>' }
const global = { stubs: { Icon, NuxtLink } }

const TAXONOMY: ProductTaxonomy = {
  version: 1,
  categories: [
    {
      key: 'kegging', label: 'Kegging', count: 120,
      subcategories: [
        { key: 'kegs', label: 'Kegs', count: 50 },
        { key: 'couplers', label: 'Couplers', count: 70 },
      ],
    },
    {
      key: 'fittings', label: 'Fittings', count: 40,
      subcategories: [{ key: 'tri-clamp', label: 'Tri-clamp', count: 40 }],
    },
  ],
  tags: [
    { key: 'ball-lock', label: 'Ball lock', count: 30 },
    { key: 'tc-1.5', label: 'TC 1.5"', count: 12 },
    { key: 'co2', label: 'CO2', count: 9 },
  ],
}

const variant = (id: number, overrides: Partial<GroupedProductVariant> = {}): GroupedProductVariant => ({
  product_id: id, package_size: null, package_unit: null, package_size_value: null,
  price: 10, price_per_unit: null, in_stock: true, product_url: null, ...overrides,
})

const group = (name: string, sub: string | null, cat: string | null, ids: number[], overrides: Partial<GroupedProduct> = {}): GroupedProduct => ({
  base_name: name.toLowerCase(), name, supplier_id: 1, category: null, manufacturer: null,
  image_url: `https://shop.test/${ids[0]}.jpg`, variants: ids.map((id) => variant(id)),
  variant_count: ids.length, price_min: 10, price_max: 10,
  taxonomy_category: cat, taxonomy_subcategory: sub, ...overrides,
})

const formatters = {
  displayCurrency: 'EUR',
  formatPrice: (price?: number | null) => `€${price}`,
  formatPriceWithOriginal: (price?: number | null) => ({ display: `€${price}`, original: null, converted: false }),
  getCountryFlag: () => '',
  getMatchStatusColor: () => '',
  getMatchStatusLabel: (s: string) => s,
}

describe('the category filters and their URL', () => {
  it('sends each tag as its own parameter', () => {
    expect(productQueryParams({ group: 'kegging', tag: ['ball-lock', 'co2'], limit: 50 }).toString())
      .toBe('group=kegging&tag=ball-lock&tag=co2&limit=50')
    expect(productQueryParams({ tag: [] }).toString()).toBe('')
  })

  it('asks for the category, subcategory and tags, and keeps them in the URL', () => {
    const f = useProductFilters()
    f.selectCategory('kegging', 'couplers')
    f.toggleTag('ball-lock')
    f.toggleTag('co2')
    expect(f.productFilterQuery()).toMatchObject({
      group: 'kegging', subcategory: 'couplers', tag: ['ball-lock', 'co2'],
    })
    expect(f.routeQuery()).toEqual({ group: 'kegging', sub: 'couplers', tags: 'ball-lock,co2' })
    f.toggleTag('ball-lock')
    expect(f.selectedTags.value).toEqual(['co2'])
  })

  it('reads them back from a link, and clears them', () => {
    const f = useProductFilters()
    f.applyRouteQuery({ group: 'fittings', sub: 'tri-clamp', tags: 'tc-1.5, ,tc-1.5,stainless' })
    expect(f.selectedGroup.value).toBe('fittings')
    expect(f.selectedSubcategory.value).toBe('tri-clamp')
    expect(f.selectedTags.value).toEqual(['tc-1.5', 'stainless'])
    f.clearFilters()
    expect(f.productFilterQuery()).toMatchObject({ group: undefined, subcategory: undefined, tag: undefined })
  })

  it('choosing a top category drops the subcategory, and All drops both', () => {
    const f = useProductFilters()
    f.selectCategory('kegging', 'kegs')
    f.selectCategory('fittings')
    expect([f.selectedGroup.value, f.selectedSubcategory.value]).toEqual(['fittings', 'all'])
    f.selectCategory('all', 'kegs')
    expect([f.selectedGroup.value, f.selectedSubcategory.value]).toEqual(['all', 'all'])
  })

  it('counts under the filters, without the sort and price range', () => {
    const f = useProductFilters()
    f.searchQuery.value = 'keg'
    f.priceMin.value = 5
    f.sortBy.value = 'price'
    f.selectCategory('kegging')
    const stats = f.productStatsQuery()
    expect(stats).toMatchObject({ search: 'keg', group: 'kegging' })
    expect(stats).not.toHaveProperty('sort_by')
    expect(stats).not.toHaveProperty('price_min')
  })
})

describe('the taxonomy helpers', () => {
  it('names a key from the tree, or from the key itself', () => {
    const index = indexTaxonomy(TAXONOMY)
    expect(subcategoryLabel(index, 'couplers')).toBe('Couplers')
    expect(subcategoryLabel(index, 'wort-chilling')).toBe('Wort chilling')
    expect(tagLabel(index, 'tc-1.5')).toBe('TC 1.5"')
    expect(humanizeTaxonomyKey('')).toBe('')
    expect(index.subcategory.get('kegs')?.parent).toBe('kegging')
  })

  it('cuts a page into one section per run of a subcategory', () => {
    const sections = groupSections([
      group('Keg A', 'kegs', 'kegging', [1]),
      group('Keg B', 'kegs', 'kegging', [2]),
      group('Coupler', 'couplers', 'kegging', [3]),
      group('Unclassified', null, null, [4]),
    ])
    expect(sections.map((s) => [s.key, s.groups.length])).toEqual([
      ['kegging/kegs', 2], ['kegging/couplers', 1], ['other/other-misc', 1],
    ])
  })
})

describe('ProductCategoryTree', () => {
  it('lists the categories with their counts, and opens the chosen one', () => {
    const tree = mount(ProductCategoryTree, {
      props: { taxonomy: TAXONOMY, group: 'kegging', subcategory: 'couplers' }, global,
    })
    const rows = tree.findAll('[data-category]')
    expect(rows.map((r) => r.find('button').text())).toEqual(['Kegging120', 'Fittings40'])
    expect(tree.find('button').text()).toContain('All products160')
    // Only the chosen category shows its subcategories.
    expect(tree.findAll('[data-subcategory]').map((s) => s.text())).toEqual(['Kegs50', 'Couplers70'])
    expect(tree.get('[data-subcategory="couplers"] button').attributes('aria-current')).toBe('true')
  })

  it('asks for a category, a subcategory, or all of them', async () => {
    const tree = mount(ProductCategoryTree, {
      props: { taxonomy: TAXONOMY, group: 'kegging', subcategory: 'all' }, global,
    })
    await tree.get('[data-category="fittings"] button').trigger('click')
    await tree.get('[data-subcategory="kegs"] button').trigger('click')
    await tree.find('button').trigger('click')
    expect(tree.emitted('select')).toEqual([['fittings', 'all'], ['kegging', 'kegs'], ['all', 'all']])
  })

  it('counts every listed product under "All products", classified or not (#787)', () => {
    // Fifteen products the list shows, none in a category yet.
    const unclassified = mount(ProductCategoryTree, {
      props: { taxonomy: { version: 1, total: 15, categories: [], tags: [] }, group: 'all', subcategory: 'all' }, global,
    })
    expect(unclassified.find('button').text()).toBe('All products15')
    // More products than the categories hold: the server's total wins.
    const some = mount(ProductCategoryTree, {
      props: { taxonomy: { ...TAXONOMY, total: 175 }, group: 'all', subcategory: 'all' }, global,
    })
    expect(some.find('button').text()).toBe('All products175')
  })

  it('keeps a chosen category the other filters leave empty, so it can be left', () => {
    const tree = mount(ProductCategoryTree, {
      props: { taxonomy: TAXONOMY, group: 'cleaning', subcategory: 'all' }, global,
    })
    expect(tree.get('[data-category="cleaning"]').text()).toContain('Cleaning0')
  })
})

describe('ProductCategorySheet (phone)', () => {
  const mountSheet = (props: { group: string; subcategory: string }) =>
    mount(ProductCategorySheet, {
      props: { taxonomy: TAXONOMY, ...props },
      global: {
        stubs: {
          Icon, NuxtLink, Dialog: passThrough, DialogContent: passThrough,
          DialogHeader: passThrough, DialogTitle: passThrough, DialogDescription: passThrough,
        },
      },
    })

  it('says where you are, is hidden on a wide screen, and closes on a choice', async () => {
    const sheet = mountSheet({ group: 'kegging', subcategory: 'couplers' })
    expect(sheet.get('[data-testid="product-category-sheet"]').classes()).toContain('xl:hidden')
    expect(sheet.get('[data-testid="product-category-where"]').text()).toBe('Kegging › Couplers')
    await sheet.get('[data-category="fittings"] button').trigger('click')
    expect(sheet.emitted('select')).toEqual([['fittings', 'all']])
  })

  it('goes back to all categories from the cross', async () => {
    const sheet = mountSheet({ group: 'kegging', subcategory: 'all' })
    await sheet.get('[aria-label="Show all categories"]').trigger('click')
    expect(sheet.emitted('select')).toEqual([['all', 'all']])
    expect(mountSheet({ group: 'all', subcategory: 'all' }).find('[aria-label="Show all categories"]').exists())
      .toBe(false)
  })
})

describe('ProductTagChips', () => {
  it('shows the commonest tags with counts, the chosen ones first', async () => {
    const chips = mount(ProductTagChips, {
      props: { tags: TAXONOMY.tags, selected: ['co2', 'stainless'], limit: 1 }, global,
    })
    const buttons = chips.findAll('button')
    expect(buttons.map((b) => [b.text(), b.attributes('aria-pressed')])).toEqual([
      ['CO2', 'true'], ['Stainless', 'true'], ['Ball lock 30', 'false'], ['+1 more', undefined],
      ['Clear tags', undefined],
    ])
    await buttons[2].trigger('click')
    await buttons[0].trigger('click')
    expect(chips.emitted('toggle')).toEqual([['ball-lock'], ['co2']])
    await buttons[3].trigger('click')
    expect(chips.text()).toContain('TC 1.5" 12')
  })

  it('shows nothing without tags', () => {
    expect(mount(ProductTagChips, { props: { tags: [], selected: [] }, global }).html()).toBe('<!--v-if-->')
  })
})

describe('the grouped view in sections (#711)', () => {
  const mountGrouped = (groups: GroupedProduct[], extra: Record<string, unknown> = {}) =>
    mount(ProductGroupedView, {
      props: {
        groupedProducts: groups, loading: false, error: null, formatters, taxonomy: TAXONOMY,
        suppliers: [{ id: 1, name: 'Example Homebrew Shop', country_code: 'SK' }] as ScrapingSupplier[],
        ...extra,
      },
      global,
    })

  it('heads each section with its category, subcategory and count, kept in view', () => {
    const view = mountGrouped([
      group('Keg 19 l', 'kegs', 'kegging', [1]),
      group('Ball lock coupler', 'couplers', 'kegging', [2]),
    ])
    const headings = view.findAll('[data-testid="grouped-section-heading"]')
    expect(headings.map((h) => h.text().replace(/\s+/g, ' '))).toEqual([
      'Kegging › Kegs50 products', 'Kegging › Couplers70 products',
    ])
    // Under the phone's top bar, at the very top on a wide screen.
    expect(headings[0].classes()).toEqual(expect.arrayContaining(['sticky', 'top-12', 'lg:top-0']))
  })

  it('shows the picture the full width of the card, and links it and the name', () => {
    const view = mountGrouped([
      group('Ball lock coupler', 'couplers', 'kegging', [21, 22], { manufacturer: 'KegLand', tags: ['ball-lock', 'co2', 'tc-1.5', 'stainless'] }),
    ])
    const card = view.get('[data-testid="grouped-card"]')
    const picture = card.get('[data-testid="grouped-card-image"]')
    expect(picture.attributes('href')).toBe('/products/21')
    expect(picture.get('img').classes()).toEqual(expect.arrayContaining(['w-full', 'aspect-square', 'object-contain']))
    expect(card.get('[data-testid="grouped-card-name"]').attributes('href')).toBe('/products/21')
    expect(card.text()).toContain('KegLand · Example Homebrew Shop')
    // At most three tags, by their labels.
    expect(card.text()).toContain('Ball lock')
    expect(card.text()).toContain('TC 1.5"')
    expect(card.text()).not.toContain('Stainless')
    // Two columns on a phone.
    expect(view.get('[data-testid="grouped-section"] .grid').classes()).toContain('grid-cols-2')
  })

  it('says a size without one is in stock, and leaves out the tag the section names', () => {
    const view = mountGrouped([
      group('Clamp', 'tri-clamp', 'fittings', [1], { tags: ['tri-clamp', 'tc-1.5'] }),
    ])
    expect(view.get('[data-testid="grouped-variant"] a').text()).toBe('In stock')
    const card = view.get('[data-testid="grouped-card"]')
    expect(card.text()).toContain('TC 1.5"')
    // tri-clamp is the section: not repeated as a tag ("Tri clamp" untranslated).
    expect(card.text()).not.toContain('Tri clamp')
  })

  it('lists four sizes, and the rest on request', async () => {
    const view = mountGrouped([group('Hose', 'hoses', 'fittings', [1, 2, 3, 4, 5, 6])])
    expect(view.findAll('[data-testid="grouped-variant"]')).toHaveLength(4)
    const more = view.findAll('button').find((b) => b.text() === '+2 more sizes')!
    await more.trigger('click')
    expect(view.findAll('[data-testid="grouped-variant"]')).toHaveLength(6)
    expect(view.findAll('button').some((b) => b.text().includes('more size'))).toBe(false)
  })
})

describe('ProductGrid links (#711)', () => {
  const product = (id: number): SupplierProduct => ({
    id, supplier_id: 1, product_url: `https://x.test/${id}`, name: `Product ${id}`,
    currency: 'EUR', price: 4, in_stock: true, match_status: 'pending', manually_reviewed: false,
    image_url: `https://x.test/${id}.jpg`,
  })

  it('opens a product from its name and picture; the card and price are not links', async () => {
    const grid = mount(ProductGrid, {
      props: {
        products: [product(5)], suppliers: [] as ScrapingSupplier[],
        selectedProducts: reactive(new Set<number>()), formatters,
      },
      global,
    })
    expect(grid.get('[data-testid="product-card-name"]').attributes('href')).toBe('/products/5')
    expect(grid.get('[data-testid="product-card-image"]').attributes('href')).toBe('/products/5')
    const price = grid.findAll('span').find((s) => s.text() === '€4')!
    expect(price.element.closest('a')).toBeNull()
    await grid.get('.grid > *').trigger('click')
    expect(grid.emitted('view')).toBeUndefined()
  })
})
