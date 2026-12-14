/**
 * The Orders list (pages/inventory/orders/index.vue): shopping-list rows
 * grouped into orders, and the order page's address.
 *
 * An order is its supplier and its reference together (#701): two shops can
 * both print "1001" on an invoice, and grouping by the reference alone merged
 * them into one order. The order page's address names the supplier as well,
 * `/inventory/orders/{ref}?supplier={id}` (`none` for rows with no
 * supplier); an address with no supplier, from before, still opens the order
 * when only one supplier has that reference.
 *
 * A cancelled row is not money spent (#688's Spending page leaves it out
 * too): an order's status and totals are those of its other rows, and an
 * order whose rows are all cancelled is a cancelled order, listed apart and
 * left out of every total.
 */
import type { WantedItem } from '~/composables/useInventoryLedger'
import { orderStatusOf, type OrderStatus } from '~/composables/orderDetail'
import { orderCostTotals, originalsText, vatLabel, type OrderCostRow } from '~/composables/orderTotals'

/**
 * The characters an order reference cannot have (#699), as the API's
 * `UNSAFE_ORDER_REFERENCE`: the order's page and its attachments are at
 * addresses with the reference in the path.
 */
export const UNSAFE_ORDER_REFERENCE = /[/\\?#%]/g

/** `reference` with each of `/ \ ? # %` as '-', as the API stores it. */
export const safeOrderReference = (reference: string): string =>
  reference.replace(UNSAFE_ORDER_REFERENCE, '-')

/** The `supplier` query value of an order page's address. */
export type OrderSupplierKey = number | 'none'

export const orderSupplierKey = (supplierId: number | null | undefined): OrderSupplierKey =>
  supplierId === null || supplierId === undefined ? 'none' : supplierId

/** The order page of the order with this reference from this supplier. */
export const orderPath = (reference: string, supplierId: number | null | undefined): string =>
  `/inventory/orders/${encodeURIComponent(reference)}?supplier=${orderSupplierKey(supplierId)}`

/**
 * The supplier an order page's `supplier` query names: a supplier id,
 * `'none'`, or `undefined` when the address has none (a link from before
 * #701) or it is not one of these.
 */
export const parseOrderSupplierQuery = (value: unknown): OrderSupplierKey | undefined => {
  const raw = Array.isArray(value) ? value[0] : value
  if (raw === 'none') return 'none'
  if (typeof raw !== 'string' || !/^\d+$/.test(raw)) return undefined
  return Number(raw)
}

/** Does this row belong to the order of `reference` from `supplier`? */
export const inOrder = (item: WantedItem, reference: string, supplier: OrderSupplierKey): boolean =>
  item.order_reference === reference && orderSupplierKey(item.ordered_from_supplier_id) === supplier

export interface VirtualOrder {
  /** Unique per (supplier, reference), for `:key`. */
  key: string
  ref: string
  supplier_id?: number
  supplier_name?: string
  /** The rows that count: all of them but the cancelled ones, or, for a cancelled order, its rows. */
  items: WantedItem[]
  status: OrderStatus
  /** EUR without VAT, and with each row's own VAT rate (#688). */
  total_cost: number
  total_gross: number
  /** "12.700 HUF" when the shop charged in another currency; else ''. */
  original_total: string
  ordered_at?: string
  tracking_number?: string
  expected_delivery?: string
  /** The page of this order. */
  path: string
}

/** The rows with an order reference, as orders, newest first. */
export function groupOrders(rows: readonly WantedItem[]): VirtualOrder[] {
  const groups = new Map<string, WantedItem[]>()
  for (const item of rows) {
    if (!item.order_reference) continue
    const key = `${orderSupplierKey(item.ordered_from_supplier_id)}\u0000${item.order_reference}`
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key)!.push(item)
  }

  return [...groups.entries()]
    .map(([key, all]): VirtualOrder => {
      const live = all.filter(i => i.status !== 'cancelled')
      const items = live.length ? live : all
      const status = orderStatusOf(all)
      const totals = orderCostTotals(items as OrderCostRow[])
      const ref = all[0].order_reference as string
      const supplierId = all[0].ordered_from_supplier_id
      return {
        key,
        ref,
        supplier_id: supplierId,
        supplier_name: all.find(i => i.supplier_name)?.supplier_name,
        items,
        status,
        total_cost: totals.exVat,
        total_gross: totals.gross,
        original_total: originalsText(totals),
        ordered_at: items.map(i => i.ordered_at).filter(Boolean).sort()[0],
        tracking_number: items.find(i => i.tracking_number)?.tracking_number,
        expected_delivery: items.find(i => i.expected_delivery)?.expected_delivery,
        path: orderPath(ref, supplierId),
      }
    })
    .sort((a, b) => (b.ordered_at ?? '').localeCompare(a.ordered_at ?? ''))
}

/**
 * The Pending, Received and Total cards: each row at its own VAT rate
 * (#688; a row from before is 20 %). A cancelled order is in none of them.
 */
export function orderListTotals(orders: readonly VirtualOrder[]) {
  const counted = orders.filter(o => o.status !== 'cancelled')
  const rows = (pick: (o: VirtualOrder) => boolean) =>
    counted.filter(pick).flatMap(o => o.items) as OrderCostRow[]
  const pending = orderCostTotals(rows(o => o.status !== 'received'))
  const received = orderCostTotals(rows(o => o.status === 'received'))
  const total = orderCostTotals(rows(() => true))
  return {
    pendingCount: counted.filter(o => o.status !== 'received').length,
    receivedCount: counted.filter(o => o.status === 'received').length,
    totalCount: counted.length,
    pendingExVat: pending.exVat,
    pendingIncVat: pending.gross,
    pendingVatLabel: vatLabel(pending.rates),
    receivedExVat: received.exVat,
    receivedIncVat: received.gross,
    receivedVatLabel: vatLabel(received.rates),
    totalExVat: total.exVat,
    totalIncVat: total.gross,
    totalVatLabel: vatLabel(total.rates),
  }
}
