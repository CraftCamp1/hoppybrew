/**
 * The order dialogs' supplier matches are ranked, and the first one -- the
 * one pre-selected -- says why (#39).
 *
 * `searchSupplierProducts` used to filter the catalogue and keep its order
 * (newest first), so the pre-selected product was whichever was scraped last.
 * The order is now: exact name, every word in the name, alias, manufacturer;
 * then in stock; then the lowest price per g/ml/piece.
 */
import { describe, expect, it } from 'vitest'
import {
  rankSupplierMatches,
  unitPriceOf,
  useSupplierCatalog,
  type SupplierProductLite,
} from '@/composables/useSupplierCatalog'

const product = (p: Partial<SupplierProductLite> & { id: number; name: string }): SupplierProductLite => ({
  supplier_id: 1,
  category: 'fermentable',
  currency: 'EUR',
  in_stock: true,
  price: null,
  package_size_value: null,
  ...p,
})

const ids = (list: { id: number }[]) => list.map((p) => p.id)

describe('ranking supplier matches', () => {
  it('puts an exact name before a name that contains the words', () => {
    const got = rankSupplierMatches(
      [
        product({ id: 1, name: 'Munich Light Malt 1kg', price: 1 }),
        product({ id: 2, name: 'Munich Malt 1kg', price: 3 }),
      ],
      'Munich Malt',
      'malt'
    )
    expect(ids(got)).toEqual([2, 1])
    expect(got[0].match.kind).toBe('exact-name')
    expect(got[1].match.kind).toBe('name')
  })

  it('then an alias, then the manufacturer', () => {
    const got = rankSupplierMatches(
      [
        product({ id: 1, name: 'Bavarian Malt', manufacturer: 'Munich Maltings', price: 1 }),
        product({ id: 2, name: 'Mníchovský slad', product_data: { aliases: ['Munich'] }, price: 2 }),
        product({ id: 3, name: 'Best Munich', price: 3 }),
      ],
      'Munich',
      'malt'
    )
    expect(ids(got)).toEqual([3, 2, 1])
    expect(got.map((m) => m.match.kind)).toEqual(['name', 'alias', 'manufacturer'])
  })

  it('then in stock before out of stock', () => {
    const got = rankSupplierMatches(
      [
        product({ id: 1, name: 'Cascade 100G', category: 'hop', price: 2, in_stock: false }),
        product({ id: 2, name: 'Cascade 100G', category: 'hop', price: 5, in_stock: true }),
      ],
      'Cascade',
      'hop'
    )
    expect(ids(got)).toEqual([2, 1])
  })

  it('then the lowest unit price, unknown prices last', () => {
    const got = rankSupplierMatches(
      [
        product({ id: 1, name: 'Simcoe Pelety', category: 'hop', price: 3.2 }),
        product({ id: 2, name: 'Simcoe pelety 2023 – 100G', category: 'hop', price: 7.9 }),
        product({ id: 3, name: 'Simcoe pelety 2023 – 200G', category: 'hop', price: 11.5 }),
      ],
      'Simcoe',
      'hop'
    )
    expect(ids(got)).toEqual([3, 2, 1])
    expect(got[0].match.unitPrice).toBeCloseTo(0.0575)
    expect(got[2].match.unitPrice).toBeNull()
  })

  it('keeps the catalogue order on a full tie, and other categories out', () => {
    const got = rankSupplierMatches(
      [
        product({ id: 1, name: 'Pale Ale' }),
        product({ id: 2, name: 'Pale Ale', category: 'hop' }),
        product({ id: 3, name: 'Pale Ale' }),
      ],
      'Pale Ale',
      'malt'
    )
    expect(ids(got)).toEqual([1, 3])
  })

  it('gives the first match a one-line reason', () => {
    const [first] = rankSupplierMatches(
      [
        product({
          id: 155,
          name: 'Crisp Dextrin Malt – Dextrínový slad – 1kg',
          package_size: '1',
          package_unit: 'kg',
          package_size_value: 1000,
          price: 2.4,
          price_per_unit: 0.0024,
        }),
      ],
      'Dextrin',
      'malt'
    )
    expect(first.match.reason).toBe('name contains "Dextrin", in stock, €2.40/kg')
  })

  it('reads the unit price from the catalogue size or the name', () => {
    expect(
      unitPriceOf(product({ id: 1, name: 'X', package_unit: 'kg', package_size: '1', package_size_value: 1000, price: 2 }))
    ).toEqual({ value: 0.002, unit: 'g' })
    expect(unitPriceOf(product({ id: 1, name: 'X 500G', price: 1 }))).toEqual({ value: 0.002, unit: 'g' })
    expect(unitPriceOf(product({ id: 1, name: 'X', price: 1 }))).toBeNull()
  })
})

describe('useSupplierCatalog().searchSupplierProducts', () => {
  it('returns the ranked matches', () => {
    const catalog = useSupplierCatalog((path) => path)
    catalog.supplierCatalogProducts.value = [
      product({ id: 1, name: 'Munich Light 1kg', price: 1 }),
      product({ id: 2, name: 'Munich', price: 2 }),
    ]
    expect(ids(catalog.searchSupplierProducts('Munich', 'malt'))).toEqual([2, 1])
  })
})
