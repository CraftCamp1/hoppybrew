/**
 * Orders follow-ups (#697, #699, #701).
 *
 * - #697: each order card on the list is a real link to its order.
 * - #699: Edit Order stores '/', '\', '?', '#' and '%' in a new reference as '-'.
 * - #701: orders are grouped by (supplier, reference) and the order page's
 *   address names the supplier, an address from before still works; a
 *   shipping, fee or discount line is marked received without stock; a
 *   received row with nothing on the stock ledger can be deleted; cancelled
 *   orders are shown apart and left out of every total.
 *
 * The totals are pinned on rows shaped like the imported past orders
 * (#688/#700): received rows with VAT, gross and currency and no stock
 * transaction, a foreign-currency order, shipping, fee and discount lines, a
 * row from before #688, and cancelled orders. Fixture shops and amounts only.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'

import { useInventoryLedger, type WantedItem } from '@/composables/useInventoryLedger'
import {
  groupOrders,
  orderListTotals,
  orderPath,
  parseOrderSupplierQuery,
  safeOrderReference,
} from '@/composables/orderList'
import { orderCostTotals, type OrderCostRow } from '@/composables/orderTotals'
import { formatShoppingListCurrency } from '@/composables/shoppingList'
import OrdersPage from '@/pages/inventory/orders/index.vue'
import OrderPage from '@/pages/inventory/orders/[ref].vue'

const slot = { template: '<div><slot /></div>' }
const STUBS = {
  Icon: true,
  NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  Card: slot,
  CardHeader: slot,
  CardTitle: slot,
  CardContent: slot,
  CardDescription: slot,
  Badge: { template: '<span class="badge"><slot /></span>' },
  Button: {
    props: ['disabled'],
    emits: ['click'],
    template: '<button :disabled="disabled" @click="$emit(\'click\')"><slot /></button>',
  },
  Input: {
    props: ['modelValue'],
    emits: ['update:modelValue'],
    template: '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
  },
  Textarea: true,
  Label: slot,
  Checkbox: true,
  Select: slot,
  SelectTrigger: slot,
  SelectValue: true,
  SelectContent: slot,
  SelectItem: slot,
  Dialog: { props: ['open'], template: '<div v-if="open" class="dialog"><slot /></div>' },
  DialogContent: slot,
  DialogHeader: slot,
  DialogTitle: slot,
  DialogDescription: slot,
  DialogFooter: slot,
  Table: slot,
  TableHeader: slot,
  TableBody: slot,
  TableRow: slot,
  TableHead: slot,
  TableCell: slot,
}

// A row as the API gives an imported order's (#688): money as strings.
type ApiRow = WantedItem & {
  vat_rate?: string | null
  order_cost_gross?: string | null
  currency?: string
  original_cost_gross?: string | null
}

let nextId = 1
const imported = (over: Partial<ApiRow>): WantedItem =>
  ({
    id: nextId++,
    custom_name: 'Test line',
    quantity: 1,
    unit: 'pcs',
    priority: 'normal',
    status: 'received',
    category: 'fermentable',
    order_reference: 'T-1001',
    ordered_from_supplier_id: 7,
    supplier_name: 'Test Malt Shop',
    ordered_at: '2021-03-04T12:00:00Z',
    received_at: '2021-03-08T12:00:00Z',
    vat_rate: '0.20',
    currency: 'EUR',
    original_cost_gross: null,
    on_stock_ledger: false,
    created_at: '',
    updated_at: '',
    ...over,
  }) as unknown as WantedItem

/** Shaped like the imports: three past orders, one cancelled, one legacy row, one order still pending. */
function importedFixture(): WantedItem[] {
  nextId = 1
  return [
    // T-1001, Test Malt Shop, EUR at 20 %: 54,30 with VAT.
    imported({ custom_name: 'Pilsner malt', order_cost: '8.75' as unknown as number, order_cost_gross: '10.50' }),
    imported({ custom_name: 'Saaz', category: 'hop', order_cost: '5.75' as unknown as number, order_cost_gross: '6.90' }),
    imported({ custom_name: 'Fermenter', category: 'equipment', order_cost: '24.92' as unknown as number, order_cost_gross: '29.90' }),
    imported({ custom_name: 'Shipping', category: 'shipping', order_cost: '4.08' as unknown as number, order_cost_gross: '4.90' }),
    imported({ custom_name: 'COD fee', category: 'fee', order_cost: '2.58' as unknown as number, order_cost_gross: '3.10' }),
    imported({ custom_name: 'Discount', category: 'discount', order_cost: '-0.83' as unknown as number, order_cost_gross: '-1.00' }),
    // H-77, Test Hungarian Shop, HUF at 27 %.
    imported({
      custom_name: 'Komló', category: 'hop', order_reference: 'H-77', ordered_from_supplier_id: 9,
      supplier_name: 'Test Hungarian Shop', ordered_at: '2023-06-01T12:00:00Z', vat_rate: '0.27',
      currency: 'HUF', order_cost: '7.87' as unknown as number, order_cost_gross: '10.00', original_cost_gross: '4000.00',
    }),
    imported({
      custom_name: 'Szállítás', category: 'shipping', order_reference: 'H-77', ordered_from_supplier_id: 9,
      supplier_name: 'Test Hungarian Shop', ordered_at: '2023-06-01T12:00:00Z', vat_rate: '0.27',
      currency: 'HUF', order_cost: '3.94' as unknown as number, order_cost_gross: '5.00', original_cost_gross: '2000.00',
    }),
    // L-5, a row from before #688: no rate (20 %), no gross.
    imported({
      custom_name: 'Old yeast', category: 'yeast', order_reference: 'L-5', ordered_at: '2022-01-10T12:00:00Z',
      vat_rate: null, order_cost_gross: null, order_cost: 4 as unknown as number,
    }),
    // P-9, still on its way.
    imported({
      custom_name: 'New hops', category: 'hop', order_reference: 'P-9', status: 'shipped', received_at: undefined,
      ordered_at: '2026-12-01T12:00:00Z', order_cost: '10.00' as unknown as number, order_cost_gross: '12.00',
    }),
    // C-3, cancelled: stored, never spent.
    imported({
      custom_name: 'Never came', category: 'misc', order_reference: 'C-3', status: 'cancelled', received_at: undefined,
      ordered_at: '2024-02-02T12:00:00Z', order_cost: '50.00' as unknown as number, order_cost_gross: '60.00',
    }),
  ]
}

/**
 * The Orders list's totals as they were worked out before #701: rows
 * grouped by reference alone, cancelled rows never fetched.
 */
function totalsBefore701(rows: WantedItem[]) {
  const fetched = rows.filter((r) => r.status !== 'cancelled')
  const groups = new Map<string, WantedItem[]>()
  for (const item of fetched) {
    if (!item.order_reference) continue
    if (!groups.has(item.order_reference)) groups.set(item.order_reference, [])
    groups.get(item.order_reference)!.push(item)
  }
  const orders = [...groups.values()].map((items) => ({
    items,
    received: items.every((i) => i.status === 'received'),
  }))
  const sum = (pick: (o: { received: boolean }) => boolean) =>
    orderCostTotals(orders.filter(pick).flatMap((o) => o.items) as OrderCostRow[])
  return {
    count: orders.length,
    pending: sum((o) => !o.received),
    received: sum((o) => o.received),
    total: sum(() => true),
  }
}

let wrapper: VueWrapper | null = null
let rows: WantedItem[] = []
let ledger: Record<string, ReturnType<typeof vi.fn>>
let routeQuery: Record<string, string> = {}
let routeRef = 'T-1001'
let replaced: string[] = []
let confirmAnswer = true

function stubAll() {
  ledger = {
    fetchOrderItems: vi.fn(async (options?: { cancelled?: boolean }) =>
      rows.filter((r) => options?.cancelled || r.status !== 'cancelled').map((r) => ({ ...r }))),
    fetchOrderAttachments: vi.fn(async () => []),
    updateWantedItem: vi.fn(async (id: number, body: Partial<WantedItem>) => {
      const r = rows.find((x) => x.id === id) as WantedItem
      Object.assign(r, Object.fromEntries(Object.entries(body).filter(([, v]) => v !== undefined)))
      return r
    }),
    // Edit Order's rename (#715.2): the rows and their files in one request.
    renameOrder: vi.fn(async (reference: string, supplierId: number | null, newReference: string) => {
      const stored = safeOrderReference(newReference)
      for (const r of rows) {
        if (r.order_reference === reference && (r.ordered_from_supplier_id ?? null) === supplierId) r.order_reference = stored
      }
      return { order_reference: stored, supplier_id: supplierId, rows: 1, attachments: 0, attachments_kept: false }
    }),
    receiveWithoutStock: vi.fn(async (id: number) => {
      const r = rows.find((x) => x.id === id) as WantedItem
      r.status = 'received'
      return r
    }),
    deleteWantedItem: vi.fn(async (id: number) => {
      rows = rows.filter((x) => x.id !== id)
    }),
    markAsShipped: vi.fn(),
    receiveOrder: vi.fn(),
  }
  vi.stubGlobal('useInventoryLedger', () => ledger)
  vi.stubGlobal('useRoute', () => ({ params: { ref: encodeURIComponent(routeRef) }, query: routeQuery }))
  vi.stubGlobal('useRouter', () => ({ push: vi.fn(), replace: (to: string) => replaced.push(to) }))
  vi.stubGlobal('confirm', () => confirmAnswer)
}

async function mountPage(page: typeof OrdersPage | typeof OrderPage) {
  wrapper = mount(page, { global: { stubs: STUBS } })
  await flushPromises()
  await nextTick()
  return wrapper
}

const plain = (text: string) => text.replace(/\s/g, ' ')
const euro = (n: number) => plain(formatShoppingListCurrency(n))
const buttonByText = (w: VueWrapper, text: string) => {
  const found = w.findAll('button').filter((b) => b.text().trim() === text)
  if (!found.length) throw new Error(`no button "${text}"`)
  return found[0]
}

beforeEach(() => {
  ;(globalThis as { clearNuxtState?: () => void }).clearNuxtState?.()
  useState('current-user', () => null).value = { id: 1, username: 'u', role: 'brewer', full_name: 'U' }
  useState<boolean>('current-user-loaded', () => false).value = true
  rows = importedFixture()
  routeQuery = {}
  routeRef = 'T-1001'
  replaced = []
  confirmAnswer = true
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useNuxtApp', () => ({ $toast: { success: vi.fn(), error: vi.fn() } }))
  vi.stubGlobal('useUploadLimits', () => ({ checkUploadSize: vi.fn(async () => null) }))
  vi.stubGlobal('useSupplierScraper', () => ({
    suppliers: ref([{ id: 7, name: 'Test Malt Shop' }, { id: 9, name: 'Test Hungarian Shop' }]),
    products: ref([]),
    fetchSuppliers: vi.fn(async () => []),
    fetchProducts: vi.fn(async () => []),
  }))
  stubAll()
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

// ---------------------------------------------------------------------------
// The totals do not move
// ---------------------------------------------------------------------------

describe('the Orders totals on imported orders', () => {
  it('are what they were before #701, to the cent', () => {
    const before = totalsBefore701(rows)
    const after = orderListTotals(groupOrders(rows))
    expect(after.totalCount).toBe(before.count)
    expect(after.pendingCount + after.receivedCount).toBe(before.count)
    for (const [mine, theirs] of [
      [after.pendingIncVat, before.pending.gross],
      [after.pendingExVat, before.pending.exVat],
      [after.receivedIncVat, before.received.gross],
      [after.receivedExVat, before.received.exVat],
      [after.totalIncVat, before.total.gross],
      [after.totalExVat, before.total.exVat],
    ]) expect(mine).toBeCloseTo(theirs, 9)
    expect(after.totalVatLabel).toBe('VAT 20%–27%')
  })

  it('shows the same three cards, the cancelled order in none of them', async () => {
    const page = await mountPage(OrdersPage)
    expect(ledger.fetchOrderItems).toHaveBeenCalledWith({ cancelled: true })

    const tiles = page.findAll('[data-testid="list-total"]')
    expect(tiles.map((t) => t.get('[data-testid="list-total-count"]').text())).toEqual(['1', '3', '4'])
    // 54,30 + 15,00 + 4,80 received; 12,00 pending; 86,10 in all. Not the 60,00 cancelled.
    expect(tiles.map((t) => plain(t.get('[data-testid="list-total-value"]').text()))).toEqual(
      [euro(12), euro(74.1), euro(86.1)])
    expect(page.get('[data-testid="list-page-count"]').text()).toBe('4 orders')
  })

  it('keeps the total when two shops share a reference, and lists two orders', () => {
    rows.push(imported({
      custom_name: 'Other shop malt', order_reference: 'T-1001', ordered_from_supplier_id: 9,
      supplier_name: 'Test Hungarian Shop', order_cost: '10.00' as unknown as number, order_cost_gross: '12.00',
    }))
    const before = totalsBefore701(rows)
    const orders = groupOrders(rows)
    const after = orderListTotals(orders)
    expect(after.totalIncVat).toBeCloseTo(before.total.gross, 9)
    expect(after.totalExVat).toBeCloseTo(before.total.exVat, 9)
    expect(orders.filter((o) => o.ref === 'T-1001').map((o) => o.supplier_name).sort())
      .toEqual(['Test Hungarian Shop', 'Test Malt Shop'])
    expect(after.totalCount).toBe(before.count + 1)
  })
})

// ---------------------------------------------------------------------------
// #697: the cards are links
// ---------------------------------------------------------------------------

describe('the Orders list', () => {
  it('makes each order a link to its page, naming the supplier (#697, #701)', async () => {
    const page = await mountPage(OrdersPage)
    const links = page.findAll('[data-testid="order-card-link"]')
    expect(links.map((a) => a.element.tagName)).toEqual(['A', 'A', 'A', 'A'])
    expect(links.map((a) => [a.text(), a.attributes('href')])).toEqual([
      ['P-9', '/inventory/orders/P-9?supplier=7'],
      ['H-77', '/inventory/orders/H-77?supplier=9'],
      ['L-5', '/inventory/orders/L-5?supplier=7'],
      ['T-1001', '/inventory/orders/T-1001?supplier=7'],
    ])
  })

  it('lists two shops’ orders with the same reference apart (#701)', async () => {
    rows.push(imported({ order_reference: 'P-9', ordered_from_supplier_id: 9, supplier_name: 'Test Hungarian Shop' }))
    const page = await mountPage(OrdersPage)
    const hrefs = page.findAll('[data-testid="order-card-link"]').map((a) => a.attributes('href'))
    expect(hrefs.filter((h) => h?.includes('/P-9?'))).toEqual(
      expect.arrayContaining(['/inventory/orders/P-9?supplier=7', '/inventory/orders/P-9?supplier=9']))
  })

  it('shows the cancelled orders on request, apart and uncounted (#701)', async () => {
    const page = await mountPage(OrdersPage)
    expect(page.text()).not.toContain('C-3')
    const toggle = page.get('[data-testid="cancelled-orders-toggle"]')
    expect(toggle.text()).toContain('Show cancelled orders (1)')

    await toggle.trigger('click')
    const section = page.get('[data-testid="cancelled-orders"]')
    expect(section.text()).toContain('C-3')
    expect(section.text()).toContain('Cancelled')
    expect(section.text()).toContain('Not counted in the totals')
    expect(section.get('a').attributes('href')).toBe('/inventory/orders/C-3?supplier=7')
    // Still 4 orders, still 86,10.
    expect(page.get('[data-testid="list-page-count"]').text()).toBe('4 orders')
    expect(plain(page.findAll('[data-testid="list-total-value"]')[2].text())).toBe(euro(86.1))
  })

  it('has no cancelled section when nothing is cancelled', async () => {
    rows = rows.filter((r) => r.status !== 'cancelled')
    const page = await mountPage(OrdersPage)
    expect(page.find('[data-testid="cancelled-orders"]').exists()).toBe(false)
  })
})

// ---------------------------------------------------------------------------
// #701: the order page and its address
// ---------------------------------------------------------------------------

describe('one order', () => {
  it('opens from an address with no supplier when one shop has the reference', async () => {
    const page = await mountPage(OrderPage)
    expect(page.text()).toContain('Pilsner malt')
    expect(page.text()).toContain('Test Malt Shop')
  })

  it('asks which order when an old address fits two shops', async () => {
    routeRef = 'P-9'
    rows.push(imported({ custom_name: 'Other P-9', order_reference: 'P-9', ordered_from_supplier_id: 9, supplier_name: 'Test Hungarian Shop' }))
    const page = await mountPage(OrderPage)
    const choices = page.get('[data-testid="order-supplier-choices"]')
    expect(choices.findAll('a').map((a) => [a.text(), a.attributes('href')])).toEqual([
      ['Test Malt Shop', '/inventory/orders/P-9?supplier=7'],
      ['Test Hungarian Shop', '/inventory/orders/P-9?supplier=9'],
    ])
    expect(page.text()).not.toContain('Other P-9')
  })

  it('shows only the named shop’s rows', async () => {
    routeRef = 'P-9'
    routeQuery = { supplier: '9' }
    rows.push(imported({ custom_name: 'Other P-9', order_reference: 'P-9', ordered_from_supplier_id: 9, supplier_name: 'Test Hungarian Shop' }))
    const page = await mountPage(OrderPage)
    expect(page.text()).toContain('Other P-9')
    expect(page.text()).not.toContain('New hops')
  })

  it('shows a cancelled order as cancelled', async () => {
    routeRef = 'C-3'
    routeQuery = { supplier: '7' }
    const page = await mountPage(OrderPage)
    expect(ledger.fetchOrderItems).toHaveBeenCalledWith({ cancelled: true })
    expect(page.text()).toContain('Never came')
    expect(page.findAll('.badge').map((b) => b.text())).toContain('Cancelled')
  })

  it('leaves a cancelled row out of its order’s total', async () => {
    rows.push(imported({ custom_name: 'Dropped line', status: 'cancelled', order_cost: '100.00' as unknown as number, order_cost_gross: '120.00' }))
    routeQuery = { supplier: '7' }
    const page = await mountPage(OrderPage)
    expect(page.text()).toContain('Dropped line')
    expect(plain(page.text())).toContain(euro(54.3))
    expect(plain(page.text())).not.toContain(euro(174.3))
    expect(page.findAll('.badge').map((b) => b.text())).toContain('Received')
  })

  it('marks a fee line received without stock (#701.2)', async () => {
    routeRef = 'P-9'
    rows.push(imported({ custom_name: 'Postage', category: 'shipping', order_reference: 'P-9', status: 'ordered', received_at: undefined }))
    const page = await mountPage(OrderPage)
    const mark = buttonByText(page, 'Mark received')
    // Not for the goods: they are received into stock.
    expect(page.findAll('button').filter((b) => b.text().trim() === 'Mark received')).toHaveLength(1)
    await mark.trigger('click')
    await flushPromises()
    const postage = rows.find((r) => r.custom_name === 'Postage') as WantedItem
    expect(ledger.receiveWithoutStock).toHaveBeenCalledWith(postage.id)
    expect(ledger.receiveOrder).not.toHaveBeenCalled()
  })

  it('offers Delete on an imported received row, not on one in stock (#701.3)', async () => {
    rows = rows.map((r) => (r.custom_name === 'Saaz' ? { ...r, on_stock_ledger: true } : r))
    rows = rows.map((r) => (r.custom_name === 'Fermenter' ? { ...r, on_stock_ledger: undefined } : r))
    const page = await mountPage(OrderPage)
    // Six rows: four with nothing on the ledger, one on it, one the API said nothing of.
    expect(page.findAll('button[title="Delete this row"]')).toHaveLength(4)

    await page.findAll('button[title="Delete this row"]')[0].trigger('click')
    await flushPromises()
    expect(ledger.deleteWantedItem).toHaveBeenCalledWith(1)
    expect(page.text()).not.toContain('Pilsner malt')
  })

  it('keeps the row when Delete is not confirmed', async () => {
    confirmAnswer = false
    const page = await mountPage(OrderPage)
    await page.findAll('button[title="Delete this row"]')[0].trigger('click')
    await flushPromises()
    expect(ledger.deleteWantedItem).not.toHaveBeenCalled()
  })
})

// ---------------------------------------------------------------------------
// #699: Edit Order and an unsafe reference
// ---------------------------------------------------------------------------

describe('Edit Order', () => {
  it('saves a new reference with / \\ ? # % as dashes, and says so first', async () => {
    routeQuery = { supplier: '7' }
    const page = await mountPage(OrderPage)
    await buttonByText(page, 'Edit Order').trigger('click')
    await flushPromises()
    const dialog = page.get('.dialog')
    expect(dialog.find('[data-testid="order-reference-stored-as"]').exists()).toBe(false)

    await dialog.findAll('input')[0].setValue('2021/04#1')
    expect(dialog.get('[data-testid="order-reference-stored-as"]').text()).toContain('2021-04-1')
    await buttonByText(page, 'Save Changes').trigger('click')
    await flushPromises()

    // The new reference goes by the rename (#715.2), which stores the dashes.
    expect(ledger.renameOrder).toHaveBeenCalledWith('T-1001', 7, '2021/04#1')
    expect(rows.filter((r) => r.ordered_from_supplier_id === 7 && r.order_reference === '2021-04-1').length).toBeGreaterThan(0)
    const sent = ledger.updateWantedItem.mock.calls.map((c) => (c[1] as { order_reference?: string }).order_reference)
    expect(sent.every((r) => r === undefined)).toBe(true)
    expect(replaced).toEqual(['/inventory/orders/2021-04-1?supplier=7'])
  })

  it('keeps a reference that is not changed, even one stored with a slash', async () => {
    rows = rows.map((r) => (r.order_reference === 'T-1001' ? { ...r, order_reference: 'T/1001' } : r))
    routeRef = 'T/1001'
    const page = await mountPage(OrderPage)
    await buttonByText(page, 'Edit Order').trigger('click')
    await flushPromises()
    expect(page.get('.dialog').find('[data-testid="order-reference-stored-as"]').exists()).toBe(false)
    await buttonByText(page, 'Save Changes').trigger('click')
    await flushPromises()
    const sent = ledger.updateWantedItem.mock.calls.map((c) => (c[1] as { order_reference?: string }).order_reference)
    expect(sent.length).toBeGreaterThan(0)
    expect(sent.every((r) => r === undefined)).toBe(true)
    expect(ledger.renameOrder).not.toHaveBeenCalled()
    expect(replaced).toEqual([])
  })

  it('moves to the new supplier’s address when the supplier changes', async () => {
    routeQuery = { supplier: '7' }
    const page = await mountPage(OrderPage)
    await buttonByText(page, 'Edit Order').trigger('click')
    await flushPromises()
    // The Select stub has no options to click: set the form as the dialog would.
    const state = (page.vm as unknown as { editForm: { supplier_id: number | null } })
    state.editForm.supplier_id = 9
    await buttonByText(page, 'Save Changes').trigger('click')
    await flushPromises()
    expect(replaced).toEqual(['/inventory/orders/T-1001?supplier=9'])
    expect(page.text()).toContain('Pilsner malt')
  })
})

// ---------------------------------------------------------------------------
// The helpers and the API calls
// ---------------------------------------------------------------------------

describe('orderList helpers', () => {
  it('builds and reads the order page’s address', () => {
    expect(orderPath('ORD A/1', 3)).toBe('/inventory/orders/ORD%20A%2F1?supplier=3')
    expect(orderPath('X', null)).toBe('/inventory/orders/X?supplier=none')
    expect(parseOrderSupplierQuery('12')).toBe(12)
    expect(parseOrderSupplierQuery(['4'])).toBe(4)
    expect(parseOrderSupplierQuery('none')).toBe('none')
    expect(parseOrderSupplierQuery(undefined)).toBeUndefined()
    expect(parseOrderSupplierQuery('abc')).toBeUndefined()
  })

  it('stores / \\ ? # % as dashes, as the API does', () => {
    expect(safeOrderReference('A/B\\C?D#E%F')).toBe('A-B-C-D-E-F')
    expect(safeOrderReference('INV 24-021.270_b')).toBe('INV 24-021.270_b')
    // The regex is global: a second call is not thrown off by the first.
    expect(safeOrderReference('x/y')).toBe('x-y')
  })
})

describe('useInventoryLedger', () => {
  function stubFetch() {
    const urls: Array<[string, string]> = []
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      urls.push([init?.method ?? 'GET', url])
      return { ok: true, status: 200, json: async () => [] }
    }))
    return urls
  }

  it('reads the cancelled rows too when asked', async () => {
    vi.unstubAllGlobals()
    const urls = stubFetch()
    await useInventoryLedger().fetchOrderItems({ cancelled: true })
    expect(urls.map(([, u]) => u.replace(/^.*\/api/, ''))).toEqual([
      '/inventory/wanted',
      '/inventory/wanted?status=received',
      '/inventory/wanted?status=cancelled',
    ])
  })

  it('marks a line received without stock', async () => {
    vi.unstubAllGlobals()
    const urls = stubFetch()
    await useInventoryLedger().receiveWithoutStock(8)
    expect(urls.map(([m, u]) => [m, u.replace(/^.*\/api/, '')])).toEqual([
      ['POST', '/inventory/wanted/8/receive-without-stock'],
    ])
  })
})
