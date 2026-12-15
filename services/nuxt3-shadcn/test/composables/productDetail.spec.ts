/**
 * The product view's pure helpers (#66), split out of
 * pages/products/[id]/index.vue: category icon, aliases, the detail-refresh
 * test, the inventory summary, the price change and the date format.
 */
import { describe, expect, it } from 'vitest'

import {
  editableProductAliases,
  formatProductDate,
  isBadImageUrl,
  latestPriceChange,
  linkedInventorySummary,
  looksCzech,
  mergeProductAliases,
  productDetailCategoryIcon,
  productNeedsDetailRefresh,
} from '@/composables/productDetail'

describe('productDetailCategoryIcon', () => {
  it('picks the icon by category, case-insensitively', () => {
    expect(productDetailCategoryIcon('Malt').icon).toBe('lucide:wheat')
    expect(productDetailCategoryIcon('hops').icon).toBe('lucide:hop')
    expect(productDetailCategoryIcon('yeast').bg).toBe('bg-purple-100 dark:bg-purple-900/30')
  })

  it('falls back to the package for none or an unknown one', () => {
    expect(productDetailCategoryIcon(undefined)).toEqual({ icon: 'lucide:package', color: 'text-muted-foreground', bg: 'bg-muted' })
    expect(productDetailCategoryIcon('fermentable').icon).toBe('lucide:package')
  })
})

describe('aliases', () => {
  it('reads the product_data aliases, trimmed, strings only', () => {
    expect(editableProductAliases({ product_data: { aliases: [' Pils ', '', 3, 'Pilsen'] } } as any)).toEqual(['Pils', 'Pilsen'])
    expect(editableProductAliases({ product_data: { aliases: 'Pils' } } as any)).toEqual([])
    expect(editableProductAliases({} as any)).toEqual([])
    expect(editableProductAliases(null)).toEqual([])
  })

  it('adds comma-separated aliases, skipping case-insensitive repeats, sorted', () => {
    const current = ['Pils', 'Pilsen Malt']
    expect(mergeProductAliases(current, 'pils, Bohemian Pils,  Base malt ,,')).toEqual([
      'Base malt',
      'Bohemian Pils',
      'Pils',
      'Pilsen Malt',
    ])
    expect(current).toEqual(['Pils', 'Pilsen Malt'])
    expect(mergeProductAliases([], 'a, A')).toEqual(['a'])
  })
})

describe('productNeedsDetailRefresh', () => {
  const complete = { image_url: 'https://x/p.jpg', description: 'A malt.', package_size: '25 kg' } as any

  it('leaves a complete product alone', () => {
    expect(productNeedsDetailRefresh(complete)).toBe(false)
  })

  it('refreshes for a missing field, a bad image or a Czech description', () => {
    expect(productNeedsDetailRefresh({ ...complete, image_url: null })).toBe(true)
    expect(productNeedsDetailRefresh({ ...complete, description: '' })).toBe(true)
    expect(productNeedsDetailRefresh({ ...complete, package_size: null })).toBe(true)
    expect(productNeedsDetailRefresh({ ...complete, image_url: 'https://x/woocommerce-placeholder.png' })).toBe(true)
    expect(productNeedsDetailRefresh({ ...complete, description: 'Světlý slad' })).toBe(true)
  })

  it('knows a bad image and Czech text', () => {
    expect(isBadImageUrl(undefined)).toBe(true)
    expect(isBadImageUrl('   ')).toBe(true)
    expect(isBadImageUrl('data:image/png;base64,xx')).toBe(true)
    expect(isBadImageUrl('https://x/logo.SVG')).toBe(true)
    expect(isBadImageUrl('https://x/placeholder.jpg')).toBe(true)
    expect(isBadImageUrl('https://x/pils.jpg')).toBe(false)
    expect(looksCzech('Plzeňský slad')).toBe(true)
    expect(looksCzech('Pilsner malt')).toBe(false)
    expect(looksCzech(null)).toBe(false)
  })
})

describe('linkedInventorySummary', () => {
  it('is null without items', () => {
    expect(linkedInventorySummary([])).toBeNull()
  })

  it('adds the stock in the first unit and finds the nearest expiry', () => {
    expect(
      linkedInventorySummary([
        { current_stock: 25000, current_stock_unit: 'g', nearest_expiry: '2027-06-30' },
        { current_stock: '12500' as any, nearest_expiry: '2027-03-15' },
        { current_stock: null, nearest_expiry: null },
      ])
    ).toEqual({ totalStock: 37500, unit: 'g', nearestExpiry: '2027-03-15' })
    expect(linkedInventorySummary([{ default_unit: 'kg' }])).toEqual({ totalStock: 0, unit: 'kg', nearestExpiry: undefined })
  })
})

describe('latestPriceChange', () => {
  const rec = (price: number) => ({ price, currency: 'EUR', recorded_at: '2026-12-01T00:00:00Z' })

  it('needs two prices', () => {
    expect(latestPriceChange([])).toBeNull()
    expect(latestPriceChange([rec(10)])).toBeNull()
  })

  it('compares the newest with the one before', () => {
    expect(latestPriceChange([rec(38.9), rec(36.5)])).toEqual({ amount: 38.9 - 36.5, percentage: '6.6', isIncrease: true })
    expect(latestPriceChange([rec(9), rec(10)])).toEqual({ amount: -1, percentage: '-10.0', isIncrease: false })
  })
})

describe('formatProductDate', () => {
  it('writes the date and time in the app’s one format, or N/A (2.1.1)', () => {
    expect(formatProductDate(undefined)).toBe('N/A')
    const at = '2026-12-01T09:30:00Z'
    // The browser's locale (lib/dates); the specs read it as en-GB. It was
    // pinned to US English before.
    expect(formatProductDate(at)).toBe('1 Dec 2026, 09:30')
  })
})
