/**
 * The estimated cost in the batch planning order dialogs (#39).
 *
 * Two things were wrong, and both made a product with a perfectly good price
 * show no estimate or a useless one:
 *
 *  - amounts were only converted between kg and g, so a product sold by the
 *    litre or by the piece had no estimate at all;
 *  - the stored price per unit was read as "per `package_unit`". The scrapers
 *    store it per base unit (per gram for a sack sold by the kg), so 5 kg of a
 *    2.00/kg malt was estimated at 0.01.
 *
 * The product rows below are the shapes the supplier catalogue really holds.
 */
import { readdirSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import {
  convertUnits,
  estimateSupplierCost,
  normalizeUnit,
  pricePerUnitOf,
} from '@/composables/supplierCost'

describe('convertUnits', () => {
  it('returns the amount unchanged for the same unit', () => {
    expect(convertUnits(5, 'kg', 'kg')).toBe(5)
    expect(convertUnits(250, 'ml', 'ml')).toBe(250)
    expect(convertUnits(3, 'pcs', 'pcs')).toBe(3)
  })

  it('treats a unit it does not know as convertible to itself only', () => {
    expect(convertUnits(2, 'tsp', 'tsp')).toBe(2)
    expect(convertUnits(2, 'tsp', 'ml')).toBeNull()
    expect(convertUnits(2, 'g', 'tsp')).toBeNull()
  })

  it('converts between g and kg, both ways', () => {
    expect(convertUnits(5, 'kg', 'g')).toBe(5000)
    expect(convertUnits(250, 'g', 'kg')).toBe(0.25)
  })

  it('converts between ml and l, both ways', () => {
    expect(convertUnits(2, 'l', 'ml')).toBe(2000)
    expect(convertUnits(330, 'ml', 'l')).toBeCloseTo(0.33, 10)
  })

  it('converts the other mass units through grams', () => {
    expect(convertUnits(500, 'mg', 'g')).toBe(0.5)
    expect(convertUnits(1, 'lb', 'g')).toBeCloseTo(453.59237, 5)
    expect(convertUnits(1, 'lb', 'oz')).toBeCloseTo(16, 6)
    expect(convertUnits(1, 'kg', 'lb')).toBeCloseTo(2.2046226, 6)
  })

  it('counts a tablet, an item and a piece as one piece each', () => {
    expect(convertUnits(2, 'tablets', 'pcs')).toBe(2)
    expect(convertUnits(1, 'tablet', 'pcs')).toBe(1)
    expect(convertUnits(4, 'items', 'pcs')).toBe(4)
    expect(convertUnits(3, 'pcs', 'piece')).toBe(3)
    expect(convertUnits(3, 'each', 'pc')).toBe(3)
  })

  it('knows the names for a pack, and that a pack is not a number of pieces', () => {
    expect(convertUnits(2, 'pack', 'pkg')).toBe(2)
    expect(convertUnits(2, 'pkg', 'pcs')).toBeNull()
    expect(convertUnits(2, 'tablets', 'pkg')).toBeNull()
  })

  it('refuses to convert across kinds of unit', () => {
    expect(convertUnits(1, 'kg', 'l')).toBeNull()
    expect(convertUnits(100, 'ml', 'g')).toBeNull()
    expect(convertUnits(1, 'pcs', 'g')).toBeNull()
  })

  it('ignores case, spaces and a trailing dot', () => {
    expect(convertUnits(1, ' KG ', 'g')).toBe(1000)
    expect(convertUnits(1, 'L', 'mL')).toBe(1000)
    expect(convertUnits(2, 'pcs.', 'Tablets')).toBe(2)
    expect(normalizeUnit('Litres')).toBe('l')
  })

  it('treats a missing unit as no unit, equal only to another missing one', () => {
    expect(convertUnits(2, '', '')).toBe(2)
    expect(convertUnits(2, null, undefined)).toBe(2)
    expect(convertUnits(2, '', 'g')).toBeNull()
  })
})

/** A 1 kg bag as the scrapers store it: size in grams, price per gram. */
const MALT_1KG = {
  price: 2.0,
  package_size: '1',
  package_unit: 'kg',
  package_size_value: 1000,
  price_per_unit: 0.002,
}
/** A 500 g bag: gram all the way through. */
const MALT_500G = {
  price: 1.0,
  package_size: '500',
  package_unit: 'g',
  package_size_value: 500,
  price_per_unit: 0.002,
}
/** A 100 g bag of hops. */
const HOPS_100G = {
  price: 5.5,
  package_size: '100',
  package_unit: 'g',
  package_size_value: 100,
  price_per_unit: 0.055,
}

describe('pricePerUnitOf', () => {
  it('reads the stored price of a kg product as per gram', () => {
    expect(pricePerUnitOf(MALT_1KG)).toEqual({ value: 0.002, unit: 'g' })
  })

  it('reads a gram product as per gram', () => {
    expect(pricePerUnitOf(HOPS_100G)).toEqual({ value: 0.055, unit: 'g' })
  })

  it('reads a litre product as per millilitre', () => {
    expect(
      pricePerUnitOf({
        price: 12,
        package_size: '1l',
        package_unit: 'l',
        package_size_value: 1000,
        price_per_unit: 0.012,
      })
    ).toEqual({ value: 0.012, unit: 'ml' })
  })

  it('works the price per unit out from the package when none is stored', () => {
    const { value, unit } = pricePerUnitOf({
      price: 40,
      package_size: '25kg',
      package_unit: 'kg',
      package_size_value: 25000,
    })
    expect(unit).toBe('g')
    expect(value).toBeCloseTo(0.0016, 10)
  })

  it('keeps the package unit when the size was stored as written (added by URL)', () => {
    // `package_size_value` 1 for "1 kg": not normalised, so the price is per kg.
    expect(
      pricePerUnitOf({
        price: 2,
        package_size: '1',
        package_unit: 'kg',
        package_size_value: 1,
      })
    ).toEqual({ value: 2, unit: 'kg' })
  })

  it('has no value without a price, and no unit without a package unit', () => {
    expect(pricePerUnitOf({ price: 1.72 })).toEqual({ value: null, unit: null })
    expect(
      pricePerUnitOf({ package_unit: 'g', package_size_value: 11.5 })
    ).toEqual({ value: null, unit: 'g' })
    expect(
      pricePerUnitOf({ price: 5, package_unit: 'g', package_size_value: 0 })
    ).toEqual({ value: null, unit: 'g' })
  })
})

describe('estimateSupplierCost', () => {
  it('prices kilograms of a malt sold by the kg (was 1000 times too small)', () => {
    expect(estimateSupplierCost(MALT_1KG, 5, 'kg')).toBeCloseTo(10, 10)
  })

  it('prices kilograms of a malt sold in gram bags', () => {
    expect(estimateSupplierCost(MALT_500G, 5, 'kg')).toBeCloseTo(10, 10)
  })

  it('prices grams of hops', () => {
    expect(estimateSupplierCost(HOPS_100G, 50, 'g')).toBeCloseTo(2.75, 10)
  })

  it('prices a kg product whose size was stored as written', () => {
    expect(
      estimateSupplierCost(
        { price: 2, package_size: '1', package_unit: 'kg', package_size_value: 1 },
        5,
        'kg'
      )
    ).toBeCloseTo(10, 10)
  })

  it('prices millilitres of something sold by the litre (was null)', () => {
    const lactic = {
      price: 12,
      package_size: '1l',
      package_unit: 'l',
      package_size_value: 1000,
      price_per_unit: 0.012,
    }
    expect(estimateSupplierCost(lactic, 15, 'ml')).toBeCloseTo(0.18, 10)
    expect(estimateSupplierCost(lactic, 0.5, 'l')).toBeCloseTo(6, 10)
  })

  it('prices tablets of something sold by the piece (was null)', () => {
    const whirlfloc = {
      price: 3,
      package_size: '10pcs',
      package_unit: 'pcs',
      package_size_value: 10,
    }
    expect(estimateSupplierCost(whirlfloc, 2, 'tablets')).toBeCloseTo(0.6, 10)
    expect(estimateSupplierCost(whirlfloc, 1, 'items')).toBeCloseTo(0.3, 10)
  })

  it('gives no estimate when the amount cannot be converted', () => {
    expect(estimateSupplierCost(HOPS_100G, 10, 'ml')).toBeNull()
    expect(estimateSupplierCost(HOPS_100G, 1, 'tsp')).toBeNull()
  })

  it('gives no estimate without a price per unit', () => {
    // Most catalogue rows: a price for the pack, and no pack size.
    expect(estimateSupplierCost({ price: 1.72 }, 100, 'g')).toBeNull()
  })

  it('multiplies straight through when the product names no unit', () => {
    expect(estimateSupplierCost({ price_per_unit: 0.5 }, 4, 'g')).toBe(2)
  })
})

describe('the batch planning page', () => {
  // One file until #66 split it into BatchPlanningPhase.vue, the cards under
  // components/batch/planning/ and its composables; the order dialogs' cost
  // estimate now sits in composables/useSupplierCatalog.ts. Read them as one.
  const root = join(dirname(fileURLToPath(import.meta.url)), '..', '..')
  const planning = join(root, 'components', 'batch', 'planning')
  const source = [
    join(root, 'components', 'batch', 'BatchPlanningPhase.vue'),
    ...readdirSync(planning).map((file) => join(planning, file)),
    join(root, 'composables', 'useSupplierCatalog.ts'),
  ]
    .map((file) => readFileSync(file, 'utf8'))
    .join('\n')

  it('estimates through the shared helper, with no conversion of its own', () => {
    expect(source).toContain('estimateSupplierCost(product, quantity, unit)')
    expect(source).not.toMatch(/function convertUnits\b/)
    expect(source).not.toMatch(/function getEffectivePricePerUnit\b/)
  })
})
