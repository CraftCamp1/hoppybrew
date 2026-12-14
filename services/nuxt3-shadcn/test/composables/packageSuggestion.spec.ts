/**
 * Order suggestions in the packages the supplier sells (#39).
 *
 * The batch planning order dialogs suggested a fixed hop size or the
 * shortfall rounded up to 0.5 kg. They now find the picked product's size
 * variants (same supplier, category and base name, by the rule of
 * services/backend/modules/product_variants.py) and the cheapest set of them
 * that covers the shortfall; the fixed rule is the labelled fallback.
 *
 * The catalogue rows below are copied from the live database (Maroma, the
 * supplier whose sizes are separate rows), ids included.
 */
import { describe, expect, it } from 'vitest'
import {
  FERMENTABLE_FALLBACK,
  HOP_FALLBACK,
  cheapestCombination,
  describePackages,
  describeSource,
  normalizeBaseName,
  packageSizeOf,
  sizeFromName,
  sizeVariantsOf,
  suggestPackages,
  type PackagedProduct,
  type SupplierSuggestion,
} from '@/composables/packageSuggestion'
import { orderEstimate, packagesNote } from '@/composables/useBatchIngredientOrders'

const row = (p: Partial<PackagedProduct> & { id: number; name: string }): PackagedProduct => ({
  supplier_id: 2,
  category: 'fermentable',
  currency: 'EUR',
  package_size: null,
  package_unit: null,
  package_size_value: null,
  price_per_unit: null,
  ...p,
})

// Live rows: 155 has its size in the catalogue (stored as 1000 g), 156 only
// in its name.
const DEXTRIN_1KG = row({
  id: 155,
  name: 'Crisp Dextrin Malt – Dextrínový slad – 1kg',
  package_size: '1',
  package_unit: 'kg',
  package_size_value: 1000,
  price: 2.4,
  price_per_unit: 0.0024,
})
const DEXTRIN_500G = row({ id: 156, name: 'Crisp Dextrin Malt – Dextrínový slad – 500G', price: 1.5 })
const WHEAT_1KG = row({
  id: 147,
  name: 'BEST SLAD PŠENIČNÝ 1KG',
  package_size: '1',
  package_unit: 'kg',
  package_size_value: 1000,
  price: 1.7,
  price_per_unit: 0.0017,
})
const WHEAT_500G = row({
  id: 148,
  name: 'BEST SLAD PŠENIČNÝ 500G',
  package_size: '500',
  package_unit: 'g',
  package_size_value: 500,
  price: 1.0,
  price_per_unit: 0.002,
})
// Supplier 1 sells by the piece with no size anywhere.
const PLAIN_MALT = row({ id: 33, supplier_id: 1, name: 'SLAD PALE ALE', price: 1.54 })
const SIMCOE = [
  row({ id: 124, category: 'hop', name: 'Simcoe pelety 2023 – 50G', price: 5.4 }),
  row({ id: 122, category: 'hop', name: 'Simcoe pelety 2023 – 100G', price: 7.9 }),
  row({ id: 123, category: 'hop', name: 'Simcoe pelety 2023 – 200G', price: 11.5 }),
]
const CATALOG = [DEXTRIN_1KG, DEXTRIN_500G, WHEAT_1KG, WHEAT_500G, PLAIN_MALT, ...SIMCOE]

describe('size variants', () => {
  it('strips the size from the name like the backend does', () => {
    expect(normalizeBaseName('BEST SLAD PŠENIČNÝ 1KG', '1')).toBe('best slad pšeničný')
    expect(normalizeBaseName('BEST SLAD PŠENIČNÝ 500G', '500')).toBe('best slad pšeničný')
    expect(normalizeBaseName('Styrian Wolf 2021- 100G', '100')).toBe('styrian wolf 2021')
    expect(normalizeBaseName('Pilsner Malt 1 kg', '1 kg')).toBe('pilsner malt')
    expect(normalizeBaseName('Irish Moss')).toBe('irish moss')
  })

  it('groups the same supplier, category and base name only', () => {
    expect(sizeVariantsOf(DEXTRIN_500G, CATALOG).map((p) => p.id)).toEqual([155, 156])
    expect(sizeVariantsOf(WHEAT_1KG, CATALOG).map((p) => p.id)).toEqual([147, 148])
    const otherSupplier = { ...WHEAT_500G, id: 999, supplier_id: 1 }
    expect(sizeVariantsOf(WHEAT_1KG, [...CATALOG, otherSupplier]).map((p) => p.id)).toEqual([147, 148])
  })
})

describe('package size of one product', () => {
  it('reads the catalogue size in the order unit (scraped 1 kg is stored as 1000 g)', () => {
    expect(packageSizeOf(DEXTRIN_1KG, 'kg')).toEqual({ size: 1, source: 'catalog' })
    expect(packageSizeOf(DEXTRIN_1KG, 'g')).toEqual({ size: 1000, source: 'catalog' })
  })

  it('reads a size added by URL as written (1 kg stored as 1)', () => {
    const byUrl = row({ id: 1, name: 'Malt', package_size: '1 kg', package_unit: 'kg', package_size_value: 1 })
    expect(packageSizeOf(byUrl, 'g')).toEqual({ size: 1000, source: 'catalog' })
  })

  it('falls back to the size in the name', () => {
    expect(packageSizeOf(DEXTRIN_500G, 'kg')).toEqual({ size: 0.5, source: 'name' })
    expect(packageSizeOf(SIMCOE[0], 'g')).toEqual({ size: 50, source: 'name' })
  })

  it('reads no size from a multipack or a name with two sizes', () => {
    expect(sizeFromName('Citra, Mosaic, Idaho 7 pelety 3 x 100g')).toBeNull()
    expect(sizeFromName('RYŽOVÉ PLUCHY – ŠUPKY 100G/0,40€ – 500G')).toBeNull()
    expect(sizeFromName('Cascade pelety 2021 – 200G – Výhodná Ponuka')).toEqual({ value: 200, unit: 'g' })
  })

  it('has no size when there is none, or it does not convert', () => {
    expect(packageSizeOf(PLAIN_MALT, 'kg')).toBeNull()
    expect(packageSizeOf(WHEAT_1KG, 'tsp')).toBeNull()
  })
})

describe('the cheapest combination', () => {
  it('needs no packages when nothing is short', () => {
    expect(cheapestCombination([{ size: 1, cost: 2 }], 0)).toEqual({
      counts: [0],
      total: 0,
      cost: 0,
      packages: 0,
    })
    expect(cheapestCombination([{ size: 1, cost: 2 }], -0.3)?.packages).toBe(0)
  })

  it('takes one package that fits exactly', () => {
    const got = cheapestCombination(
      [
        { size: 1, cost: 1.7 },
        { size: 0.5, cost: 1.0 },
      ],
      1
    )
    expect(got).toMatchObject({ counts: [1, 0], total: 1, packages: 1 })
    expect(got?.cost).toBeCloseTo(1.7)
  })

  it('mixes two sizes when that is cheapest', () => {
    // 1.2 kg: 1 kg + 500 g = 3.90 beats 3 x 500 g = 4.50 and 2 x 1 kg = 4.80.
    const got = cheapestCombination(
      [
        { size: 1, cost: 2.4 },
        { size: 0.5, cost: 1.5 },
      ],
      1.2
    )
    expect(got).toMatchObject({ counts: [1, 1], packages: 2 })
    expect(got?.total).toBeCloseTo(1.5)
    expect(got?.cost).toBeCloseTo(3.9)
  })

  it('prefers fewer packages on a tie in cost', () => {
    // 200 g: 1 x 200 g and 2 x 100 g both cost 8.00.
    const got = cheapestCombination(
      [
        { size: 100, cost: 4 },
        { size: 200, cost: 8 },
      ],
      200
    )
    expect(got).toMatchObject({ counts: [0, 1], packages: 1, cost: 8 })
  })

  it('may overshoot with a big package that is cheaper than small ones', () => {
    // 230 g of Simcoe: 200 g + 50 g = 16.90 (2 x 200 g would be 23.00).
    const got = cheapestCombination(
      [
        { size: 50, cost: 5.4 },
        { size: 100, cost: 7.9 },
        { size: 200, cost: 11.5 },
      ],
      230
    )
    expect(got).toMatchObject({ counts: [1, 0, 1], total: 250, packages: 2 })
    expect(got?.cost).toBeCloseTo(16.9)
  })

  it('uses the fewest packages when no size has a price', () => {
    const got = cheapestCombination(
      [
        { size: 500, cost: null },
        { size: 1000, cost: null },
      ],
      1200
    )
    expect(got).toMatchObject({ counts: [1, 1], total: 1500, packages: 2, cost: null })
  })

  it('has no combination without a usable size', () => {
    expect(cheapestCombination([], 1)).toBeNull()
    expect(cheapestCombination([{ size: 0, cost: 1 }], 1)).toBeNull()
  })

  it('stays bounded on a large order of small packages', () => {
    const got = cheapestCombination(
      [
        { size: 0.5, cost: 1 },
        { size: 1, cost: 1.7 },
        { size: 5, cost: 7.5 },
        { size: 25, cost: 30 },
      ],
      137.3
    )
    expect(got).not.toBeNull()
    expect(got!.total).toBeGreaterThanOrEqual(137.3)
    // 5 x 25 kg + 2 x 5 kg + 3 x 1 kg ... at most a few euros off the optimum.
    expect(got!.cost).toBeLessThan(170)
  })
})

describe('the suggestion', () => {
  it('suggests the supplier sizes, with cost and source', () => {
    const s = suggestPackages({
      product: DEXTRIN_1KG,
      catalog: CATALOG,
      shortfall: 1.2,
      unit: 'kg',
      fallback: FERMENTABLE_FALLBACK,
    }) as SupplierSuggestion
    expect(s.kind).toBe('supplier')
    expect(describePackages(s)).toBe('1 × 1 kg + 1 × 500 g')
    expect(s.total).toBeCloseTo(1.5)
    expect(s.cost).toBeCloseTo(3.9)
    expect(s.sizeSource).toBe('mixed')
    expect(describeSource(s)).toBe(
      "From the supplier's package sizes (some read from the product names): 500 g, 1 kg"
    )
  })

  it('takes the cheaper variant even when the other one was picked', () => {
    const s = suggestPackages({
      product: WHEAT_500G,
      catalog: CATALOG,
      shortfall: 1,
      unit: 'kg',
      fallback: FERMENTABLE_FALLBACK,
    }) as SupplierSuggestion
    expect(s.lines).toEqual([
      { productId: 147, name: 'BEST SLAD PŠENIČNÝ 1KG', size: 1, count: 1, price: 1.7, sizeSource: 'catalog' },
    ])
    expect(s.sizeSource).toBe('catalog')
  })

  it('works in grams for hops', () => {
    const s = suggestPackages({
      product: SIMCOE[1],
      catalog: CATALOG,
      shortfall: 230,
      unit: 'g',
      fallback: HOP_FALLBACK,
    }) as SupplierSuggestion
    expect(describePackages(s)).toBe('1 × 200 g + 1 × 50 g')
    expect(s.cost).toBeCloseTo(16.9)
    expect(s.sizes).toEqual([50, 100, 200])
    expect(s.prices).toEqual([5.4, 7.9, 11.5])
  })

  it('falls back, labelled, when the product has no size data', () => {
    const s = suggestPackages({
      product: PLAIN_MALT,
      catalog: CATALOG,
      shortfall: 1.2,
      unit: 'kg',
      fallback: FERMENTABLE_FALLBACK,
    })
    expect(s).toMatchObject({ kind: 'fallback', total: 1.5 })
    expect(describeSource(s)).toBe(
      'Fallback: rounded up to 0.5 kg — the supplier lists no package size for SLAD PALE ALE'
    )
  })

  it('falls back to the standard hop sizes without a product', () => {
    const s = suggestPackages({ product: null, catalog: CATALOG, shortfall: 120, unit: 'g', fallback: HOP_FALLBACK })
    expect(s).toMatchObject({ kind: 'fallback', total: 250, reason: 'no supplier product picked' })
    // Past the largest standard size the fallback still covers the shortfall.
    expect(HOP_FALLBACK.amount(1500)).toBe(2000)
    expect(HOP_FALLBACK.amount(0)).toBe(50)
  })

  it('suggests nothing when stock covers the batch', () => {
    const s = suggestPackages({
      product: DEXTRIN_1KG,
      catalog: CATALOG,
      shortfall: 0,
      unit: 'kg',
      fallback: FERMENTABLE_FALLBACK,
    })
    expect(s).toEqual({ kind: 'covered', shortfall: 0, unit: 'kg' })
  })
})

describe('the estimate and the shopping-list note', () => {
  const suggestion = suggestPackages({
    product: DEXTRIN_1KG,
    catalog: CATALOG,
    shortfall: 1.2,
    unit: 'kg',
    fallback: FERMENTABLE_FALLBACK,
  })

  it('costs the suggested packages when the amount is theirs', () => {
    expect(orderEstimate(DEXTRIN_1KG, suggestion, 1.5, 'kg')?.amount).toBeCloseTo(3.9)
    expect(packagesNote(suggestion, 1.5)).toBe(
      ' Packages: 1 × 1 kg + 1 × 500 g (supplier sizes, some from product names).'
    )
  })

  it('costs one package when the amount is one of its sizes', () => {
    expect(orderEstimate(DEXTRIN_1KG, suggestion, 0.5, 'kg')?.amount).toBeCloseTo(1.5)
    expect(orderEstimate(DEXTRIN_1KG, suggestion, 1, 'kg')?.amount).toBeCloseTo(2.4)
  })

  it('costs per unit once the amount is typed over', () => {
    expect(orderEstimate(DEXTRIN_1KG, suggestion, 2, 'kg')?.amount).toBeCloseTo(4.8)
    expect(packagesNote(suggestion, 2)).toBe('')
  })
})
