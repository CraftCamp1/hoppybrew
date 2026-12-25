/**
 * Reading a count box, and the rows of the stock count with their progress.
 *
 * Internal to `composables/stockCount`, which re-exports what callers use.
 * This folder is not auto-imported by Nuxt (only the top level of
 * `composables/` is). Moved out of stockCount.ts unchanged (#66).
 */
import type { StockItem } from '~/composables/useInventoryLedger'
import { tx } from '@/lib/translate'

// ---------------------------------------------------------------------------
// Numbers
// ---------------------------------------------------------------------------

/**
 * Quantities are compared to this many decimals, the same as the backend
 * (`_COUNT_DECIMALS` in `stock_ledger.py`). The ledger's on-hand figure is a
 * sum of floats, so `59.4` can arrive as `59.400000000000006`; without this a
 * row confirmed as "same as app" would show up as a change.
 */
export const STOCK_COUNT_DECIMALS = 6

/** Larger than any shelf, small enough to catch a nose on the keypad. */
export const STOCK_COUNT_MAX = 1_000_000_000

const roundCount = (value: number): number => {
  const rounded = Number(value.toFixed(STOCK_COUNT_DECIMALS))
  // `-0` prints as "0" but is not `=== 0` in `Object.is`; keep it simple.
  return rounded === 0 ? 0 : rounded
}

/** A quantity as a person writes it: `12`, `1.2`, never `1.2000000000000002`. */
export function formatCountNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return ''
  return String(roundCount(value))
}

/** Counted minus on hand, with float noise removed. Zero means "no change". */
export function countDifference(counted: number, onHand: number): number {
  return roundCount(counted - onHand)
}

/** `+1.5`, `-1`, `0`: a difference with its sign always shown. */
export function formatCountDifference(difference: number): string {
  const text = formatCountNumber(Math.abs(difference))
  if (difference > 0) return `+${text}`
  // A real minus sign, not a hyphen: it is as wide as the plus above it.
  if (difference < 0) return `\u2212${text}`
  return '0'
}

export type ParsedCount =
  | { state: 'empty' }
  | { state: 'valid'; value: number }
  | { state: 'invalid'; reason: string }

/**
 * What was typed into a count box.
 *
 * A phone's decimal keypad gives a comma in most of Europe, so a comma is a
 * decimal separator here, exactly like a point. That makes `1,200` one point
 * two, not twelve hundred -- which is why a number with *both* separators, or
 * two of one, is refused rather than guessed at.
 */
export function parseCountInput(raw: string | number | null | undefined): ParsedCount {
  if (raw === null || raw === undefined) return { state: 'empty' }
  // Spaces of any kind are dropped: "1 200" and a stray trailing space are
  // both things a thumb produces.
  const text = String(raw).replace(/[\s\u00A0\u202F]/g, '')
  if (text === '') return { state: 'empty' }
  if (/^[-\u2212]/.test(text)) {
    return { state: 'invalid', reason: tx('A count cannot be below zero.') }
  }
  if (!/^(\d+[.,]?\d*|[.,]\d+)$/.test(text)) {
    return { state: 'invalid', reason: tx('Type a plain number, like 1.5 or 1,5.') }
  }
  const value = Number(text.replace(',', '.'))
  if (!Number.isFinite(value)) {
    return { state: 'invalid', reason: tx('Type a plain number, like 1.5 or 1,5.') }
  }
  if (value > STOCK_COUNT_MAX) {
    return { state: 'invalid', reason: tx('That number is too large.') }
  }
  return { state: 'valid', value: roundCount(value) }
}

/**
 * The text "Same as app" puts in the box, or `null` when it cannot.
 *
 * A ledger can go below zero (more recorded as used than was ever bought), but
 * a shelf cannot: there is nothing to confirm, the brewer has to count.
 */
export function sameAsAppInput(onHand: number | null | undefined): string | null {
  const value = roundCount(Number(onHand ?? 0))
  if (!Number.isFinite(value) || value < 0) return null
  return formatCountNumber(value)
}

// ---------------------------------------------------------------------------
// Rows
// ---------------------------------------------------------------------------

export type StockCountStatus = 'uncounted' | 'invalid' | 'same' | 'up' | 'down'

export interface StockCountRow {
  id: number
  name: string
  category: string
  subcategory: string
  storageLocation: string
  /** The item's `default_unit`; the count is in this unit, no conversion. */
  unit: string
  /** What the app thinks is on hand. */
  onHand: number
  /** The box, exactly as typed. Empty when the row has not been touched. */
  raw: string
  status: StockCountStatus
  /** The parsed count; `null` unless the row is counted. */
  counted: number | null
  /** Counted minus on hand; `null` unless the row is counted. */
  difference: number | null
  /** Why the box is refused; `null` unless `status` is `invalid`. */
  error: string | null
}

/** Item id -> the box as typed. Rows that are not in here are uncounted. */
export type StockCountEntries = Record<string, string>

export function buildStockCountRow(item: StockItem, raw: string | undefined): StockCountRow {
  const onHand = roundCount(Number(item.current_stock ?? 0)) || 0
  const row: StockCountRow = {
    id: item.id,
    name: item.name || tx('Item {0}', [item.id]),
    category: item.category || 'other',
    subcategory: item.subcategory || '',
    storageLocation: item.storage_location || '',
    unit: item.default_unit || '',
    onHand,
    raw: raw ?? '',
    status: 'uncounted',
    counted: null,
    difference: null,
    error: null,
  }
  const parsed = parseCountInput(raw)
  if (parsed.state === 'invalid') {
    row.status = 'invalid'
    row.error = parsed.reason
  } else if (parsed.state === 'valid') {
    row.counted = parsed.value
    row.difference = countDifference(parsed.value, onHand)
    row.status = row.difference > 0 ? 'up' : row.difference < 0 ? 'down' : 'same'
  }
  return row
}

export function buildStockCountRows(
  items: StockItem[],
  entries: StockCountEntries
): StockCountRow[] {
  return items.map((item) => buildStockCountRow(item, entries[String(item.id)]))
}

export const isCountedRow = (row: StockCountRow): boolean =>
  row.status === 'same' || row.status === 'up' || row.status === 'down'

/** The rows a save would actually change: the review step lists only these. */
export const changedStockCountRows = (rows: StockCountRow[]): StockCountRow[] =>
  rows.filter((row) => row.status === 'up' || row.status === 'down')

export interface StockCountProgress {
  total: number
  /** Rows with a usable count, changed or not. */
  counted: number
  /** Rows whose count differs from the app. */
  changed: number
  /** Rows confirmed as the app has them. */
  same: number
  /** Rows with something typed that is not a count. They block the save. */
  invalid: number
  /** Everything not counted, the invalid ones included. */
  uncounted: number
}

export function stockCountProgress(rows: StockCountRow[]): StockCountProgress {
  const progress: StockCountProgress = {
    total: rows.length,
    counted: 0,
    changed: 0,
    same: 0,
    invalid: 0,
    uncounted: 0,
  }
  for (const row of rows) {
    if (row.status === 'invalid') progress.invalid += 1
    else if (row.status === 'same') progress.same += 1
    else if (row.status === 'up' || row.status === 'down') progress.changed += 1
  }
  progress.counted = progress.same + progress.changed
  progress.uncounted = progress.total - progress.counted
  return progress
}

/** "12 of 53 counted". */
export const stockCountProgressLabel = (progress: StockCountProgress): string =>
  tx('{0} of {1} counted', [progress.counted, progress.total])
