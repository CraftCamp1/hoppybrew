/**
 * The public contract of `composables/packageSuggestion.ts` and
 * `composables/stockCount.ts`, pinned before they were split into folders
 * (#66).
 *
 * Both are pure modules: what they export, and what each export gives back
 * for a broad set of inputs, is all a caller can see. The snapshot was
 * recorded with the original single files in place; the split files must give
 * the same answers to the same questions.
 */
import { describe, expect, it } from 'vitest'

import * as pkg from '@/composables/packageSuggestion'
import type { PackagedProduct, PackageSuggestion, SupplierSuggestion } from '@/composables/packageSuggestion'
import * as sc from '@/composables/stockCount'
import type { StockCountRow } from '@/composables/stockCount'
import type { StockItem } from '@/composables/useInventoryLedger'

// --------------------------------------------------------------------------
// packageSuggestion
// --------------------------------------------------------------------------

const product = (over: Partial<PackagedProduct> & { id: number; name: string }): PackagedProduct => ({
  supplier_id: 1,
  category: 'hop',
  currency: 'EUR',
  ...over,
})

const CATALOG: PackagedProduct[] = [
  // Hop sold in three sizes, sizes only in the names.
  product({ id: 1, name: 'Citra pelety 2025 – 100G', price: 9.5 }),
  product({ id: 2, name: 'Citra pelety 2025 – 500G', price: 38 }),
  product({ id: 3, name: 'Citra pelety 2025 – 1 kg', price: 70 }),
  // Same base name at another supplier: not a variant.
  product({ id: 4, name: 'Citra pelety 2025 – 250G', price: 20, supplier_id: 2 }),
  // Malt with catalogue sizes and a per-unit price.
  product({ id: 10, name: 'Pilsner Malt 25 kg', category: 'fermentable', package_size: '25 kg', package_size_value: 25, package_unit: 'kg', price: 30 }),
  product({ id: 11, name: 'Pilsner Malt 5 kg', category: 'fermentable', package_size: '5 kg', package_size_value: 5, package_unit: 'kg', price: 8 }),
  product({ id: 12, name: 'Pilsner Malt 1 kg', category: 'fermentable', package_size: '1 kg', package_size_value: 1, package_unit: 'kg', price_per_unit: 2.1 }),
  // Duplicate size: the cheaper row wins.
  product({ id: 13, name: 'Pilsner Malt 1KG', category: 'fermentable', price: 1.9 }),
  // No size anywhere.
  product({ id: 20, name: 'Irish Moss', category: 'misc', price: 3 }),
  // A size that does not convert to a weight.
  product({ id: 21, name: 'Lactic acid 100 ml', category: 'misc', price: 4 }),
  // A multipack and a name with two sizes.
  product({ id: 22, name: 'US-05 3 x 11,5g', category: 'yeast', price: 9 }),
  product({ id: 23, name: 'Saaz 100G/0,40€ – 500G', category: 'hop', price: 12 }),
  // Pieces, no price.
  product({ id: 24, name: 'Crown caps 200 ks', category: 'misc' }),
  product({ id: 25, name: 'Crown caps 1000 ks', category: 'misc' }),
]

describe('packageSuggestion: exports', () => {
  it('exports the same names', () => {
    expect(Object.keys(pkg).sort()).toMatchSnapshot()
  })

  it('exports the same constants', () => {
    expect({
      MAX_COMBINATION_STEPS: pkg.MAX_COMBINATION_STEPS,
      HOP_PACKAGE_SIZES: pkg.HOP_PACKAGE_SIZES,
      HOP_FALLBACK_rule: pkg.HOP_FALLBACK.rule,
      FERMENTABLE_FALLBACK_rule: pkg.FERMENTABLE_FALLBACK.rule,
      misc_rule: pkg.miscFallback(3).rule,
    }).toMatchSnapshot()
  })
})

describe('packageSuggestion: names and sizes', () => {
  it('normalizeBaseName', () => {
    const cases: [string | null | undefined, string | null | undefined][] = [
      ['Pilsner Malt 1 kg', null],
      ['Pilsner Malt 500 g', undefined],
      ['BEST SLAD PŠENIČNÝ 1KG', null],
      ['Simcoe pelety 2023 – 100G', null],
      ['Malt š200g', null],
      ['Wheat malt - big bag', 'big bag'],
      ['US-05 3 x 11,5g', null],
      [null, null],
      [undefined, '1 kg'],
      ['  Cascade:   Leaf, 1,5 kg ', '1,5 kg'],
    ]
    expect(cases.map(([n, s]) => [n, s, pkg.normalizeBaseName(n, s)])).toMatchSnapshot()
  })

  it('sizeFromName', () => {
    const names = [
      'Simcoe pelety 2023 – 100G',
      '100G/0,40€ – 500G',
      '3 x 100g',
      'Lager 1 kg / 1000 g',
      'Kvasnice 11,5 g',
      'Caps 200 ks',
      'Juice 75 cl',
      'Thing 0 g',
      'Plain name',
      null,
      'Acid 1 l',
      'Yeast 10 pcs',
      'Yeast 2 pieces',
      'Lot 5 szt',
      'Box 12 ct',
      'Tiny 500 mg',
    ]
    expect(names.map((n) => [n, pkg.sizeFromName(n)])).toMatchSnapshot()
  })

  it('sizeVariantsOf', () => {
    const ids = (list: PackagedProduct[]) => list.map((p) => p.id)
    expect(
      [1, 4, 10, 13, 20, 24].map((id) => {
        const p = CATALOG.find((c) => c.id === id) as PackagedProduct
        return [id, ids(pkg.sizeVariantsOf(p, CATALOG))]
      })
    ).toMatchSnapshot()
    // A product that is not in the catalogue is listed first.
    const outside = product({ id: 99, name: 'Citra pelety 2025 – 50G' })
    expect(ids(pkg.sizeVariantsOf(outside, CATALOG))).toMatchSnapshot()
  })

  it('packageSizeOf and packagePrice', () => {
    const units = ['g', 'kg', 'ml', 'l', 'pcs', 'tsp']
    expect(
      CATALOG.map((p) => [
        p.id,
        units.map((u) => {
          const size = pkg.packageSizeOf(p, u)
          return [u, size, size ? pkg.packagePrice(p, size.size, u) : pkg.packagePrice(p, 1, u)]
        }),
      ])
    ).toMatchSnapshot()
  })
})

describe('packageSuggestion: cheapestCombination', () => {
  it('finds the same combinations', () => {
    const optionSets: pkg.PackageOption[][] = [
      [],
      [{ size: 0, cost: 1 }],
      [{ size: 100, cost: 9.5 }, { size: 500, cost: 38 }, { size: 1000, cost: 70 }],
      [{ size: 100, cost: null }, { size: 500, cost: null }],
      [{ size: 1, cost: 2 }, { size: 5, cost: 8 }, { size: 25, cost: 30 }],
      [{ size: 1, cost: 1 }, { size: 1, cost: 1 }, { size: 3, cost: 3 }],
      [{ size: 0.5, cost: null }, { size: 2, cost: 4 }],
      [{ size: 7, cost: 7.004 }, { size: 3, cost: 3.001 }],
      [{ size: -1, cost: 1 }, { size: Number.NaN, cost: 1 }, { size: 2, cost: -1 }],
    ]
    const needs = [-1, 0, 1e-12, 0.3, 1, 2.5, 7, 99, 260, 1234]
    expect(optionSets.map((options) => needs.map((need) => pkg.cheapestCombination(options, need)))).toMatchSnapshot()
  })

  it('keeps the best found when the step limit runs out', () => {
    const options = [{ size: 3, cost: 3 }, { size: 5, cost: 4.9 }, { size: 7, cost: 6.8 }]
    expect([1, 5, 50, 1000].map((steps) => pkg.cheapestCombination(options, 101, steps))).toMatchSnapshot()
  })
})

describe('packageSuggestion: suggestions and how they read', () => {
  const byId = (id: number | null) => (id == null ? null : (CATALOG.find((p) => p.id === id) as PackagedProduct))
  const cases: [number | null, number, string, pkg.FallbackRule][] = [
    [1, 0, 'g', pkg.HOP_FALLBACK],
    [1, -5, 'g', pkg.HOP_FALLBACK],
    [1, 80, 'g', pkg.HOP_FALLBACK],
    [1, 650, 'g', pkg.HOP_FALLBACK],
    [2, 1.6, 'kg', pkg.HOP_FALLBACK],
    [null, 120, 'g', pkg.HOP_FALLBACK],
    [null, 1300, 'g', pkg.HOP_FALLBACK],
    [10, 31, 'kg', pkg.FERMENTABLE_FALLBACK],
    [12, 3.2, 'kg', pkg.FERMENTABLE_FALLBACK],
    [11, 4500, 'g', pkg.FERMENTABLE_FALLBACK],
    [20, 0.3, 'kg', pkg.FERMENTABLE_FALLBACK],
    [21, 2, 'tsp', pkg.miscFallback(2)],
    [21, 250, 'ml', pkg.miscFallback(250)],
    [22, 20, 'g', pkg.miscFallback(20)],
    [23, 300, 'g', pkg.HOP_FALLBACK],
    [24, 450, 'pcs', pkg.miscFallback(0)],
    [null, 0, 'pcs', pkg.miscFallback(0)],
  ]

  it('suggestPackages, describeSource, describePackages, singlePackagePrice, isSuggestedAmount', () => {
    const out = cases.map(([id, shortfall, unit, fallback]) => {
      const suggestion: PackageSuggestion = pkg.suggestPackages({
        product: byId(id),
        catalog: CATALOG,
        shortfall,
        unit,
        fallback,
      })
      const amounts = [0, 50, 100, 500, 1, 5, 25, suggestion.kind === 'covered' ? 0 : suggestion.total]
      return {
        input: [id, shortfall, unit],
        suggestion,
        source: pkg.describeSource(suggestion),
        packages: suggestion.kind === 'supplier' ? pkg.describePackages(suggestion as SupplierSuggestion) : null,
        single: amounts.map((a) => pkg.singlePackagePrice(suggestion, a)),
        suggested: amounts.map((a) => pkg.isSuggestedAmount(suggestion, a)),
      }
    })
    expect(out).toMatchSnapshot()
    expect(pkg.singlePackagePrice(null, 1)).toBeNull()
    expect(pkg.isSuggestedAmount(null, 1)).toBe(false)
  })

  it('the fallback amounts', () => {
    const shortfalls = [-1, 0, 0.1, 0.5, 0.51, 49, 50, 51, 999, 1000, 1001, 2500]
    expect({
      hop: shortfalls.map((s) => pkg.HOP_FALLBACK.amount(s)),
      fermentable: shortfalls.map((s) => pkg.FERMENTABLE_FALLBACK.amount(s)),
      misc0: shortfalls.map((s) => pkg.miscFallback(0).amount(s)),
      misc7: shortfalls.map((s) => pkg.miscFallback(7).amount(s)),
    }).toMatchSnapshot()
  })

  it('formatPackageAmount', () => {
    const pairs: [number, string][] = [
      [500, 'g'], [1000, 'g'], [1500, 'g'], [0.25, 'kg'], [1, 'kg'], [1.23456, 'kg'],
      [250, 'ml'], [1000, 'ml'], [2, 'l'], [0.5, 'l'], [2, 'pcs'], [3, ''], [1, 'tsp'],
      [100, 'G'], [2, 'KG'], [0.1 + 0.2, 'g'],
    ]
    expect(pairs.map(([a, u]) => [a, u, pkg.formatPackageAmount(a, u)])).toMatchSnapshot()
  })
})

// --------------------------------------------------------------------------
// stockCount
// --------------------------------------------------------------------------

const item = (over: Partial<StockItem> & { id: number }): StockItem => ({
  name: `Item ${over.id}`,
  category: 'other',
  default_unit: 'kg',
  is_active: true,
  created_at: '',
  updated_at: '',
  ...over,
})

const ITEMS: StockItem[] = [
  item({ id: 1, name: 'Pilsner Malt', category: 'fermentable', subcategory: 'base', storage_location: 'Shelf A', current_stock: 59.400000000000006 }),
  item({ id: 2, name: 'Žatec Saaz', category: 'hop', default_unit: 'g', current_stock: 250 }),
  item({ id: 3, name: 'US-05', category: 'yeast', default_unit: 'pkg', current_stock: 3 }),
  item({ id: 4, name: 'Irish Moss', category: 'misc', default_unit: 'g', current_stock: -2 }),
  item({ id: 5, name: 'carapils', category: 'fermentable', current_stock: 0 }),
  item({ id: 6, name: 'Bottles', category: 'packaging', default_unit: 'pcs', current_stock: 48 }),
  item({ id: 7, name: '', category: '', default_unit: '', current_stock: undefined }),
  item({ id: 8, name: 'Cascade', category: 'hop', default_unit: 'g', storage_location: 'Freezer', current_stock: 100.5 }),
  item({ id: 9, name: 'Caps', category: 'consumable', default_unit: 'pcs', current_stock: 1e-9 }),
]

const ENTRIES: sc.StockCountEntries = {
  '1': '59,4',
  '2': '300',
  '3': 'abc',
  '4': '0',
  '6': ' 4 8 ',
  '8': '-1',
  '9': '1.000.000',
}

/** A storage that remembers, and one that throws on everything. */
const memoryStorage = () => {
  const store = new Map<string, string>()
  return {
    store,
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => {
      store.set(k, v)
    },
    removeItem: (k: string) => {
      store.delete(k)
    },
  }
}
const brokenStorage = {
  getItem: () => {
    throw new Error('off')
  },
  setItem: () => {
    throw new Error('full')
  },
  removeItem: () => {
    throw new Error('off')
  },
}

const NOW = new Date('2026-12-12T12:00:00Z')

describe('stockCount: exports', () => {
  it('exports the same names', () => {
    expect(Object.keys(sc).sort()).toMatchSnapshot()
  })

  it('exports the same constants', () => {
    expect({
      STOCK_COUNT_DECIMALS: sc.STOCK_COUNT_DECIMALS,
      STOCK_COUNT_MAX: sc.STOCK_COUNT_MAX,
      STOCK_COUNT_CATEGORIES: sc.STOCK_COUNT_CATEGORIES,
      STOCK_COUNT_DRAFT_KEY: sc.STOCK_COUNT_DRAFT_KEY,
    }).toMatchSnapshot()
  })
})

describe('stockCount: numbers', () => {
  it('parse, format, differences, same-as-app', () => {
    const raws: (string | number | null | undefined)[] = [
      null, undefined, '', ' ', '12', '1.5', '1,5', '1,200', '1.200,5', '1..2', '.5', ',5', '5.',
      '-1', '−1', 'abc', '1e3', '1 200', '1 200', '1000000000', '1000000001', 7, 0.1 + 0.2,
      '0.0000001', 'Infinity',
    ]
    expect(raws.map((r) => [r, sc.parseCountInput(r)])).toMatchSnapshot()
    const values = [null, undefined, Number.NaN, Number.POSITIVE_INFINITY, 0, -0, 12, 1.2000000000000002, 59.400000000000006, -3.5]
    expect(values.map((v) => [String(v), sc.formatCountNumber(v), sc.sameAsAppInput(v)])).toMatchSnapshot()
    const diffs: [number, number][] = [[1, 1], [59.4, 59.400000000000006], [2, 0.5], [0.5, 2], [0, 0.0000001]]
    expect(diffs.map(([c, o]) => {
      const d = sc.countDifference(c, o)
      return [c, o, d, sc.formatCountDifference(d)]
    })).toMatchSnapshot()
  })
})

describe('stockCount: rows, progress, filters and groups', () => {
  const rows = (): StockCountRow[] => sc.buildStockCountRows(ITEMS, ENTRIES)

  it('builds the same rows', () => {
    expect(rows()).toMatchSnapshot()
    expect(sc.buildStockCountRow(ITEMS[0], undefined)).toMatchSnapshot()
  })

  it('counts and labels progress the same', () => {
    const all = rows()
    const progress = sc.stockCountProgress(all)
    expect({
      counted: all.filter(sc.isCountedRow).map((r) => r.id),
      changed: sc.changedStockCountRows(all).map((r) => r.id),
      progress,
      label: sc.stockCountProgressLabel(progress),
      empty: sc.stockCountProgress([]),
    }).toMatchSnapshot()
  })

  it('filters and groups the same', () => {
    const all = rows()
    const filters: sc.StockCountFilter[] = [
      {},
      { search: 'zatec' },
      { search: 'shelf malt' },
      { search: 'HOPS' },
      { category: 'hop' },
      { category: 'all', onlyUncounted: true },
      { onlyUncounted: true, keepIds: [1, 2] },
      { search: '  ', category: '' },
      { search: 'nothing-like-this' },
    ]
    expect(filters.map((f) => [f, sc.filterStockCountRows(all, f).map((r) => r.id)])).toMatchSnapshot()
    expect(sc.groupStockCountRows(all).map((g) => [g.category, g.label, g.rows.map((r) => r.id)])).toMatchSnapshot()
    expect(sc.stockCountCategoryOptions(all)).toMatchSnapshot()
    expect(['fermentable', 'hop', 'packaging', '', 'x'].map((c) => sc.stockCountCategoryLabel(c))).toMatchSnapshot()
  })
})

describe('stockCount: the request', () => {
  it('builds the same body', () => {
    const all = sc.buildStockCountRows(ITEMS, ENTRIES)
    const options = [
      undefined,
      {},
      { countDate: '2026-12-12', note: '  shelf count  ' },
      { countDate: '12/12/2026', note: '   ' },
      { countDate: '2026-12-1' },
    ]
    expect(options.map((o) => sc.buildStockCountPayload(all, o))).toMatchSnapshot()
  })

  it('localDateInput', () => {
    const values = [null, undefined, '', 'not a date', '2026-12-12T23:30:00Z', new Date(2026, 0, 5, 1, 2), new Date(Number.NaN)]
    expect(values.map((v) => sc.localDateInput(v))).toMatchSnapshot()
  })
})

describe('stockCount: the draft', () => {
  it('parses stored drafts the same', () => {
    const stored = [
      null,
      undefined,
      '',
      'not json',
      '[]',
      '"string"',
      '{}',
      JSON.stringify({ version: 2, entries: { 1: '2' } }),
      JSON.stringify({ version: 1, entries: {} }),
      JSON.stringify({ version: 1, entries: [1, 2] }),
      JSON.stringify({ version: 1, entries: { 1: '2', x: '3', 4: '', 5: 7, 6: 'y'.repeat(60) } }),
      JSON.stringify({ version: 1, startedAt: '2026-12-01T08:00:00Z', updatedAt: 'nope', entries: { 3: '1' }, note: '  n  ' }),
      JSON.stringify({ version: 1, entries: { 3: '1' }, note: 'z'.repeat(600) }),
      JSON.stringify({ version: 1, entries: { 3: '1' }, note: '   ' }),
    ]
    expect(stored.map((s) => sc.parseStockCountDraft(s, NOW))).toMatchSnapshot()
  })

  it('saves, loads, clears and reconciles the same', () => {
    const storage = memoryStorage()
    const steps: unknown[] = []
    steps.push(sc.loadStockCountDraft(storage, NOW))
    steps.push(sc.saveStockCountDraft(storage, { entries: { 1: '2', 2: ' ' }, note: ' hello ' }, NOW))
    steps.push([...storage.store.entries()])
    steps.push(sc.loadStockCountDraft(storage, NOW))
    steps.push(
      sc.saveStockCountDraft(storage, { entries: { 1: '3' }, startedAt: '2026-12-10T10:00:00Z', note: 'n'.repeat(700) }, new Date('2026-12-12T13:00:00Z'))
    )
    steps.push([...storage.store.entries()])
    steps.push(sc.saveStockCountDraft(storage, { entries: { a: '1' } }, NOW))
    steps.push([...storage.store.entries()])
    steps.push(sc.saveStockCountDraft(storage, { entries: { 1: '1' } }, NOW))
    sc.clearStockCountDraft(storage)
    steps.push([...storage.store.entries()])
    steps.push(sc.saveStockCountDraft(null, { entries: { 1: '1' } }, NOW))
    steps.push(sc.saveStockCountDraft(undefined, { entries: { 1: '1' } }, NOW))
    steps.push(sc.saveStockCountDraft(brokenStorage, { entries: { 1: '1' } }, NOW))
    steps.push(sc.saveStockCountDraft(brokenStorage, { entries: {} }, NOW))
    steps.push(sc.loadStockCountDraft(brokenStorage, NOW))
    steps.push(sc.loadStockCountDraft(null, NOW))
    expect(() => sc.clearStockCountDraft(brokenStorage)).not.toThrow()
    expect(() => sc.clearStockCountDraft(null)).not.toThrow()
    steps.push(sc.reconcileStockCountEntries({ 1: '2', 2: '3', 99: '4', x: '5', 3: '' }, ITEMS))
    steps.push(sc.reconcileStockCountEntries({}, []))
    expect(steps).toMatchSnapshot()
  })
})
