import { describe, expect, it } from 'vitest'

import type { StockItem } from '@/composables/useInventoryLedger'
import {
  STOCK_COUNT_DRAFT_KEY,
  buildStockCountPayload,
  buildStockCountRow,
  buildStockCountRows,
  changedStockCountRows,
  clearStockCountDraft,
  countDifference,
  filterStockCountRows,
  formatCountDifference,
  formatCountNumber,
  groupStockCountRows,
  loadStockCountDraft,
  localDateInput,
  parseCountInput,
  parseStockCountDraft,
  reconcileStockCountEntries,
  sameAsAppInput,
  saveStockCountDraft,
  stockCountCategoryLabel,
  stockCountCategoryOptions,
  stockCountProgress,
  stockCountProgressLabel,
} from '@/composables/stockCount'

// Spelled by code point so the source stays plain ASCII.
const MINUS = String.fromCharCode(0x2212)
const NBSP = String.fromCharCode(0xa0)
const Z_CARON = String.fromCharCode(0x17d)

const item = (id: number, overrides: Partial<StockItem> = {}): StockItem => ({
  id,
  name: `Item ${id}`,
  category: 'fermentable',
  default_unit: 'kg',
  is_active: true,
  created_at: '2026-01-01T00:00:00',
  updated_at: '2026-01-01T00:00:00',
  current_stock: 0,
  ...overrides,
})

/** A Storage that behaves like the browser's, backed by a Map. */
const memoryStorage = () => {
  const data = new Map<string, string>()
  return {
    data,
    getItem: (key: string) => (data.has(key) ? (data.get(key) as string) : null),
    setItem: (key: string, value: string) => {
      data.set(key, String(value))
    },
    removeItem: (key: string) => {
      data.delete(key)
    },
  }
}

/** A Storage that refuses everything, as private browsing can. */
const brokenStorage = () => ({
  getItem: () => {
    throw new Error('SecurityError')
  },
  setItem: () => {
    throw new Error('QuotaExceededError')
  },
  removeItem: () => {
    throw new Error('SecurityError')
  },
})

describe('parseCountInput', () => {
  it('reads a plain number', () => {
    expect(parseCountInput('12')).toEqual({ state: 'valid', value: 12 })
    expect(parseCountInput('1.5')).toEqual({ state: 'valid', value: 1.5 })
    expect(parseCountInput('0')).toEqual({ state: 'valid', value: 0 })
    expect(parseCountInput(3)).toEqual({ state: 'valid', value: 3 })
  })

  it('takes a comma as the decimal separator', () => {
    expect(parseCountInput('1,5')).toEqual({ state: 'valid', value: 1.5 })
    expect(parseCountInput('0,25')).toEqual({ state: 'valid', value: 0.25 })
    // Not twelve hundred: on this page a comma is always the decimal mark.
    expect(parseCountInput('1,200')).toEqual({ state: 'valid', value: 1.2 })
  })

  it('accepts what a thumb leaves around the number', () => {
    expect(parseCountInput('  2.5 ')).toEqual({ state: 'valid', value: 2.5 })
    expect(parseCountInput('1 200')).toEqual({ state: 'valid', value: 1200 })
    expect(parseCountInput(`1${NBSP}200`)).toEqual({ state: 'valid', value: 1200 })
    expect(parseCountInput('.5')).toEqual({ state: 'valid', value: 0.5 })
    expect(parseCountInput(',5')).toEqual({ state: 'valid', value: 0.5 })
    expect(parseCountInput('5,')).toEqual({ state: 'valid', value: 5 })
    expect(parseCountInput('5.')).toEqual({ state: 'valid', value: 5 })
  })

  it('treats an untouched box as empty, not as zero', () => {
    expect(parseCountInput('')).toEqual({ state: 'empty' })
    expect(parseCountInput('   ')).toEqual({ state: 'empty' })
    expect(parseCountInput(null)).toEqual({ state: 'empty' })
    expect(parseCountInput(undefined)).toEqual({ state: 'empty' })
  })

  it('refuses a negative count with its own reason', () => {
    for (const text of ['-1', '-0,5', `${MINUS}2`]) {
      const parsed = parseCountInput(text)
      expect(parsed.state).toBe('invalid')
      expect((parsed as { reason: string }).reason).toMatch(/below zero/)
    }
  })

  it('refuses anything that is not one plain number', () => {
    for (const text of ['abc', '1.2.3', '1,2,3', '1.200,5', '1,200.5', '1e3', '+5', '.', ',', '12kg', '1/2']) {
      expect(parseCountInput(text).state, text).toBe('invalid')
    }
  })

  it('refuses a number no shelf could hold', () => {
    expect(parseCountInput('1000000000')).toEqual({ state: 'valid', value: 1_000_000_000 })
    expect(parseCountInput('1000000001').state).toBe('invalid')
  })

  it('rounds to six decimals', () => {
    expect(parseCountInput('0.12345678')).toEqual({ state: 'valid', value: 0.123457 })
  })
})

describe('numbers as text', () => {
  it('formats a quantity without float noise or trailing zeros', () => {
    expect(formatCountNumber(12)).toBe('12')
    expect(formatCountNumber(1.2)).toBe('1.2')
    expect(formatCountNumber(1.2000000000000002)).toBe('1.2')
    expect(formatCountNumber(59.400000000000006)).toBe('59.4')
    expect(formatCountNumber(-130)).toBe('-130')
    expect(formatCountNumber(-0)).toBe('0')
    expect(formatCountNumber(0.0000001)).toBe('0')
  })

  it('formats nothing as nothing', () => {
    expect(formatCountNumber(null)).toBe('')
    expect(formatCountNumber(undefined)).toBe('')
    expect(formatCountNumber(Number.NaN)).toBe('')
  })

  it('takes a difference without float noise', () => {
    expect(countDifference(1.2, 2.2)).toBe(-1)
    expect(countDifference(0.3, 0.1 + 0.2)).toBe(0)
    expect(Object.is(countDifference(2, 2), 0)).toBe(true)
    expect(countDifference(50, 36)).toBe(14)
    expect(countDifference(0, -130)).toBe(130)
  })

  it('always shows the sign of a difference', () => {
    expect(formatCountDifference(1.5)).toBe('+1.5')
    expect(formatCountDifference(-1)).toBe(`${MINUS}1`)
    expect(formatCountDifference(0)).toBe('0')
  })
})

describe('sameAsAppInput', () => {
  it('is the app figure as the brewer would type it', () => {
    expect(sameAsAppInput(2.2)).toBe('2.2')
    expect(sameAsAppInput(0)).toBe('0')
    expect(sameAsAppInput(59.400000000000006)).toBe('59.4')
    expect(sameAsAppInput(undefined)).toBe('0')
  })

  it('cannot confirm a ledger that is below zero', () => {
    expect(sameAsAppInput(-130)).toBeNull()
  })

  it('round-trips: confirming a row is never a change', () => {
    for (const onHand of [0, 1, 2.05, 10.8, 59.400000000000006, 0.1 + 0.2, 1000]) {
      const row = buildStockCountRow(item(1, { current_stock: onHand }), sameAsAppInput(onHand) as string)
      expect(row.status, String(onHand)).toBe('same')
      expect(row.difference).toBe(0)
    }
  })
})

describe('buildStockCountRow', () => {
  it('leaves an untouched row uncounted', () => {
    const row = buildStockCountRow(item(7, { name: 'Munich', current_stock: 2.2, storage_location: 'Garage' }), undefined)
    expect(row).toMatchObject({
      id: 7,
      name: 'Munich',
      category: 'fermentable',
      unit: 'kg',
      onHand: 2.2,
      storageLocation: 'Garage',
      raw: '',
      status: 'uncounted',
      counted: null,
      difference: null,
      error: null,
    })
  })

  it('marks a lower count as down, a higher one as up, an equal one as same', () => {
    const munich = item(1, { current_stock: 2.2 })
    expect(buildStockCountRow(munich, '1,2')).toMatchObject({ status: 'down', counted: 1.2, difference: -1 })
    expect(buildStockCountRow(munich, '3')).toMatchObject({ status: 'up', counted: 3, difference: 0.8 })
    expect(buildStockCountRow(munich, '2.2')).toMatchObject({ status: 'same', counted: 2.2, difference: 0 })
  })

  it('counts "none left" on an empty shelf as same, and on a stocked one as down', () => {
    expect(buildStockCountRow(item(1, { current_stock: 0 }), '0').status).toBe('same')
    expect(buildStockCountRow(item(1, { current_stock: 0.2 }), '0')).toMatchObject({ status: 'down', difference: -0.2 })
  })

  it('counts up from a ledger that went below zero', () => {
    expect(buildStockCountRow(item(1, { current_stock: -130, default_unit: 'g' }), '20')).toMatchObject({
      status: 'up',
      onHand: -130,
      difference: 150,
    })
  })

  it('keeps what was typed and says why when it is not a count', () => {
    const row = buildStockCountRow(item(1, { current_stock: 2 }), 'two')
    expect(row).toMatchObject({ raw: 'two', status: 'invalid', counted: null, difference: null })
    expect(row.error).toBeTruthy()
  })

  it('survives an item with holes in it', () => {
    const row = buildStockCountRow({ id: 9 } as StockItem, '1')
    expect(row).toMatchObject({ name: 'Item 9', category: 'other', unit: '', onHand: 0, status: 'up' })
  })
})

describe('progress', () => {
  const items = [item(1, { current_stock: 2 }), item(2, { current_stock: 5 }), item(3, { current_stock: 1 }), item(4), item(5)]
  const rows = buildStockCountRows(items, { 1: '2', 2: '4', 3: '1,5', 4: 'x' })

  it('counts what is counted, what changes and what blocks the save', () => {
    expect(stockCountProgress(rows)).toEqual({ total: 5, counted: 3, changed: 2, same: 1, invalid: 1, uncounted: 2 })
  })

  it('says it the way the page shows it', () => {
    expect(stockCountProgressLabel(stockCountProgress(rows))).toBe('3 of 5 counted')
    expect(stockCountProgressLabel(stockCountProgress([]))).toBe('0 of 0 counted')
  })

  it('lists only the rows a save would change', () => {
    expect(changedStockCountRows(rows).map((row) => row.id)).toEqual([2, 3])
  })
})

describe('filterStockCountRows', () => {
  const items = [
    item(1, { name: 'Pale Ale Malt', category: 'fermentable', current_stock: 5, storage_location: 'Garage shelf' }),
    item(2, { name: 'Cascade', category: 'hop', default_unit: 'g', subcategory: 'Pellet', current_stock: 100 }),
    item(3, { name: `${Z_CARON}atec Saaz`, category: 'hop', default_unit: 'g', current_stock: 30 }),
    item(4, { name: 'US-05', category: 'yeast', default_unit: 'pkg', current_stock: 2 }),
  ]
  const rows = buildStockCountRows(items, { 2: '80', 4: '2' })
  const ids = (filter: Parameters<typeof filterStockCountRows>[1]) => filterStockCountRows(rows, filter).map((row) => row.id)

  it('returns everything with no filter', () => {
    expect(ids({})).toEqual([1, 2, 3, 4])
    expect(ids({ search: '  ', category: 'all' })).toEqual([1, 2, 3, 4])
  })

  it('searches the name, ignoring case and accents', () => {
    expect(ids({ search: 'casc' })).toEqual([2])
    expect(ids({ search: 'zatec' })).toEqual([3])
    expect(ids({ search: 'MALT' })).toEqual([1])
  })

  it('searches the subcategory, the storage location and the category too', () => {
    expect(ids({ search: 'pellet' })).toEqual([2])
    expect(ids({ search: 'garage' })).toEqual([1])
    expect(ids({ search: 'hops' })).toEqual([2, 3])
  })

  it('needs every word to match', () => {
    expect(ids({ search: 'pale malt' })).toEqual([1])
    expect(ids({ search: 'pale cascade' })).toEqual([])
  })

  it('filters by category', () => {
    expect(ids({ category: 'hop' })).toEqual([2, 3])
    expect(ids({ category: 'misc' })).toEqual([])
  })

  it('shows only uncounted rows when asked', () => {
    expect(ids({ onlyUncounted: true })).toEqual([1, 3])
    expect(ids({ onlyUncounted: true, category: 'hop' })).toEqual([3])
  })

  it('keeps a row with a bad count among the uncounted: it still needs attention', () => {
    const withBad = buildStockCountRows(items, { 1: 'abc', 2: '80' })
    expect(filterStockCountRows(withBad, { onlyUncounted: true }).map((row) => row.id)).toEqual([1, 3, 4])
  })

  it('keeps the rows just counted in place until the filter changes', () => {
    expect(ids({ onlyUncounted: true, keepIds: [2] })).toEqual([1, 2, 3])
    // Kept against "only uncounted", not against the search or the category.
    expect(ids({ onlyUncounted: true, keepIds: [2], category: 'yeast' })).toEqual([])
  })
})

describe('grouping', () => {
  const items = [
    item(1, { name: 'US-05', category: 'yeast' }),
    item(2, { name: 'pilsner', category: 'fermentable' }),
    item(3, { name: 'Cascade', category: 'hop' }),
    item(4, { name: 'Munich', category: 'fermentable' }),
    item(5, { name: 'Gypsum', category: 'misc' }),
    item(6, { name: 'Bottle caps', category: 'packaging' }),
    item(7, { name: 'Amber', category: 'fermentable' }),
  ]
  const groups = groupStockCountRows(buildStockCountRows(items, {}))

  it('lists the categories in brew-day order, unknown ones last', () => {
    expect(groups.map((group) => group.category)).toEqual(['fermentable', 'hop', 'yeast', 'misc', 'packaging'])
    expect(groups.map((group) => group.label)).toEqual(['Fermentables', 'Hops', 'Yeast', 'Misc', 'Packaging'])
  })

  it('sorts each group by name, whatever the capitals', () => {
    expect(groups[0].rows.map((row) => row.name)).toEqual(['Amber', 'Munich', 'pilsner'])
  })

  it('leaves out a category with nothing in it', () => {
    const hopsOnly = groupStockCountRows(buildStockCountRows([items[2]], {}))
    expect(hopsOnly).toHaveLength(1)
    expect(hopsOnly[0].category).toBe('hop')
  })

  it('offers the categories that exist, with how many items each has', () => {
    expect(stockCountCategoryOptions(buildStockCountRows(items, {}))).toEqual([
      { value: 'fermentable', label: 'Fermentables', total: 3 },
      { value: 'hop', label: 'Hops', total: 1 },
      { value: 'yeast', label: 'Yeast', total: 1 },
      { value: 'misc', label: 'Misc', total: 1 },
      { value: 'packaging', label: 'Packaging', total: 1 },
    ])
  })

  it('labels a category it has never heard of', () => {
    expect(stockCountCategoryLabel('consumable')).toBe('Consumables')
    expect(stockCountCategoryLabel('adjunct')).toBe('Adjunct')
    expect(stockCountCategoryLabel('')).toBe('Other')
  })
})

describe('buildStockCountPayload', () => {
  const items = [item(1, { current_stock: 2 }), item(2, { current_stock: 5 }), item(3, { current_stock: 1 }), item(4), item(5)]
  const rows = buildStockCountRows(items, { 1: '2', 2: '4', 3: '1,5', 4: 'x' })

  it('sends every counted row, the unchanged ones too, and nothing else', () => {
    expect(buildStockCountPayload(rows)).toEqual({
      items: [
        { stock_item_id: 1, counted_quantity: 2 },
        { stock_item_id: 2, counted_quantity: 4 },
        { stock_item_id: 3, counted_quantity: 1.5 },
      ],
    })
  })

  it('sends only the id and the count per row: the endpoint refuses anything more', () => {
    for (const line of buildStockCountPayload(rows).items) {
      expect(Object.keys(line).sort()).toEqual(['counted_quantity', 'stock_item_id'])
    }
  })

  it('adds the count date and a trimmed note when there are any', () => {
    const payload = buildStockCountPayload(rows, { countDate: '2026-12-08', note: '  winter clear-out ' })
    expect(payload.count_date).toBe('2026-12-08')
    expect(payload.note).toBe('winter clear-out')
  })

  it('leaves out a blank note and a date that is not a date', () => {
    const payload = buildStockCountPayload(rows, { countDate: 'soon', note: '   ' })
    expect(payload).not.toHaveProperty('count_date')
    expect(payload).not.toHaveProperty('note')
  })

  it('sends nothing for a count with no counted rows', () => {
    expect(buildStockCountPayload(buildStockCountRows(items, {})).items).toEqual([])
  })
})

describe('localDateInput', () => {
  it('gives the local calendar day, not the UTC one', () => {
    expect(localDateInput(new Date(2026, 11, 8, 0, 30))).toBe('2026-12-08')
    expect(localDateInput(new Date(2026, 11, 8, 23, 59))).toBe('2026-12-08')
    expect(localDateInput(new Date(2026, 0, 5, 12, 0).toISOString())).toBe('2026-01-05')
  })

  it('is empty for nothing and for rubbish', () => {
    expect(localDateInput(null)).toBe('')
    expect(localDateInput(undefined)).toBe('')
    expect(localDateInput('not a date')).toBe('')
  })
})

describe('the draft', () => {
  const now = new Date('2026-12-08T10:00:00.000Z')
  const later = new Date('2026-12-08T10:05:00.000Z')

  it('saves and restores a count in progress', () => {
    const storage = memoryStorage()
    expect(saveStockCountDraft(storage, { entries: { 1: '2', 2: '1,5' }, note: ' garage ' }, now)).toBe(true)

    expect(loadStockCountDraft(storage, later)).toEqual({
      version: 1,
      startedAt: now.toISOString(),
      updatedAt: now.toISOString(),
      entries: { 1: '2', 2: '1,5' },
      note: 'garage',
    })
  })

  it('keeps the text exactly as typed, a bad entry included', () => {
    const storage = memoryStorage()
    saveStockCountDraft(storage, { entries: { 3: '1,50', 4: 'abc' } }, now)
    expect(loadStockCountDraft(storage)?.entries).toEqual({ 3: '1,50', 4: 'abc' })
  })

  it('keeps when the count was started across later saves', () => {
    const storage = memoryStorage()
    saveStockCountDraft(storage, { entries: { 1: '2' } }, now)
    const started = loadStockCountDraft(storage)?.startedAt
    saveStockCountDraft(storage, { entries: { 1: '2', 2: '3' }, startedAt: started }, later)

    const draft = loadStockCountDraft(storage)
    expect(draft?.startedAt).toBe(now.toISOString())
    expect(draft?.updatedAt).toBe(later.toISOString())
  })

  it('does not keep an empty count: clearing the last box removes the draft', () => {
    const storage = memoryStorage()
    saveStockCountDraft(storage, { entries: { 1: '2' } }, now)
    expect(storage.data.has(STOCK_COUNT_DRAFT_KEY)).toBe(true)

    expect(saveStockCountDraft(storage, { entries: {} }, later)).toBe(true)
    expect(storage.data.has(STOCK_COUNT_DRAFT_KEY)).toBe(false)
    expect(loadStockCountDraft(storage)).toBeNull()
  })

  it('drops blank entries and keys that are not item ids', () => {
    const storage = memoryStorage()
    saveStockCountDraft(storage, { entries: { 1: '2', 2: '   ', abc: '5', '-3': '1' } }, now)
    expect(loadStockCountDraft(storage)?.entries).toEqual({ 1: '2' })
  })

  it('clears the draft', () => {
    const storage = memoryStorage()
    saveStockCountDraft(storage, { entries: { 1: '2' } }, now)
    clearStockCountDraft(storage)
    expect(loadStockCountDraft(storage)).toBeNull()
  })

  it('reads nothing where there is nothing, or nothing usable', () => {
    for (const stored of [null, undefined, '', 'not json', '[]', '"text"', '42', 'null', '{}', '{"version":2,"entries":{"1":"2"}}', '{"version":1}', '{"version":1,"entries":[]}', '{"version":1,"entries":{}}', '{"version":1,"entries":{"1":5}}']) {
      expect(parseStockCountDraft(stored), String(stored)).toBeNull()
    }
  })

  it('repairs a draft whose dates are damaged rather than losing the count', () => {
    const draft = parseStockCountDraft('{"version":1,"startedAt":"x","entries":{"1":"2"},"note":7}', now)
    expect(draft).toEqual({ version: 1, startedAt: now.toISOString(), updatedAt: now.toISOString(), entries: { 1: '2' } })
  })

  it('carries on without storage, and says it could not keep the count', () => {
    expect(loadStockCountDraft(null)).toBeNull()
    expect(saveStockCountDraft(null, { entries: { 1: '2' } })).toBe(false)
    expect(() => clearStockCountDraft(undefined)).not.toThrow()

    const broken = brokenStorage()
    expect(loadStockCountDraft(broken)).toBeNull()
    expect(saveStockCountDraft(broken, { entries: { 1: '2' } })).toBe(false)
    expect(() => clearStockCountDraft(broken)).not.toThrow()
  })
})

describe('reconcileStockCountEntries', () => {
  it('keeps the entries whose items still exist', () => {
    expect(reconcileStockCountEntries({ 1: '2', 2: '3' }, [item(1), item(2), item(3)])).toEqual({
      entries: { 1: '2', 2: '3' },
      dropped: 0,
    })
  })

  it('drops the entries of items that are gone, and says how many', () => {
    expect(reconcileStockCountEntries({ 1: '2', 2: '3', 9: '1' }, [item(1)])).toEqual({
      entries: { 1: '2' },
      dropped: 2,
    })
  })

  it('has nothing to drop from an empty count', () => {
    expect(reconcileStockCountEntries({}, [item(1)])).toEqual({ entries: {}, dropped: 0 })
  })
})
