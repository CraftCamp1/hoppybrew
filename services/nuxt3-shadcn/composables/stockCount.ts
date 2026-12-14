/**
 * The rules behind the stock count page (`pages/inventory/count.vue`).
 *
 * A stock count is done standing at the shelves with a phone in one hand: the
 * brewer goes down the list, types what is really there, and saves the lot at
 * the end. Everything that decides *what gets saved* lives here rather than in
 * the page, so it can be tested without mounting it:
 *
 *   - reading what was typed (`1,5` is one and a half; `abc` is not a count);
 *   - which rows count as counted, and what each one would change;
 *   - the draft that survives a reload, a locked phone or a closed tab;
 *   - the request body for `POST /inventory/stock-count`.
 *
 * Nothing in this file touches the network or the DOM; storage is passed in.
 */
// Reading the boxes and the rows are in `stockCount/rows.ts`, filtering and
// grouping in `stockCount/groups.ts`, the draft in `stockCount/draft.ts`
// (#66). This module keeps the request and re-exports every name it always
// exported, so callers and Nuxt's auto-imports are unchanged.
import type { StockCountInput } from '~/composables/useInventoryLedger'
import { isCountedRow, type StockCountRow } from './stockCount/rows'

export {
  STOCK_COUNT_DECIMALS,
  STOCK_COUNT_MAX,
  formatCountNumber,
  countDifference,
  formatCountDifference,
  parseCountInput,
  sameAsAppInput,
  buildStockCountRow,
  buildStockCountRows,
  isCountedRow,
  changedStockCountRows,
  stockCountProgress,
  stockCountProgressLabel,
} from './stockCount/rows'
export type {
  ParsedCount,
  StockCountStatus,
  StockCountRow,
  StockCountEntries,
  StockCountProgress,
} from './stockCount/rows'
export {
  STOCK_COUNT_CATEGORIES,
  stockCountCategoryLabel,
  filterStockCountRows,
  groupStockCountRows,
  stockCountCategoryOptions,
} from './stockCount/groups'
export type { StockCountFilter, StockCountGroup } from './stockCount/groups'
export {
  STOCK_COUNT_DRAFT_KEY,
  parseStockCountDraft,
  loadStockCountDraft,
  saveStockCountDraft,
  clearStockCountDraft,
  reconcileStockCountEntries,
} from './stockCount/draft'
export type { StockCountDraft } from './stockCount/draft'

// ---------------------------------------------------------------------------
// The request
// ---------------------------------------------------------------------------

const pad = (n: number): string => String(n).padStart(2, '0')

/** `YYYY-MM-DD` on the brewer's own calendar, not the UTC day. */
export function localDateInput(value: Date | string | null | undefined): string {
  if (!value) return ''
  const date = value instanceof Date ? value : new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

/**
 * The body of `POST /inventory/stock-count`.
 *
 * Every counted row goes, the unchanged ones too: the server takes the
 * difference against the ledger as it stands when the count is saved, so a row
 * that looked unchanged here still has to be checked there. Rows that were not
 * touched are left out, which is what leaves them alone. Nothing but the id
 * and the count is sent per row -- the endpoint refuses anything else.
 */
export function buildStockCountPayload(
  rows: StockCountRow[],
  options: { countDate?: string; note?: string } = {}
): StockCountInput {
  const payload: StockCountInput = {
    items: rows.filter(isCountedRow).map((row) => ({
      stock_item_id: row.id,
      counted_quantity: row.counted as number,
    })),
  }
  if (options.countDate && /^\d{4}-\d{2}-\d{2}$/.test(options.countDate)) {
    payload.count_date = options.countDate
  }
  const note = (options.note ?? '').trim()
  if (note) payload.note = note
  return payload
}
