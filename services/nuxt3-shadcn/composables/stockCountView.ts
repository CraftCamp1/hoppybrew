/**
 * How the stock count looks (#66): the row and change colours, the shared
 * class of its big touch controls, how a quantity and a change read, and the
 * units of the quick Add an item form.
 *
 * Extracted from pages/inventory/count.vue. The counting rules themselves
 * are in `stockCount.ts`.
 */
import { formatCountDifference, formatCountNumber, type StockCountRow } from '@/composables/stockCount'

export const STOCK_COUNT_ROW_TONE: Record<StockCountRow['status'], string> = {
  uncounted: 'border-border',
  invalid: 'border-destructive',
  same: 'border-green-600/60 bg-green-500/5 dark:border-green-500/50',
  up: 'border-green-600/60 bg-green-500/5 dark:border-green-500/50',
  down: 'border-orange-600/60 bg-orange-500/5 dark:border-orange-500/50',
}
export const STOCK_COUNT_UP_TONE = 'bg-green-500/15 text-green-800 dark:text-green-300'
export const STOCK_COUNT_DOWN_TONE = 'bg-orange-500/15 text-orange-800 dark:text-orange-300'

// `color-scheme` so the browser's own parts of a select and a date box (the
// arrow, the calendar icon, the option list) follow the dark theme too.
export const STOCK_COUNT_CONTROL =
  'h-11 rounded-md border border-input bg-background text-base text-foreground ring-offset-background dark:[color-scheme:dark] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2'

/** "1.5 kg"; with no unit, just the number. */
export const formatCountQuantity = (value: number | null, unit: string): string =>
  `${formatCountNumber(value)} ${unit}`.trim()

/** "+0.5 kg" / "−200 g", from a row or a saved line. */
export const formatCountChange = (row: { difference: number | null; unit: string }): string =>
  `${formatCountDifference(row.difference ?? 0)} ${row.unit}`.trim()

/** When the unfinished count was last changed, for the Continue card. */
export const stockCountDraftWhen = (stamp: string | undefined): string =>
  stamp ? new Date(stamp).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : ''

export const STOCK_COUNT_UNITS = ['g', 'kg', 'oz', 'lb', 'ml', 'L', 'pcs', 'pkg']
const UNIT_FOR_CATEGORY: Record<string, string> = { fermentable: 'kg', hop: 'g', yeast: 'pkg', misc: 'g' }

/** The usual unit for a new item of a category. */
export const stockCountUnitFor = (category: string): string => UNIT_FOR_CATEGORY[category] || 'g'

export interface NewStockCountItem {
  name: string
  category: string
  default_unit: string
}

/** Add an item opens in the category on screen, or Fermentables. */
export const newStockCountItem = (name: string, categoryFilter: string): NewStockCountItem => {
  const startIn = categoryFilter !== 'all' ? categoryFilter : 'fermentable'
  return { name: name.trim(), category: startIn, default_unit: stockCountUnitFor(startIn) }
}
