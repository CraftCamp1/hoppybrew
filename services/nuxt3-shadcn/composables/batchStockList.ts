/**
 * The list of what a batch takes from stock: its rows, the amount each
 * proposes and what is sent (components/batch/BatchStockDialog.vue).
 *
 * Which stock item an ingredient is, the server answers
 * (`GET /batches/{id}/stock`); here is only what the person changes: another
 * stock item, another amount, or leaving a line out.
 */
import type { BatchStockKind, BatchStockLine } from '@/composables/inventoryLedger/types'
import { convertUnits, normalizeUnit } from '@/composables/supplierCost'
import type { ConsumeLine } from '@/composables/useInventory'

/** A stock item an ingredient can be taken from. */
export interface StockChoice {
  id: number
  name: string
  category: string
  unit: string
  onHand: number
}

/** One ingredient still to take, as the list holds it. */
export interface StockPickRow {
  key: string
  line: BatchStockLine
  /** Ticked: it is taken. */
  take: boolean
  /** What the amount box holds. */
  amount: string
  unit: string
  itemId: number | null
  /** The amount and stock item boxes are shown. */
  editing: boolean
}

/** An amount without binary leftovers: 0.30000000004 is "0.3". */
export const shownQuantity = (value: number): string => String(Number(value.toFixed(3)))

/** What an amount box holds, a comma being a decimal point; null when it is no amount. */
export function typedQuantity(text: string): number | null {
  const value = Number(String(text).trim().replace(',', '.'))
  return String(text).trim() !== '' && Number.isFinite(value) && value > 0 ? value : null
}

/** The units the server turns into one another when it takes a line. */
const SERVER_UNITS = new Set(['mg', 'g', 'kg', 'oz', 'lb', 'ml', 'l'])

/**
 * The amount and unit a line proposes to take from an item counted in
 * `stockUnit`: the batch's own when stock can be counted in it, else nothing
 * in the stock's unit, for the person to fill in. 5 grams of a fining are not
 * 5 packs of it.
 *
 * A misc that does not say its unit is grams or millilitres, whichever its
 * stock is counted in, or pieces.
 */
export function proposedAmount(
  line: Pick<BatchStockLine, 'amount' | 'unit' | 'inventory_item_type'>,
  stockUnit: string
): { amount: string; unit: string } {
  const none = { amount: '', unit: stockUnit }
  if (line.amount == null || !(line.amount > 0)) return none
  let unit = line.unit ?? null
  if (unit == null) {
    if (line.inventory_item_type !== 'misc') return none
    unit = ['g', 'ml', 'pcs'].find((u) => convertUnits(1, u, stockUnit) != null) ?? null
    if (unit == null) return none
  }
  const inStock = convertUnits(line.amount, unit, stockUnit)
  if (inStock == null) return none
  const known = normalizeUnit(unit)
  return SERVER_UNITS.has(known)
    ? { amount: shownQuantity(line.amount), unit: known }
    : { amount: shownQuantity(inStock), unit: stockUnit }
}

/** The stock items a line can be taken from: its kind, the likeliest name first. */
export function choicesFor(line: BatchStockLine, stock: StockChoice[]): StockChoice[] {
  const words = (text: string | null | undefined) =>
    String(text ?? '').toLowerCase().split(/[^\p{L}\p{N}]+/u).filter((word) => word.length > 2)
  const wanted = new Set(words(line.name))
  const score = (item: StockChoice) => words(item.name).filter((word) => wanted.has(word)).length
  const found = line.stock_item
  const own = stock.filter((i) => i.category === line.inventory_item_type || i.id === found?.id)
  // The server's match can be a retired item, which the stock list leaves out.
  if (found && !own.some((i) => i.id === found.id)) {
    own.push({
      id: found.id,
      name: found.name,
      category: line.inventory_item_type,
      unit: found.unit,
      onHand: found.on_hand,
    })
  }
  return own
    .map((item) => ({ item, score: score(item) }))
    .sort((a, b) => b.score - a.score)
    .map(({ item }) => item)
}

/** The rows of the lines not taken yet: ticked when there is something to take. */
export function pickRows(lines: BatchStockLine[]): StockPickRow[] {
  return lines
    .filter((line) => line.status === 'open')
    .map((line) => {
      const item = line.stock_item ?? null
      const proposed = item ? proposedAmount(line, item.unit) : { amount: '', unit: '' }
      return {
        key: `${line.inventory_item_type}:${line.inventory_item_id}`,
        line,
        take: item != null && proposed.amount !== '',
        amount: proposed.amount,
        unit: proposed.unit,
        itemId: item?.id ?? null,
        editing: item != null && proposed.amount === '',
      }
    })
}

/** Another stock item for a row: the amount is proposed again, and ticked. */
export function chooseItem(row: StockPickRow, item: StockChoice | null) {
  row.itemId = item?.id ?? null
  const proposed = item ? proposedAmount(row.line, item.unit) : { amount: '', unit: '' }
  row.amount = proposed.amount
  row.unit = proposed.unit
  row.take = proposed.amount !== ''
}

/** Whether a row is taken as it stands: ticked, from something, an amount. */
export const isTaken = (row: StockPickRow): boolean =>
  row.take && row.itemId != null && typedQuantity(row.amount) != null

/** What is sent for the ticked rows. */
export function linesToTake(rows: StockPickRow[], stockUnitOf: (id: number) => string): ConsumeLine[] {
  return rows.filter(isTaken).map((row) => {
    const itemId = row.itemId as number
    const amount = typedQuantity(row.amount) as number
    const stockUnit = stockUnitOf(itemId)
    const server =
      SERVER_UNITS.has(normalizeUnit(row.unit)) && SERVER_UNITS.has(stockUnit.trim().toLowerCase())
    return {
      inventory_item_type: row.line.inventory_item_type as BatchStockKind,
      inventory_item_id: row.line.inventory_item_id,
      quantity_used: server ? amount : (convertUnits(amount, row.unit, stockUnit) ?? amount),
      unit: server ? row.unit : stockUnit,
      stock_item_id: itemId,
    }
  })
}

/** The items the ticked rows together take more of than there is. */
export function shortItems(rows: StockPickRow[], stock: StockChoice[]): Set<number> {
  const wanted = new Map<number, number>()
  const items = new Map(stock.map((item) => [item.id, item]))
  for (const row of rows.filter(isTaken)) {
    const item = items.get(row.itemId as number)
    if (!item) continue
    const amount = convertUnits(typedQuantity(row.amount) as number, row.unit, item.unit) ?? 0
    wanted.set(item.id, (wanted.get(item.id) ?? 0) + amount)
  }
  return new Set(
    [...wanted].filter(([id, amount]) => amount - items.get(id)!.onHand > 1e-6).map(([id]) => id)
  )
}
