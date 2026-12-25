/**
 * Filtering the stock count's rows and grouping them by category.
 *
 * Internal to `composables/stockCount`, which re-exports what callers use.
 * This folder is not auto-imported by Nuxt (only the top level of
 * `composables/` is). Moved out of stockCount.ts unchanged (#66).
 */
import { isCountedRow, type StockCountRow } from './rows'
import { tx } from '@/lib/translate'

// ---------------------------------------------------------------------------
// Filtering and grouping
// ---------------------------------------------------------------------------

/** The order the groups are listed in: the order of a brew day, then the rest. */
export const STOCK_COUNT_CATEGORIES: { value: string; label: string }[] = [
  { value: 'fermentable', label: tx('Fermentables') },
  { value: 'hop', label: tx('Hops') },
  { value: 'yeast', label: tx('Yeast') },
  { value: 'misc', label: tx('Misc') },
  { value: 'equipment', label: tx('Equipment') },
  { value: 'consumable', label: tx('Consumables') },
  { value: 'other', label: tx('Other') },
]

export function stockCountCategoryLabel(category: string): string {
  const known = STOCK_COUNT_CATEGORIES.find((entry) => entry.value === category)
  if (known) return known.label
  return category ? category.charAt(0).toUpperCase() + category.slice(1) : tx('Other')
}

/** Lower case, accents folded: "zatec" finds "Žatec". */
const searchable = (text: string): string =>
  text
    .normalize('NFD')
    .replace(/[\u0300-\u036F]/g, '')
    .toLowerCase()

export interface StockCountFilter {
  search?: string
  /** A category value, or `all` / empty for every category. */
  category?: string
  onlyUncounted?: boolean
  /**
   * Rows that stay listed whatever `onlyUncounted` says: the ones counted since
   * the filter was last changed. Without it a row would vanish at the first
   * digit typed into it, and the list would jump up under the thumb.
   */
  keepIds?: readonly number[]
}

export function filterStockCountRows(
  rows: StockCountRow[],
  filter: StockCountFilter
): StockCountRow[] {
  const words = searchable(filter.search ?? '')
    .split(/\s+/)
    .filter(Boolean)
  const category = filter.category && filter.category !== 'all' ? filter.category : ''
  const keep = new Set(filter.keepIds ?? [])
  return rows.filter((row) => {
    if (category && row.category !== category) return false
    if (filter.onlyUncounted && isCountedRow(row) && !keep.has(row.id)) return false
    if (words.length) {
      const haystack = searchable(
        `${row.name} ${row.subcategory} ${row.storageLocation} ${stockCountCategoryLabel(row.category)}`
      )
      if (!words.every((word) => haystack.includes(word))) return false
    }
    return true
  })
}

export interface StockCountGroup {
  category: string
  label: string
  rows: StockCountRow[]
}

/** Rows by category, in `STOCK_COUNT_CATEGORIES` order, each sorted by name. */
export function groupStockCountRows(rows: StockCountRow[]): StockCountGroup[] {
  const byCategory = new Map<string, StockCountRow[]>()
  for (const row of rows) {
    const list = byCategory.get(row.category)
    if (list) list.push(row)
    else byCategory.set(row.category, [row])
  }
  const order = STOCK_COUNT_CATEGORIES.map((entry) => entry.value)
  const rank = (category: string): number => {
    const index = order.indexOf(category)
    return index === -1 ? order.length : index
  }
  return [...byCategory.entries()]
    .sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b))
    .map(([category, list]) => ({
      category,
      label: stockCountCategoryLabel(category),
      rows: [...list].sort(
        (a, b) =>
          a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }) || a.id - b.id
      ),
    }))
}

/** The categories that have at least one item, with how many, in list order. */
export function stockCountCategoryOptions(
  rows: StockCountRow[]
): { value: string; label: string; total: number }[] {
  return groupStockCountRows(rows).map((group) => ({
    value: group.category,
    label: group.label,
    total: group.rows.length,
  }))
}
