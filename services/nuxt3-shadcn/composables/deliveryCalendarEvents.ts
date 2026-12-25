/**
 * The calendar's delivery events (#624), out of `pages/calendar.vue` so the
 * rule can be tested without mounting the page.
 *
 * The calendar read the shopping list's active rows only, so an item dropped
 * off the calendar the moment it was received, an order's count shrank as
 * its items came in, and a delivered order vanished. It now reads received
 * rows too (`fetchOrderItems`, as the Orders pages do) and shows them on the
 * day they came in, as "delivered"; the rows still on their way stay on their
 * expected day. A received row needs no expected date: what came in straight
 * from the list was still a delivery. Cancelled rows are not deliveries.
 */
import type { WantedItem } from '~/composables/useInventoryLedger'
import type { CalendarEvent } from '~/composables/useBrewCalendarEvents'
import { calendarDay } from '~/composables/calendarDay'
import { orderPath, orderSupplierKey } from '~/composables/orderList'
import { tx } from '@/lib/translate'

type DeliveryRow = Pick<
  WantedItem,
  'status' | 'expected_delivery' | 'received_at' | 'order_reference' | 'supplier_name'
> & Partial<Pick<WantedItem, 'ordered_from_supplier_id'>>

/** The day a row's delivery is on the calendar, and whether it came in. */
function deliveryDay(item: DeliveryRow): { date: string; received: boolean } | null {
  if (item.status === 'received') {
    const date = calendarDay(item.received_at) ?? calendarDay(item.expected_delivery)
    return date ? { date, received: true } : null
  }
  if (item.status === 'cancelled') return null
  const date = calendarDay(item.expected_delivery)
  return date ? { date, received: false } : null
}

/**
 * One event per order, day and delivered-or-expected. An order is its
 * supplier and its reference (#701); its link names both (#715.4).
 */
export function buildDeliveryEvents(items: DeliveryRow[]): CalendarEvent[] {
  const groups = new Map<string, { date: string; received: boolean; items: DeliveryRow[] }>()
  for (const item of items) {
    const day = deliveryDay(item)
    if (!day) continue
    const order = item.order_reference ? `${orderSupplierKey(item.ordered_from_supplier_id)}::${item.order_reference}` : ''
    const key = `${day.date}::${day.received ? 'in' : 'due'}::${order}`
    const group = groups.get(key)
    if (group) group.items.push(item)
    else groups.set(key, { ...day, items: [item] })
  }

  const events: CalendarEvent[] = []
  for (const [key, { date, received, items: rows }] of groups) {
    const first = rows[0]
    const ref = first.order_reference
    // A row with no order reference reads "Delivery" while due, "Delivered" once in.
    const name = ref ? tx('Order #{0}', [ref]) : received ? tx('Delivered') : tx('Delivery')
    const count = tx('{0} item{1}', [rows.length, rows.length !== 1 ? 's' : ''])
    events.push({
      id: `delivery-${key}`,
      date,
      type: 'delivery',
      title: received && ref ? tx('{0} delivered', [name]) : name,
      subtitle: `${count}${first.supplier_name ? ` · ${first.supplier_name}` : ''}`,
      // Orange either way, as in the legend; the title says it came in.
      bgClass: 'bg-water',
      dotClass: 'bg-water',
      link: ref ? orderPath(ref, first.ordered_from_supplier_id ?? null) : '/inventory/shopping-list',
    })
  }
  return events
}
