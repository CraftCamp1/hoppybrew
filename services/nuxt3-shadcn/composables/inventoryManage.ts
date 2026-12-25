/**
 * Plain helpers behind Manage Inventory (`pages/inventory/manage.vue`): the
 * category and unit lists, how each transaction type is shown, the query
 * parameters the page understands, the item search, the number/date
 * formatting, and the forms' starting values.
 *
 * Moved out of the page (#66); no state lives here (`useStockCurrency` only
 * reads the app's display currency).
 */
import { calendarDay } from '@/composables/calendarDay'
import { useCurrency } from '@/composables/useCurrency'
import { formatDate, formatDateTime } from '@/lib/dates'
import type {
  AdjustmentInput,
  CreateStockItem,
  PurchaseTransactionInput,
  StockItem,
  UsageTransactionInput,
} from '~/composables/useInventoryLedger'
import { uiLocale, tx } from '@/lib/translate'

// Categories
export const INVENTORY_CATEGORIES = [
  { value: 'fermentable', label: tx('Fermentables'), icon: 'lucide:wheat' },
  { value: 'hop', label: tx('Hops'), icon: 'lucide:leaf' },
  { value: 'yeast', label: tx('Yeast'), icon: 'lucide:circle-dot' },
  { value: 'misc', label: tx('Misc'), icon: 'lucide:flask-conical' },
  { value: 'equipment', label: tx('Equipment'), icon: 'lucide:wrench' },
  { value: 'consumable', label: tx('Consumables'), icon: 'lucide:package' },
  { value: 'other', label: tx('Other'), icon: 'lucide:box' },
]

/** The units every unit picker on the page offers, in this order. */
export const INVENTORY_UNITS = ['g', 'kg', 'oz', 'lb', 'ml', 'L', 'pcs', 'pkg']

// Transaction type display
export const TRANSACTION_TYPES: Record<string, { label: string; color: string; icon: string }> = {
  purchase: { label: tx('Purchase'), color: 'text-good', icon: 'lucide:plus' },
  use: { label: tx('Used'), color: 'text-neutral', icon: 'lucide:minus' },
  sample: { label: tx('Sample'), color: 'text-neutral', icon: 'lucide:minus' },
  waste: { label: tx('Waste'), color: 'text-destructive', icon: 'lucide:minus' },
  adjust_up: { label: tx('Adjustment +'), color: 'text-good', icon: 'lucide:trending-up' },
  adjust_down: { label: tx('Adjustment -'), color: 'text-warn', icon: 'lucide:trending-down' },
  transfer_in: { label: tx('Transfer In'), color: 'text-neutral', icon: 'lucide:plus' },
  transfer_out: { label: tx('Transfer Out'), color: 'text-neutral', icon: 'lucide:minus' },
  return: { label: tx('Return'), color: 'text-neutral', icon: 'lucide:refresh-cw' },
  gift_in: { label: tx('Gift In'), color: 'text-neutral', icon: 'lucide:plus' },
  gift_out: { label: tx('Gift Out'), color: 'text-neutral', icon: 'lucide:minus' },
}

/** `?category=` as the old per-ingredient pages and links spell it. */
export const normalizeCategoryParam = (value: unknown): string | null => {
  const raw = typeof value === 'string' ? value : Array.isArray(value) ? value[0] : ''
  const c = (raw || '').toString().toLowerCase().trim()
  if (!c) return null
  const map: Record<string, string> = {
    fermentables: 'fermentable',
    fermentable: 'fermentable',
    malts: 'fermentable',
    malt: 'fermentable',
    hops: 'hop',
    hop: 'hop',
    yeasts: 'yeast',
    yeast: 'yeast',
    miscs: 'misc',
    misc: 'misc',
  }
  return map[c] || c
}

/** The item search, on top of what the server already filtered. */
export const filterStockItems = (items: StockItem[], searchQuery: string): StockItem[] => {
  let result = [...items]

  if (searchQuery) {
    const q = searchQuery.toLowerCase()
    result = result.filter(item =>
      item.name.toLowerCase().includes(q) ||
      item.category?.toLowerCase().includes(q) ||
      item.subcategory?.toLowerCase().includes(q) ||
      item.storage_location?.toLowerCase().includes(q)
    )
  }

  return result
}

/** Expires within 30 days of `now` (shown in red in the item list). */
export const expiresSoon = (nearestExpiry: string, now = Date.now()) =>
  new Date(nearestExpiry) < new Date(now + 30 * 24 * 60 * 60 * 1000)

// Format helpers
export const formatStockQuantity = (qty?: number, unit?: string) => {
  if (qty === undefined || qty === null) return '–'
  return `${qty.toLocaleString(uiLocale())} ${unit || ''}`
}

/** `useCurrency().formatPrice`: a price in its own currency, shown in the app's. */
export type StockPriceFormatter = (price?: number | null, currency?: string) => string

/** A price in `currency` as it is, unconverted: the default when no formatter is given. */
const formatInOwnCurrency: StockPriceFormatter = (price, currency = 'EUR') =>
  new Intl.NumberFormat(uiLocale('en-US'), { style: 'currency', currency }).format(price ?? 0)

/**
 * A cost or a value. 0 is a price ("€0.00"); only a missing one is "–" (#538:
 * `!amount` made a free item look unpriced).
 *
 * `currency` is the one the amount was recorded in -- a transaction's own;
 * the ledger's averages and totals are in EUR, its base. `formatPrice` is
 * `useCurrency().formatPrice`, so the amount is shown in the currency picked
 * for the app, as the products page shows its prices (#538: it was always
 * EUR). Components use it through `useStockCurrency`.
 */
export const formatStockCurrency = (
  amount?: number | string | null,
  currency?: string | null,
  formatPrice: StockPriceFormatter = formatInOwnCurrency
) => {
  if (amount === undefined || amount === null || amount === '') return '–'
  const value = Number(amount)
  if (!Number.isFinite(value)) return '–'
  return formatPrice(value, currency || 'EUR')
}

/**
 * `formatStockCurrency` in the app's display currency, for the components
 * that show inventory costs. Call it in a component's setup.
 */
export const useStockCurrency = () => {
  const { formatPrice } = useCurrency()
  return (amount?: number | string | null, currency?: string | null) =>
    formatStockCurrency(amount, currency, formatPrice)
}

// Dates as every page prints them (lib/dates, 2.1.1): the browser's locale,
// the month as a word. #776 had pinned these to the batch pages' DD/MM/YYYY,
// because an en-US browser showed MM/DD here beside DD/MM there; now both
// follow the one formatter, so they agree in any locale.
export const formatStockDate = (date?: string) => formatDate(date)

/** "22 Nov 2026, 14:30" (en-GB): the date as above, then the time. */
export const formatStockDateTime = (date?: string) => formatDateTime(date)

// Forms

export const emptyNewItemForm = (): CreateStockItem => ({
  name: '',
  category: 'fermentable',
  subcategory: '',
  default_unit: 'g',
  reorder_point: undefined,
  reorder_quantity: undefined,
  storage_location: '',
  storage_notes: '',
  notes: '',
})

export const emptyPurchaseForm = (): PurchaseTransactionInput => ({
  stock_item_id: 0,
  quantity: 0,
  unit: 'g',
  unit_cost: 0,
  currency: 'EUR',
  supplier_id: undefined,
  supplier_name: '',
  lot_number: '',
  expiry_date: '',
  manufacture_date: '',
  order_reference: '',
  transaction_date: calendarDay(new Date())!,
  notes: '',
})

/** "Purchase" on an item: its usual reorder quantity at its average cost. */
export const purchaseFormFor = (item: StockItem): PurchaseTransactionInput => ({
  stock_item_id: item.id,
  quantity: item.reorder_quantity || 1000,
  unit: item.default_unit,
  unit_cost: item.average_cost || 0,
  currency: 'EUR',
  supplier_id: item.preferred_supplier_id,
  supplier_name: item.supplier_name || '',
  lot_number: '',
  expiry_date: '',
  manufacture_date: '',
  order_reference: '',
  transaction_date: calendarDay(new Date())!,
  notes: '',
})

/**
 * An item just made from a catalog product: an empty purchase, with the
 * preferred supplier's name and currency when that supplier is known.
 */
export const purchaseFormForNewItem = (
  item: StockItem,
  previous: PurchaseTransactionInput,
  suppliers: { id?: number | null; name: string; currency?: string | null }[] | undefined
): PurchaseTransactionInput => {
  const form: PurchaseTransactionInput = {
    ...previous,
    stock_item_id: item.id,
    quantity: 0,
    unit: item.default_unit || 'g',
    unit_cost: 0,
    currency: 'EUR',
    supplier_id: item.preferred_supplier_id,
    supplier_name: '',
    lot_number: '',
    expiry_date: '',
    manufacture_date: '',
    order_reference: '',
    transaction_date: calendarDay(new Date())!,
    notes: '',
  }

  if (item.preferred_supplier_id) {
    const s = suppliers?.find((x) => x.id === item.preferred_supplier_id)
    if (s) {
      form.supplier_name = s.name
      form.currency = s.currency || form.currency
    }
  }
  return form
}

// No batch to start with: the field shows its placeholder, and an empty Batch
// ID is sent as `null` (#538: the 0 it started at was sent, and 404'd).
export const emptyUsageForm = (): UsageTransactionInput => ({
  stock_item_id: 0,
  batch_id: null,
  quantity: 0,
  unit: 'g',
  lot_number: '',
  notes: '',
})

export const usageFormFor = (item: StockItem): UsageTransactionInput => ({
  stock_item_id: item.id,
  batch_id: null,
  quantity: 0,
  unit: item.default_unit,
  lot_number: '',
  notes: '',
})

export const emptyAdjustForm = (): AdjustmentInput => ({
  stock_item_id: 0,
  new_quantity: 0,
  unit: 'g',
  reason: '',
  location: '',
  notes: '',
})

/** "Adjust": starts from what is on hand, where it is kept. */
export const adjustFormFor = (item: StockItem): AdjustmentInput => ({
  stock_item_id: item.id,
  new_quantity: item.current_stock || 0,
  unit: item.current_stock_unit || item.default_unit,
  reason: '',
  location: item.storage_location || '',
  notes: '',
})
