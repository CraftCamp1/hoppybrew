/**
 * The Product Catalog's plain helpers (composables/productCatalog.ts), moved
 * out of pages/products/index.vue (#66).
 */
import { describe, expect, it, vi } from 'vitest'
import {
  formatLastSeen,
  matchStatusTooltip,
  normalizeProductCategory,
  productCategoryIcon,
  productCategoryIconBackground,
  productMatchesSearch,
  productStockTooltip,
  productUnitPrice,
  productsToCsv,
  refusedAsStatus,
  supplierNameFor,
} from '@/composables/productCatalog'
import { ApiError } from '@/composables/useApi'
import { parseCsv } from '@/lib/csv'
import type { SupplierProduct } from '@/composables/useSupplierScraper'

const product = (overrides: Partial<SupplierProduct> = {}): SupplierProduct => ({
  id: 1,
  supplier_id: 7,
  product_url: 'https://example.com/p/1',
  name: 'Pilsner Malt',
  currency: 'EUR',
  in_stock: true,
  match_status: 'pending',
  manually_reviewed: false,
  ...overrides,
})

/** A formatPrice that shows what it was asked, not a locale's idea of it. */
const formatPrice = vi.fn((price?: number | null, currency?: string) =>
  `${currency} ${Number(price).toFixed(2)}`
)

describe('productUnitPrice', () => {
  it('uses the backend price per unit when there is one', () => {
    const p = product({ price_per_unit: 0.0129, package_unit: 'g', currency: 'CZK' })
    expect(productUnitPrice(p, formatPrice)).toEqual({
      price: 12.9,
      unit: '/kg',
      display: 'CZK 12.90/kg',
    })
  })

  it('works out a price per kg from the package size', () => {
    expect(productUnitPrice(product({ price: 5, package_size: '500g' }), formatPrice).display)
      .toBe('EUR 10.00/kg')
    expect(productUnitPrice(product({ price: 20, package_size: '2,5 kg' }), formatPrice).display)
      .toBe('EUR 8.00/kg')
    // A bare number takes the package unit.
    expect(
      productUnitPrice(product({ price: 3, package_size: '1', package_unit: 'l' }), formatPrice)
        .display
    ).toBe('EUR 3.00/kg')
  })

  it('dashes what it cannot read', () => {
    expect(productUnitPrice(product({ price: 5 }), formatPrice).display).toBe('-')
    expect(productUnitPrice(product({ price: 5, package_size: 'a sack' }), formatPrice).display)
      .toBe('-')
    expect(productUnitPrice(product({ price: 5, package_size: '0g' }), formatPrice).display)
      .toBe('-')
  })
})

describe('formatLastSeen', () => {
  const now = new Date('2026-12-10T12:00:00Z')
  it('says how long ago, in words, then a date', () => {
    expect(formatLastSeen(undefined, now)).toBe('Never')
    expect(formatLastSeen('2026-12-10T08:00:00Z', now)).toBe('Today')
    expect(formatLastSeen('2026-12-09T08:00:00Z', now)).toBe('Yesterday')
    expect(formatLastSeen('2026-12-06T12:00:00Z', now)).toBe('4 days ago')
    expect(formatLastSeen('2026-11-24T12:00:00Z', now)).toBe('2 weeks ago')
    expect(formatLastSeen('2026-09-01T12:00:00Z', now)).toBe(
      new Date('2026-09-01T12:00:00Z').toLocaleDateString()
    )
  })
})

describe('productMatchesSearch', () => {
  const p = product({
    name: 'Pale  Ale Malt',
    manufacturer: 'Weyermann',
    product_data: { aliases: ['PA malt', 42] },
  })

  it('needs every word, in any field and any order', () => {
    expect(productMatchesSearch(p, 'malt weyermann')).toBe(true)
    expect(productMatchesSearch(p, 'pale ale malt')).toBe(true)
    expect(productMatchesSearch(p, 'pale lager')).toBe(false)
  })

  it('searches the aliases, and ignores ones that are not text', () => {
    expect(productMatchesSearch(p, 'pa')).toBe(true)
    expect(productMatchesSearch(p, '42')).toBe(false)
  })

  it('lets an empty search through', () => {
    expect(productMatchesSearch(p, '   ')).toBe(true)
  })
})

describe('categories', () => {
  it('folds plurals and case together', () => {
    expect(normalizeProductCategory('Hops')).toBe('hop')
    // A malt is a fermentable, the category the scrapers store (#528).
    expect(normalizeProductCategory(' MALTS ')).toBe('fermentable')
    expect(normalizeProductCategory('malt')).toBe('fermentable')
    expect(normalizeProductCategory('adjunct')).toBe('adjunct')
    expect(normalizeProductCategory(undefined)).toBe('')
  })

  it('gives each category its icon and tile', () => {
    expect(productCategoryIcon('Malt').icon).toBe('lucide:wheat')
    expect(productCategoryIconBackground('malt')).toBe('bg-amber-100 dark:bg-amber-900/30')
    expect(productCategoryIconBackground('hops')).toBe('bg-green-100 dark:bg-green-900/30')
    expect(productCategoryIconBackground('yeast')).toBe('bg-purple-100 dark:bg-purple-900/30')
    expect(productCategoryIconBackground('misc')).toBe('bg-teal-100 dark:bg-teal-900/30')
    // Orange and grey icons sit on the plain tile.
    expect(productCategoryIconBackground('adjunct')).toBe('bg-muted')
    expect(productCategoryIconBackground(undefined)).toBe('bg-muted')
    expect(productCategoryIcon('something else').icon).toBe('lucide:package')
  })
})

describe('tooltips and names', () => {
  it('words the stock tooltip by stock', () => {
    expect(productStockTooltip(product({ in_stock: true }))).toContain('was in stock')
    expect(productStockTooltip(product({ in_stock: false }))).toContain('was out of stock')
    expect(productStockTooltip(product())).toContain('(Unknown)')
  })

  it('explains each match status', () => {
    expect(matchStatusTooltip('matched')).toContain('linked to a library item')
    expect(matchStatusTooltip('needs_review')).toBe('Unknown status')
  })

  it('names a supplier, or says it is unknown', () => {
    const suppliers = [{ id: 7, name: 'Malt House' }] as any
    expect(supplierNameFor(suppliers, 7)).toBe('Malt House')
    expect(supplierNameFor(suppliers, 8)).toBe('Unknown')
  })
})

describe('productsToCsv', () => {
  it('writes a header and one quoted row per product', () => {
    const csv = productsToCsv(
      [
        product({ name: 'Say "malt"', manufacturer: 'A, B', price: 4.5, category: 'malt' }),
        product({ id: 2, in_stock: false, match_status: undefined as any }),
      ],
      (id) => `S${id}`
    )
    const [header, first, second] = csv.split('\n')
    expect(header).toBe(
      'ID,Name,Manufacturer,Category,Price,Currency,In Stock,Supplier,Match Status,Product URL'
    )
    expect(first).toBe(
      '1,"Say ""malt""","A, B",malt,4.5,EUR,Yes,S7,pending,https://example.com/p/1'
    )
    expect(second).toBe('2,Pilsner Malt,,,,EUR,No,S7,pending,https://example.com/p/1')
  })

  it('writes a price of 0 as 0 and quotes category, supplier and URL when they need it (#550)', () => {
    const csv = productsToCsv(
      [
        product({
          price: 0,
          category: 'Malt, base',
          product_url: 'https://example.com/p?a=1,2',
          supplier_id: 3,
        }),
        product({ id: 2, price: undefined }),
      ],
      () => 'Shop "North", SK'
    )
    const rows = parseCsv(csv)
    expect(rows).toHaveLength(3)
    expect(rows[1]).toEqual([
      '1',
      'Pilsner Malt',
      '',
      'Malt, base',
      '0',
      'EUR',
      'Yes',
      'Shop "North", SK',
      'pending',
      'https://example.com/p?a=1,2',
    ])
    // No price is still an empty field, told apart from 0.
    expect(rows[2][4]).toBe('')
    expect(csv.split('\n')[1]).toBe(
      '1,Pilsner Malt,,"Malt, base",0,EUR,Yes,"Shop ""North"", SK",pending,"https://example.com/p?a=1,2"'
    )
  })
})

describe('refusedAsStatus', () => {
  it('names a refused request by its status alone', () => {
    expect(() => refusedAsStatus(new ApiError(500, 'Server Error', null))).toThrow(
      'HTTP 500'
    )
  })

  it('lets anything else through unchanged', () => {
    const offline = new TypeError('Failed to fetch')
    expect(() => refusedAsStatus(offline)).toThrow(offline)
  })
})
