/**
 * What a shopping-list line costs from its product, by the pack (#589).
 *
 * The list showed `price × quantity` for kg items, so 5 kg of a 25 kg sack
 * came out at five sack prices, and a gram item with no stored price per gram
 * cost one pack price whatever the quantity. That figure wins over the
 * backend's estimate on the list, so it has to follow the same rule as
 * `modules/wanted_item_cost.py`: an amount by weight or volume costs its share
 * of the pack price; an amount in packs, pieces or no unit is that many packs;
 * anything else has no line cost rather than a wrong one.
 *
 * The cases under `estimateWantedCost` are the backend's own
 * (tests/test_modules/test_wanted_item_cost.py), so the two cannot drift.
 */
import { describe, expect, it } from 'vitest'

import type { WantedItem } from '@/composables/useInventoryLedger'
import { productIdMap, wantedItemCostTotal, wantedItemLineCost } from '@/composables/shoppingList'
import { estimateWantedCost, packageSizeIn } from '@/composables/supplierCost'

const p = (over: Record<string, unknown> = {}) => ({
  price: 9.9,
  package_size: '100g',
  package_unit: 'g',
  package_size_value: 100,
  ...over,
})

describe('packageSizeIn (the backend’s pack_size_in)', () => {
  it.each([
    [p({ package_size: '25kg', package_unit: 'kg', package_size_value: 25000 }), 'kg', 25],
    [p({ package_size: '25kg', package_unit: 'kg', package_size_value: 25000 }), 'g', 25000],
    [p({ package_size: '1kg', package_unit: 'kg', package_size_value: 1 }), 'g', 1000],
    [p({ package_size: '1l', package_unit: 'l', package_size_value: 1000 }), 'ml', 1000],
    // No normalised size: read off the written one.
    [p({ package_size: '500g', package_unit: 'g', package_size_value: null }), 'kg', 0.5],
    [p({ package_size: '500g', package_unit: 'g', package_size_value: 0 }), 'kg', 0.5],
    // Nothing to go on.
    [p({ package_size: null, package_unit: 'g', package_size_value: null }), 'g', null],
    [p({ package_size: '10pcs', package_unit: 'pcs', package_size_value: null }), 'g', null],
    // Grams of something sold by the litre.
    [p({ package_size: '1l', package_unit: 'l', package_size_value: 1000 }), 'g', null],
  ])('%o in %s is %s', (product, unit, expected) => {
    const got = packageSizeIn(product, unit)
    if (expected == null) expect(got).toBeNull()
    else expect(got).toBeCloseTo(expected, 10)
  })
})

describe('estimateWantedCost (the backend’s estimate_wanted_cost)', () => {
  it('is one pack price for one pack’s worth, not a hundred', () => {
    expect(estimateWantedCost(p(), 100, 'g')).toBe(9.9)
  })

  it.each([
    [p(), 250, 'g', 24.75],
    [p(), 0.2, 'kg', 19.8],
    [p({ price: 38.5, package_size: '25kg', package_unit: 'kg', package_size_value: 25000 }), 5, 'kg', 7.7],
    [p({ price: 38.5, package_size: '25kg', package_unit: 'kg', package_size_value: 25000 }), 5000, 'g', 7.7],
    [p({ price: 2.4, package_size: '1kg', package_unit: 'kg', package_size_value: 1 }), 500, 'g', 1.2],
    [p({ price: 6, package_size: '1l', package_unit: 'l', package_size_value: 1000 }), 250, 'ml', 1.5],
    [p(), 3, 'pkg', 29.7],
    [p(), 2, 'pcs', 19.8],
    [p(), 2, null, 19.8],
    [p({ price: 1.2, package_size: null, package_unit: 'pcs', package_size_value: null }), 4, 'pcs', 4.8],
    [p({ price: 0 }), 100, 'g', 0],
  ])('%o: %s %s costs %s', (product, quantity, unit, expected) => {
    expect(estimateWantedCost(product, quantity, unit)).toBeCloseTo(expected, 10)
  })

  it.each([
    [p({ price: null }), 100, 'g'],
    [p({ package_size: null, package_size_value: null }), 100, 'g'],
    [p({ price: 6, package_size: '1l', package_unit: 'l', package_size_value: 1000 }), 100, 'g'],
    [p(), 100, 'tsp'],
    [p(), null, 'g'],
  ])('%o: %s %s has no estimate', (product, quantity, unit) => {
    expect(estimateWantedCost(product, quantity, unit)).toBeNull()
  })
})

describe('wantedItemLineCost', () => {
  const item = (over: Partial<WantedItem>): WantedItem => ({
    id: 1,
    quantity: 1,
    priority: 'normal',
    status: 'wanted',
    created_at: '',
    updated_at: '',
    ...over,
  })
  const byId = productIdMap([
    // Scraped 25 kg sack: 25000 g stored.
    { id: 1, price: 45, package_size: '25kg', package_unit: 'kg', package_size_value: 25000, price_per_unit: 0.0018 },
    // 100 g hop pack with no stored price per gram.
    { id: 2, price: 9.9, package_size: '100g', package_unit: 'g', package_size_value: 100, price_per_unit: null },
    // Added by URL: 1 kg stored as written.
    { id: 3, price: 2.4, package_size: '1kg', package_unit: 'kg', package_size_value: 1 },
    // No pack size at all.
    { id: 4, price: 5 },
  ])

  it('prices 5 kg of a 25 kg sack as a fifth of the sack, not five sacks', () => {
    expect(wantedItemLineCost(item({ product_id: 1, quantity: 5, unit: 'kg' }), byId)).toEqual({
      total: 9,
      display: '45,00\u00A0€/25kg × 5 kg',
    })
  })

  it('prices grams by their share of the pack, whatever the quantity', () => {
    expect(wantedItemLineCost(item({ product_id: 2, quantity: 100, unit: 'g' }), byId)?.total).toBe(9.9)
    expect(wantedItemLineCost(item({ product_id: 2, quantity: 300, unit: 'g' }), byId)).toEqual({
      total: 29.7,
      display: '9,90\u00A0€/100g × 300 g',
    })
    expect(wantedItemLineCost(item({ product_id: 1, quantity: 5000, unit: 'g' }), byId)?.total).toBe(9)
    expect(wantedItemLineCost(item({ product_id: 3, quantity: 250, unit: 'g' }), byId)).toEqual({
      total: 0.6,
      display: '2,40\u00A0€/1kg × 250 g',
    })
  })

  it('counts packs, pieces and unit-less items as that many packs', () => {
    expect(wantedItemLineCost(item({ product_id: 1, quantity: 2, unit: 'pkg' }), byId)).toEqual({
      total: 90,
      display: '45,00\u00A0€ × 2 pkg',
    })
    expect(wantedItemLineCost(item({ product_id: 4, quantity: 3, unit: 'pcs' }), byId)?.total).toBe(15)
    expect(wantedItemLineCost(item({ product_id: 4, quantity: 3 }), byId)?.display).toBe('5,00\u00A0€ × 3')
  })

  it('has no line cost when the amount cannot be put in packs, so the estimate counts', () => {
    expect(wantedItemLineCost(item({ product_id: 4, quantity: 200, unit: 'g' }), byId)).toBeNull()
    expect(wantedItemLineCost(item({ product_id: 2, quantity: 1, unit: 'L' }), byId)).toBeNull()
    expect(wantedItemCostTotal(item({ product_id: 4, quantity: 200, unit: 'g', estimated_cost: 7 }), byId)).toBe(7)
  })
})
