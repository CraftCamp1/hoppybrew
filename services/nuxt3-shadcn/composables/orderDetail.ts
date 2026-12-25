/**
 * The pure parts of the order page (pages/inventory/orders/[ref].vue): the
 * order's status from its rows, the status badges, the step back a row can
 * take, and how amounts, dates and files read.
 *
 * Extracted from the page (#66); its state and actions are in
 * useOrderDetail.ts.
 */
import type { WantedItem, WantedItemStatus } from '~/composables/useInventoryLedger'
import { plural } from '~/lib/plural'
import { formatDate } from '~/lib/dates'
import { tx, uiLocale } from '@/lib/translate'

export interface OrderAttachment {
    id: number; order_reference: string; filename: string
    mime_type?: string; file_size?: number; category?: string
    description?: string; created_at?: string; download_url?: string
}

export type OrderStatus = 'ordered' | 'partially_shipped' | 'shipped' | 'received' | 'cancelled'

/**
 * The order as a whole: received when every row is, shipped when every row is
 * shipped or received. A cancelled row does not count (#701), and an order
 * whose rows are all cancelled is cancelled.
 */
export function orderStatusOf(rows: WantedItem[]): OrderStatus {
    if (!rows.length) return 'ordered'
    const items = rows.filter(i => i.status !== 'cancelled')
    if (!items.length) return 'cancelled'
    const allReceived = items.every(i => i.status === 'received')
    const allShippedOrReceived = items.every(i => i.status === 'shipped' || i.status === 'received')
    const anyShipped = items.some(i => i.status === 'shipped' || i.status === 'received')
    if (allReceived) return 'received'
    if (allShippedOrReceived) return 'shipped'
    if (anyShipped) return 'partially_shipped'
    return 'ordered'
}

export const orderItemName = (item: WantedItem) =>
    item.custom_name || item.product_name || item.stock_item_name || tx('Unknown Item')

export const ORDER_STATUS_CONFIG = {
    ordered:           { label: tx('Ordered'),           color: 'bg-malt text-malt-foreground', icon: 'lucide:clock' },
    partially_shipped: { label: tx('Partially Shipped'), color: 'bg-water text-water-foreground', icon: 'lucide:truck' },
    shipped:           { label: tx('Shipped'),            color: 'bg-water text-water-foreground', icon: 'lucide:truck' },
    received:          { label: tx('Received'),           color: 'bg-good text-good-foreground',  icon: 'lucide:circle-check' },
    cancelled:         { label: tx('Cancelled'),          color: 'bg-neutral text-neutral-foreground',   icon: 'lucide:circle-x' },
}

/**
 * The order lines that are not goods (#701.2), as the API's
 * `NON_STOCK_CATEGORIES`: they are marked received without a stock item.
 */
export const NON_STOCK_CATEGORIES: ReadonlySet<string> = new Set(['shipping', 'fee', 'discount', 'refund'])

export const isNonStockLine = (item: WantedItem) => NON_STOCK_CATEGORIES.has(item.category ?? '')

/**
 * Does the order page offer Delete on the row (#701.3)? For a row that is
 * done with and has nothing on the stock ledger: received with no stock
 * transaction (an imported order's rows, a line received without stock), or
 * cancelled. A received row the API has not said so of counts as on the
 * ledger. An active row is removed from the shopping list, as before.
 */
export const orderRowDeletable = (item: WantedItem) =>
    item.status === 'received' ? item.on_stock_ledger === false : item.status === 'cancelled'

export const ORDER_ITEM_STATUS_CONFIG = {
    wanted:    { label: tx('Wanted'),    color: 'bg-neutral text-neutral-foreground',   icon: 'lucide:package' },
    ordered:   { label: tx('Ordered'),   color: 'bg-malt text-malt-foreground', icon: 'lucide:clock' },
    shipped:   { label: tx('Shipped'),   color: 'bg-water text-water-foreground', icon: 'lucide:truck' },
    received:  { label: tx('Received'),  color: 'bg-good text-good-foreground',  icon: 'lucide:circle-check' },
    cancelled: { label: tx('Cancelled'), color: 'bg-neutral text-neutral-foreground',   icon: 'lucide:triangle-alert' },
}

// "all 2 items", "the 1 item" (#600: "all 1 items").
export const orderAllOf = (count: number, noun: string) => tx(count === 1 ? 'the {0}' : 'all {0}', [plural(count, noun)])

/** The Mark Order as Shipped dialog's description. */
export function orderShipDialogText(count: number) {
    const what = orderAllOf(count, 'ordered item')
    return tx('{0}{1} will be marked as shipped', [what.charAt(0).toUpperCase(), what.slice(1)])
}

// ── Revert status ─────────────────────────────────────────────────────────────
// Not from received (#613): the purchase is on the stock ledger, and a row
// put back to shipped could be received a second time (twice the stock) or
// deleted, which takes it out of this order. The page shows received rows
// since #613, so the button would have been in reach.
export const ORDER_PREV_STATUS: Partial<Record<WantedItemStatus, WantedItemStatus>> = {
    shipped: 'ordered',
    ordered: 'wanted',
}

export const orderFileIcon = (mime?: string) => {
    if (!mime) return 'lucide:file-text'
    if (mime.startsWith('image/')) return 'lucide:image'
    return 'lucide:file-text'
}

export const formatOrderBytes = (bytes?: number) => {
    if (!bytes) return ''
    if (bytes < 1024) return `${bytes} B`
    if (bytes < 1024 * 1024) return tx('{0} KB', [(bytes / 1024).toFixed(1)])
    return tx('{0} MB', [(bytes / (1024 * 1024)).toFixed(1)])
}

export const formatOrderCurrency = (amount?: number | null) => {
    if (!amount || isNaN(amount)) return '–'
    return new Intl.NumberFormat(uiLocale('de-DE'), { style: 'currency', currency: 'EUR' }).format(amount)
}

/** The app's one date format, in the browser's locale (lib/dates). */
export const formatOrderDate = (date?: string) => formatDate(date)
