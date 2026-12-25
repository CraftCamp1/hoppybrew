/**
 * The shopping list's plain rules (#66): what a status and a priority look
 * like, how the list is searched and grouped, what a line costs, the totals
 * on the stat cards, and the forms the dialogs open with.
 *
 * Extracted from pages/inventory/shopping-list/index.vue. Nothing here reaches
 * the API or Vue; `useShoppingList` and `useShoppingListActions` hold the
 * state.
 */
import type {
  MarkAsOrderedInput,
  MarkAsShippedInput,
  ReceiveOrderInput,
  WantedItem,
  WantedItemPriority,
  WantedItemStatus,
} from '~/composables/useInventoryLedger'
import {
  countsPacks,
  estimateWantedCost,
  normalizeUnit,
  packageSizeIn,
  type PricedProduct,
} from '~/composables/supplierCost'
import { productImageSrc } from '~/composables/productImage'
import { inOrder, orderSupplierKey } from '~/composables/orderList'
import { LEGACY_VAT_RATE, orderCostTotals, vatLabel } from '~/composables/orderTotals'
import { tx, uiLocale } from '@/lib/translate'

export type ShoppingListGroupBy = 'status' | 'category' | 'supplier' | 'none'

export const SHOPPING_LIST_STATUS: Record<
  WantedItemStatus,
  { label: string; color: string; textColor: string; icon: string; next: WantedItemStatus | null }
> = {
  wanted: { label: tx('Wanted'), color: 'bg-neutral text-neutral-foreground', textColor: 'text-neutral', icon: 'lucide:shopping-cart', next: 'ordered' },
  ordered: { label: tx('Ordered'), color: 'bg-malt text-malt-foreground', textColor: 'text-malt', icon: 'lucide:clock', next: 'shipped' },
  shipped: { label: tx('Shipped'), color: 'bg-water text-water-foreground', textColor: 'text-water', icon: 'lucide:truck', next: 'received' },
  received: { label: tx('Received'), color: 'bg-good text-good-foreground', textColor: 'text-good', icon: 'lucide:circle-check', next: null },
  cancelled: { label: tx('Cancelled'), color: 'bg-neutral text-neutral-foreground', textColor: 'text-muted-foreground', icon: 'lucide:triangle-alert', next: null },
}

export const SHOPPING_LIST_PRIORITY: Record<WantedItemPriority, { label: string; color: string; badge: string }> = {
  low: { label: tx('Low'), color: 'text-muted-foreground', badge: 'bg-muted text-muted-foreground' },
  normal: { label: tx('Normal'), color: 'text-neutral', badge: 'bg-neutral/15 text-neutral' },
  high: { label: tx('High'), color: 'text-warn', badge: 'bg-warn/15 text-warn' },
  urgent: { label: tx('Urgent'), color: 'text-destructive', badge: 'bg-bad/15 text-destructive' },
}

/**
 * Add Item's categories. The values are the API's `ItemCategory`
 * (Database/Schemas/stock_ledger.py), which are singular: the dialog sent
 * `fermentables`, `hops` and `consumables`, and the API answered 422 (#581).
 */
export const SHOPPING_LIST_CATEGORIES = [
  { value: 'fermentable', label: tx('Fermentables') },
  { value: 'hop', label: tx('Hops') },
  { value: 'yeast', label: tx('Yeast') },
  { value: 'misc', label: tx('Misc') },
  { value: 'equipment', label: tx('Equipment') },
  { value: 'consumable', label: tx('Consumables') },
  { value: 'other', label: tx('Other') },
]

/**
 * The Status filter: one status, every active item (`all`), or `in_progress`
 * -- ordered and shipped together, which is what the Ordered / Shipped stat
 * card counts (#581).
 */
export type ShoppingListStatusFilter = WantedItemStatus | 'all' | 'in_progress'

/**
 * The status the list asks the API for. The API's own list (no status) is
 * every active item -- wanted, ordered and shipped -- so a filter among those
 * is applied here (`filterWantedItemsByStatus`), and the stat cards go on
 * counting the whole active list. Only received and cancelled items have to
 * be asked for.
 */
export function apiStatusFor(filter: ShoppingListStatusFilter): WantedItemStatus | undefined {
  return filter === 'received' || filter === 'cancelled' ? filter : undefined
}

/** The items the Status filter keeps. */
export function filterWantedItemsByStatus(items: WantedItem[], filter: ShoppingListStatusFilter): WantedItem[] {
  if (filter === 'all') return items
  if (filter === 'in_progress') return items.filter((i) => i.status === 'ordered' || i.status === 'shipped')
  return items.filter((i) => i.status === filter)
}

/**
 * The supplier Select's value for a supplier id. The Select's items carry
 * their value as a string (components/ui/select/SelectItem.vue) and radix
 * compares with `===`, so a numeric id never matched one and a pre-selected
 * supplier showed an empty box (#581). No supplier is '', so the placeholder
 * shows instead of an empty box.
 */
export const supplierSelectValue = (id: number | string | null | undefined): string => (id ? String(id) : '')

/** The supplier id a Select value stands for; 0 for none. */
export const supplierIdFromSelect = (value: unknown): number => {
  const id = Number(value)
  return Number.isInteger(id) && id > 0 ? id : 0
}

/** The units the add and receive dialogs offer, in their order. */
export const SHOPPING_LIST_UNITS = ['g', 'kg', 'oz', 'lb', 'ml', 'L', 'pcs', 'pkg']

/**
 * The units a unit Select offers for a row: the list's, plus the row's own
 * when it is not one of them (an older "pack" row), so the box is never blank.
 */
export function shoppingListUnitChoices(current?: string | null): string[] {
  return current && !SHOPPING_LIST_UNITS.includes(current) ? [...SHOPPING_LIST_UNITS, current] : SHOPPING_LIST_UNITS
}

/** A product as far as the list needs it: its picture and its price. */
export interface ShoppingListProduct extends PricedProduct {
  id?: number
  image_url?: string | null
  image_local_path?: string | null
  currency?: string | null
}

/** Euros the German way; nothing, NaN and 0 show as a dash. */
export function formatShoppingListCurrency(amount?: number | null): string {
  if (amount == null || isNaN(amount) || amount === 0) return '–'
  return new Intl.NumberFormat(uiLocale('de-DE'), { style: 'currency', currency: 'EUR' }).format(amount)
}

export function wantedItemName(item: WantedItem): string {
  return item.custom_name || item.product_name || item.stock_item_name || tx('Unknown Item')
}

/** The search box: name, product, stock item or category, any case. */
export function filterWantedItems(items: WantedItem[], query: string): WantedItem[] {
  let result = [...items]
  if (query) {
    const q = query.toLowerCase()
    result = result.filter(
      (item) =>
        item.custom_name?.toLowerCase().includes(q) ||
        item.product_name?.toLowerCase().includes(q) ||
        item.stock_item_name?.toLowerCase().includes(q) ||
        item.category?.toLowerCase().includes(q)
    )
  }
  return result
}

/**
 * The table's groups. Within a group the items of one order sit together
 * (ordered by reference), and the items with no order come last. By status,
 * the groups follow the workflow.
 */
export function groupWantedItems(items: WantedItem[], groupBy: ShoppingListGroupBy): Record<string, WantedItem[]> {
  if (groupBy === 'none') {
    return { 'All Items': items }
  }

  const groups: Record<string, WantedItem[]> = {}

  for (const item of items) {
    let key: string
    switch (groupBy) {
      case 'status':
        key = SHOPPING_LIST_STATUS[item.status]?.label || item.status
        break
      case 'category':
        key = item.category || tx('Uncategorized')
        break
      case 'supplier':
        key = item.supplier_name || tx('No Supplier')
        break
      default:
        key = tx('All Items')
    }

    if (!groups[key]) groups[key] = []
    groups[key].push(item)
  }

  for (const key of Object.keys(groups)) {
    groups[key].sort((a, b) => {
      const ra = a.order_reference ?? ''
      const rb = b.order_reference ?? ''
      if (ra && !rb) return -1
      if (!ra && rb) return 1
      // One order is one supplier's rows with the reference (#701): two
      // suppliers' orders with the same reference sit one after the other.
      return ra.localeCompare(rb) || String(orderSupplierKey(a.ordered_from_supplier_id))
        .localeCompare(String(orderSupplierKey(b.ordered_from_supplier_id)))
    })
  }

  if (groupBy === 'status') {
    const statusOrder = Object.values(SHOPPING_LIST_STATUS).map((status) => status.label)
    const sorted: Record<string, WantedItem[]> = {}
    for (const status of statusOrder) {
      if (groups[status]) sorted[status] = groups[status]
    }
    return sorted
  }

  return groups
}

/**
 * Can the shopping list delete the row? Not one received into stock: it is
 * the record of a purchase on the stock ledger (#613). A received row with
 * nothing on the ledger -- an imported order's, a line received without
 * stock -- can go, as on the order page (#701.3, #715.3).
 */
export const wantedRowDeletable = (item: WantedItem): boolean =>
  item.status !== 'received' || item.on_stock_ledger === false

/**
 * Which order a row is in, for the table's header rows and folding: its
 * supplier and its reference (#701). '' for a row in no order.
 */
export function wantedOrderKey(item: WantedItem): string {
  if (!item.order_reference) return ''
  return `${orderSupplierKey(item.ordered_from_supplier_id)}\u0000${item.order_reference}`
}

/**
 * The order header row: what the group's items of one order add up to. The
 * order is given by one of its rows (its supplier and reference, #701), or,
 * as before, by its reference alone.
 */
export function wantedOrderGroupInfo(groupItems: WantedItem[], order: string | WantedItem) {
  const orderItems = typeof order === 'string'
    ? groupItems.filter((i) => i.order_reference === order)
    : groupItems.filter((i) => inOrder(i, order.order_reference ?? '', orderSupplierKey(order.ordered_from_supplier_id)))
  const totals = orderCostTotals(orderItems)
  return {
    total: orderItems.reduce((s, i) => s + (parseFloat(String(i.order_cost)) || 0), 0),
    // With VAT at each row's own rate (2.1.1); it was a flat 20 % on the total.
    gross: totals.gross,
    count: orderItems.length,
    supplier_name: orderItems[0]?.supplier_name,
    supplier_id: orderItems[0]?.ordered_from_supplier_id,
  }
}

/** True on the first item of an order within its group: it gets the header row. */
export function startsWantedOrder(groupItems: WantedItem[], idx: number): boolean {
  const item = groupItems[idx]
  if (!item?.order_reference) return false
  const before = groupItems[idx - 1]
  return idx === 0 || !before || wantedOrderKey(before) !== wantedOrderKey(item)
}

export function productImageMap(products: ShoppingListProduct[]): Map<number, string> {
  const map = new Map<number, string>()
  for (const p of products) {
    if (p.id && p.image_url) map.set(p.id, p.image_url)
  }
  return map
}

/**
 * The products the rows are linked to, once each, as the API sends them with
 * the rows (#722.1). The pages used to load the first 1000 products of the
 * catalogue and look the rows' products up in them, which missed most of a
 * full scrape: no picture, no catalog price, no pack size for Receive.
 */
export function linkedProductsOf(items: readonly WantedItem[]): ShoppingListProduct[] {
  const byId = new Map<number, ShoppingListProduct>()
  for (const item of items) {
    const p = item.linked_product
    if (p && p.id && !byId.has(p.id)) byId.set(p.id, p)
  }
  return [...byId.values()]
}

/** Each linked product's picture, the stored copy first (#690), by product id. */
export function linkedProductImageMap(
  items: readonly WantedItem[],
  buildUrl: (path: string) => string
): Map<number, string> {
  const map = new Map<number, string>()
  for (const p of linkedProductsOf(items)) {
    const src = productImageSrc(p, buildUrl)
    if (p.id && src) map.set(p.id, src)
  }
  return map
}

export function productIdMap<P extends ShoppingListProduct>(products: P[]): Map<number, P> {
  const map = new Map<number, P>()
  for (const p of products) {
    if (p.id) map.set(p.id, p)
  }
  return map
}

/**
 * A product's pack: "25kg" or "100g" as written, "1 kg" for a bare "1" with
 * `package_unit: "kg"`. The item page's product card added the unit to the
 * size as written and read "/ 100gg" (#600).
 */
export function productPackLabel(p: PricedProduct): string {
  const written = String(p.package_size ?? '').trim()
  if (/^\d+(?:[.,]\d+)?$/.test(written)) return `${written} ${p.package_unit ?? ''}`.trim()
  return written || 'pkg'
}

/**
 * The catalog price of a wanted item's line, and how it was worked out.
 *
 * By the pack, the rule of `estimateWantedCost` (supplierCost.ts) and of the
 * backend's estimate (#589): 5 kg of a 25 kg sack is a fifth of the sack
 * price, 300 g of a 100 g pack three packs, an amount in packs, pieces or no
 * unit that many packs. It used to be price × quantity for kilograms (five
 * sacks) and one pack price for any number of grams. Null when the amount
 * cannot be put in packs, so the backend's estimate counts instead.
 */
export function wantedItemLineCost(
  item: WantedItem,
  productById: Map<number, ShoppingListProduct>
): { total: number; display: string } | null {
  if (!item.product_id) return null
  const p = productById.get(item.product_id)
  if (!p || p.price == null) return null

  const total = estimateWantedCost(p, item.quantity, item.unit)
  if (total == null) return null

  const qty = parseFloat(String(item.quantity)) || 0
  const price = formatShoppingListCurrency(Number(p.price))
  const unit = item.unit || ''
  const amount = `${qty}${unit ? ' ' + unit : ''}`
  if (countsPacks(unit)) return { total, display: `${price} × ${amount}` }
  return { total, display: `${price}/${productPackLabel(p)} × ${amount}` }
}

/** What a line counts for in the totals: the order cost, else the catalog, else the estimate. */
export function wantedItemCostTotal(item: WantedItem, productById: Map<number, ShoppingListProduct>): number {
  const oc = item.order_cost != null ? parseFloat(String(item.order_cost)) : NaN
  if (!isNaN(oc) && oc > 0) return oc
  const line = wantedItemLineCost(item, productById)
  if (line) return line.total
  const ec = item.estimated_cost != null ? parseFloat(String(item.estimated_cost)) : 0
  return isNaN(ec) ? 0 : ec
}

/**
 * The VAT rate a row's totals use, as a fraction (2.1.1).
 *
 * Its own rate when it has one: every row that has left the list since
 * 2.1.1 carries the install's rate from that moment. A row ordered before
 * 2.1.1 has none, and was at the old fixed 20 % default (`LEGACY_VAT_RATE`,
 * as on the Orders pages). A row still wanted gets the install's rate (the
 * Settings page's VAT rate), or none when it has not been set.
 */
export function wantedRowVatRate(item: WantedItem, installRate: number | null): number {
  const own = item.vat_rate === null || item.vat_rate === undefined || item.vat_rate === ''
    ? NaN
    : parseFloat(String(item.vat_rate))
  if (Number.isFinite(own)) return own
  if (item.status === 'wanted' || item.status === 'cancelled') return installRate ?? 0
  return LEGACY_VAT_RATE
}

/**
 * The three stat cards. Received and cancelled items cost nothing more.
 *
 * `installRate` is the install's VAT rate as a fraction, `null` for none
 * (2.1.1). With no rate at all among the items a card says no rate: its
 * `…VatLabel` is null, and the totals with VAT are the totals without.
 */
export function shoppingListStats(
  items: WantedItem[],
  productById: Map<number, ShoppingListProduct>,
  installRate: number | null = null
) {
  const active = items.filter((i) => i.status !== 'received' && i.status !== 'cancelled')
  const wantedItems = active.filter((i) => i.status === 'wanted')
  const orderedItems = active.filter((i) => i.status === 'ordered' || i.status === 'shipped')

  const sum = (rows: WantedItem[]) => {
    let exVat = 0
    let incVat = 0
    const rates = new Set<number>()
    for (const row of rows) {
      const cost = wantedItemCostTotal(row, productById)
      const rate = wantedRowVatRate(row, installRate)
      exVat += cost
      incVat += cost * (1 + rate)
      if (cost && rate > 0) rates.add(Math.round(rate * 10000) / 10000)
    }
    return { exVat, incVat, rates }
  }
  const label = (rates: Set<number>) => (rates.size ? vatLabel([...rates].sort((a, b) => a - b)) : null)

  const wanted = sum(wantedItems)
  const ordered = sum(orderedItems)
  const totalExVat = wanted.exVat + ordered.exVat
  const totalIncVat = wanted.incVat + ordered.incVat

  return {
    total: items.length,
    wanted: wantedItems.length,
    ordered: items.filter((i) => i.status === 'ordered').length,
    shipped: items.filter((i) => i.status === 'shipped').length,
    wantedExVat: wanted.exVat,
    wantedIncVat: wanted.incVat,
    wantedVatLabel: label(wanted.rates),
    orderedExVat: ordered.exVat,
    orderedIncVat: ordered.incVat,
    orderedVatLabel: label(ordered.rates),
    totalEstimated: totalExVat,
    totalIncVat,
    vatAmount: totalIncVat - totalExVat,
    totalVatLabel: label(new Set([...wanted.rates, ...ordered.rates])),
  }
}

/** A stat card's lines under its total: without VAT and the VAT, or none with no rate. */
export function shoppingListVatLines(
  exVat: number,
  incVat: number,
  label: string | null,
  format: (amount: number) => string
): string[] {
  if (!label) return []
  return [tx('excl. VAT: {0}', [format(exVat)]), `${label}: ${format(incVat - exVat)}`]
}

export type ShoppingListStats = ReturnType<typeof shoppingListStats>

// ---------------------------------------------------------------------------
// The dialogs' forms
// ---------------------------------------------------------------------------

export interface NewWantedItemForm {
  custom_name: string
  product_id: number | null
  stock_item_id: number | null
  category: string
  quantity: number
  unit: string
  reason: string
  priority: WantedItemPriority
  estimated_cost: number | null
  notes: string
}

export const emptyNewWantedItem = (): NewWantedItemForm => ({
  custom_name: '',
  product_id: null,
  stock_item_id: null,
  category: '',
  quantity: 1,
  unit: 'g',
  reason: '',
  priority: 'normal',
  estimated_cost: null,
  notes: '',
})

/** Add Item's request body: an empty field is left out. */
export const newWantedItemBody = (form: NewWantedItemForm) => ({
  product_id: form.product_id || undefined,
  stock_item_id: form.stock_item_id || undefined,
  custom_name: form.custom_name || undefined,
  category: form.category || undefined,
  quantity: form.quantity,
  unit: form.unit || undefined,
  reason: form.reason || undefined,
  priority: form.priority,
  estimated_cost: form.estimated_cost || undefined,
  notes: form.notes || undefined,
})

export const emptyOrderForm = (): MarkAsOrderedInput => ({
  supplier_id: 0,
  order_reference: '',
  order_cost: undefined,
  notes: '',
})

export const orderFormFor = (item: WantedItem): MarkAsOrderedInput => ({
  supplier_id: item.ordered_from_supplier_id || 0,
  order_reference: '',
  order_cost: item.estimated_cost || undefined,
  notes: '',
})

export const emptyShipForm = (): MarkAsShippedInput => ({
  tracking_number: '',
  expected_delivery: '',
  notes: '',
})

export const shipFormFor = (item: WantedItem): MarkAsShippedInput => ({
  tracking_number: item.tracking_number || '',
  expected_delivery: item.expected_delivery || '',
  notes: '',
})

export const emptyReceiveForm = (): ReceiveOrderInput => ({
  received_quantity: 0,
  unit: 'g',
  unit_cost: 0,
  lot_number: '',
  expiry_date: '',
  manufacture_date: '',
  storage_location: '',
  stock_item_name: '',
  create_stock_item: true,
  notes: '',
})

/** How the unit Selects spell a unit the product names ("l" is "L"). */
const unitAsListed = (unit: string): string => (unit === 'l' ? 'L' : unit)

/**
 * What receiving a row adds to the stock, as the receive dialogs pre-fill it
 * (#595). A row counted in packs -- "2 pkg", what Add to List stores since
 * #594 -- is packs × pack size in the product's unit: 2 packs of 100 g is
 * 200 g. It pre-filled "2 pkg", so the stock went in as packs unless the
 * brewer changed it. A row with no product, a pack size that is not known,
 * or a product unit the dialogs do not offer keeps the row's own amount.
 */
export function receiveAmountFor(
  item: WantedItem,
  product?: PricedProduct | null
): { quantity: number; unit: string } {
  const own = { quantity: item.quantity, unit: item.unit || 'g' }
  if (!product || normalizeUnit(item.unit) !== 'pkg') return own
  const unit = unitAsListed(normalizeUnit(product.package_unit))
  if (!unit || unit === 'pkg' || !SHOPPING_LIST_UNITS.includes(unit)) return own
  const size = packageSizeIn(product, unit)
  if (size == null || !(size > 0)) return own
  // 3 × 0.1 kg is 0.30000000000000004 kg otherwise.
  return { quantity: Math.round(Number(item.quantity) * size * 1000) / 1000, unit }
}

/**
 * Receive Order's form for a row. `product` is the row's catalogue product,
 * when it has one: a row counted in packs is pre-filled in the product's unit
 * (`receiveAmountFor`), and the order cost is spread over that amount.
 */
export const receiveFormFor = (item: WantedItem, product?: PricedProduct | null): ReceiveOrderInput => {
  const { quantity, unit } = receiveAmountFor(item, product)
  return {
    received_quantity: quantity,
    unit,
    // To 8 places: 11.80 / 200 is 0.059, not 0.059000000000000004 in the box.
    unit_cost: item.order_cost && quantity ? Math.round((item.order_cost / quantity) * 1e8) / 1e8 : 0,
    lot_number: '',
    expiry_date: '',
    manufacture_date: '',
    storage_location: '',
    stock_item_name: wantedItemName(item),
    create_stock_item: !item.stock_item_id,
    notes: '',
  }
}

export interface BulkOrderForm {
  supplier_id: number
  order_reference: string
  notes: string
}

/** Create Order starts with the supplier when every selected item names the same one. */
export const bulkOrderFormFor = (selectedWanted: WantedItem[]): BulkOrderForm => {
  const supplierIds = [
    ...new Set(selectedWanted.map((i) => i.ordered_from_supplier_id).filter((id): id is number => id != null)),
  ]
  return {
    supplier_id: supplierIds.length === 1 ? supplierIds[0] : 0,
    order_reference: '',
    notes: '',
  }
}

export const bulkOrderBody = (form: BulkOrderForm): MarkAsOrderedInput => ({
  supplier_id: form.supplier_id,
  order_reference: form.order_reference || undefined,
  notes: form.notes || undefined,
})

/** One item a bulk order could not mark as ordered, and the API's reason. */
export interface BulkOrderFailure {
  id: number
  name: string
  reason: string
}

const errorStatus = (error: unknown): number | undefined => {
  const status = (error as { status?: unknown } | null)?.status
  return typeof status === 'number' ? status : undefined
}

const errorReason = (error: unknown): string =>
  (error instanceof Error && error.message) || tx('Failed to mark as ordered')

/**
 * What a bulk order's answers add up to (#581): the items now ordered, and
 * the ones that are not with the API's reason. An item answered 409 is no
 * longer wanted -- it was ordered, shipped or received meanwhile -- so it
 * counts as done: sending it again could only be refused again.
 */
export function bulkOrderOutcome(
  items: WantedItem[],
  results: PromiseSettledResult<unknown>[]
): { doneIds: number[]; failures: BulkOrderFailure[] } {
  const doneIds: number[] = []
  const failures: BulkOrderFailure[] = []
  results.forEach((result, idx) => {
    const item = items[idx]
    if (!item) return
    if (result.status === 'fulfilled' || errorStatus(result.reason) === 409) {
      doneIds.push(item.id)
    } else {
      failures.push({ id: item.id, name: wantedItemName(item), reason: errorReason(result.reason) })
    }
  })
  return { doneIds, failures }
}

/** "2 items marked as ordered", "1 item marked as ordered". */
export const itemsMarkedOrdered = (count: number): string =>
  tx('{0} item{1} marked as ordered', [count, count === 1 ? '' : 's'])

/**
 * The order header's total with VAT, or null for an order with no cost
 * (#581). Each row at its own rate since 2.1.1 (`wantedOrderGroupInfo`'s
 * `gross`); it was a flat 20 % on the total without VAT.
 */
export const orderTotalIncVat = (info: { total: number; gross?: number }): number | null =>
  info.total > 0 ? (info.gross ?? info.total) : null

// ── The item page's status timeline (#624) ──────────────────────────────────

/** How a step of the timeline is shown. */
export type WantedTimelineState = 'done' | 'current' | 'skipped' | 'todo'

export interface WantedTimelineStep {
  key: 'wanted' | 'ordered' | 'shipped' | 'received'
  label: string
  icon: string
  state: WantedTimelineState
}

const TIMELINE_STEPS: Array<Omit<WantedTimelineStep, 'state'> & { stamp?: 'ordered_at' | 'shipped_at' | 'received_at' }> = [
  { key: 'wanted', label: tx('Wanted'), icon: 'lucide:shopping-cart' },
  { key: 'ordered', label: tx('Ordered'), icon: 'lucide:clock', stamp: 'ordered_at' },
  { key: 'shipped', label: tx('Shipped'), icon: 'lucide:truck', stamp: 'shipped_at' },
  { key: 'received', label: tx('Received'), icon: 'lucide:circle-check', stamp: 'received_at' },
]

/**
 * The steps an item went through, from its status and its step dates.
 *
 * The timeline used to light every step up to the current one, so an item
 * received straight from the list showed Ordered and Shipped as done. A step
 * before the current one is done only when its date is set (the order steps
 * stamp it); otherwise it was skipped. A cancelled item has no current step:
 * the steps it reached before it was cancelled are done, the rest to do.
 */
export function wantedStatusTimeline(
  item: Pick<WantedItem, 'status' | 'ordered_at' | 'shipped_at' | 'received_at'>,
): WantedTimelineStep[] {
  const current = TIMELINE_STEPS.findIndex((s) => s.key === item.status)
  return TIMELINE_STEPS.map(({ stamp, ...step }, idx) => {
    const reached = idx === 0 || (stamp !== undefined && Boolean(item[stamp]))
    let state: WantedTimelineState
    if (idx === current) state = 'current'
    else if (current === -1) state = reached ? 'done' : 'todo'
    else if (idx < current) state = reached ? 'done' : 'skipped'
    else state = 'todo'
    return { ...step, state }
  })
}
