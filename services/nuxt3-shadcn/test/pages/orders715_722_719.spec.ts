/**
 * Orders round 6 (#715 items 2-5, #722 item 1, #719 items 2, 3, 4, 6, 10).
 *
 * - #715.2: Edit Order renames an order in one request that takes its
 *   attachments along (`renameOrder`), then saves the other fields per row.
 * - #715.3: the shopping-list item page offers Delete on a received row with
 *   nothing on the stock ledger, and marks a shipping or fee line received
 *   without making a stock item of it, as the order page does.
 * - #715.4: the shopping list, the calendar and an inventory item link to an
 *   order with its supplier (`?supplier=`), the reference encoded.
 * - #715.5: Back and Forward between two suppliers' orders with the same
 *   reference load the other order.
 * - #722.1: the pages take a row's product from the row (`linked_product`),
 *   not from the first 1000 products of the catalogue.
 * - #719: the attachment drop zones take a drop and are buttons; a product's
 *   price shows in its own currency; the order's Cost column says excl. VAT;
 *   the shopping list's order toggle has a label.
 *
 * The Orders totals are pinned to the cent. Fixture shops and amounts only.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, reactive, ref } from 'vue'

import type { WantedItem } from '@/composables/useInventoryLedger'
import { buildDeliveryEvents } from '@/composables/deliveryCalendarEvents'
import { formatShoppingListCurrency, startsWantedOrder, wantedOrderGroupInfo, wantedOrderKey } from '@/composables/shoppingList'
import ShoppingListGroupTable from '@/components/inventory/shopping-list/ShoppingListGroupTable.vue'
import InventoryItemDetail from '@/components/inventory/InventoryItemDetail.vue'
import OrdersPage from '@/pages/inventory/orders/index.vue'
import OrderPage from '@/pages/inventory/orders/[ref].vue'
import ItemPage from '@/pages/inventory/shopping-list/[id].vue'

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
  Alert: slot,
  AlertTitle: slot,
  AlertDescription: slot,
  Button: {
    props: ['disabled', 'title'],
    emits: ['click'],
    template: '<button :disabled="disabled" :title="title" @click="$emit(\'click\')"><slot /></button>',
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
  TableHead: { template: '<div class="th"><slot /></div>' },
  TableCell: slot,
}

let nextId = 1
const line = (over: Partial<WantedItem> & Record<string, unknown>): WantedItem =>
  ({
    id: nextId++,
    custom_name: 'Test line',
    quantity: 1,
    unit: 'pcs',
    priority: 'normal',
    status: 'ordered',
    category: 'fermentable',
    order_reference: 'T-1001',
    ordered_from_supplier_id: 7,
    supplier_name: 'Test Malt Shop',
    ordered_at: '2026-11-04T12:00:00Z',
    vat_rate: '0.20',
    currency: 'EUR',
    on_stock_ledger: false,
    created_at: '',
    updated_at: '',
    ...over,
  }) as unknown as WantedItem

/** A product past the first 1000 of the catalogue: the pages never had it. */
const FAR_PRODUCT = {
  id: 8123,
  name: 'Test Pils Malt 5 kg',
  category: 'malt',
  price: 3490,
  currency: 'HUF',
  package_size: '5kg',
  package_unit: 'kg',
  package_size_value: 5,
  image_url: 'https://shop.example/pils.jpg',
  image_local_path: 'products/ab/abc123.jpg',
}

let wrapper: VueWrapper | null = null
let rows: WantedItem[] = []
let ledger: Record<string, ReturnType<typeof vi.fn>>
let route: { params: Record<string, string>; query: Record<string, string> }
let replaced: string[] = []
let toast: { success: ReturnType<typeof vi.fn>; error: ReturnType<typeof vi.fn> }
let fetchProducts: ReturnType<typeof vi.fn>

function stubLedger() {
  ledger = {
    fetchOrderItems: vi.fn(async () => rows.map((r) => ({ ...r }))),
    fetchOrderAttachments: vi.fn(async () => []),
    fetchWantedItem: vi.fn(async (id: number) => ({ ...(rows.find((r) => r.id === id) as WantedItem) })),
    updateWantedItem: vi.fn(async (id: number, body: Partial<WantedItem>) => {
      const r = rows.find((x) => x.id === id) as WantedItem
      Object.assign(r, Object.fromEntries(Object.entries(body).filter(([, v]) => v !== undefined)))
      return { ...r }
    }),
    renameOrder: vi.fn(async (reference: string, supplierId: number | null, newReference: string) => {
      const safe = newReference.replace(/[/\\?#%]/g, '-').trim()
      for (const r of rows) {
        if (r.order_reference === reference && (r.ordered_from_supplier_id ?? null) === supplierId) r.order_reference = safe
      }
      return { order_reference: safe, supplier_id: supplierId, rows: 2, attachments: 1, attachments_kept: false }
    }),
    receiveWithoutStock: vi.fn(async (id: number) => {
      const r = rows.find((x) => x.id === id) as WantedItem
      r.status = 'received'
      return { ...r }
    }),
    receiveOrder: vi.fn(),
    markAsShipped: vi.fn(),
    deleteWantedItem: vi.fn(async () => {}),
    uploadOrderAttachment: vi.fn(async () => ({})),
  }
  vi.stubGlobal('useInventoryLedger', () => ledger)
}

async function mountPage(page: unknown) {
  wrapper = mount(page as typeof OrderPage, { global: { stubs: STUBS } })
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
  nextId = 1
  rows = []
  route = reactive({ params: { ref: 'T-1001' }, query: { supplier: '7' } })
  replaced = []
  toast = { success: vi.fn(), error: vi.fn() }
  fetchProducts = vi.fn(async () => [])
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useNuxtApp', () => ({ $toast: toast }))
  vi.stubGlobal('useUploadLimits', () => ({ checkUploadSize: vi.fn(async () => null) }))
  vi.stubGlobal('useSupplierScraper', () => ({
    suppliers: ref([{ id: 7, name: 'Test Malt Shop' }, { id: 9, name: 'Test Hungarian Shop' }]),
    products: ref([]),
    fetchSuppliers: vi.fn(async () => []),
    fetchProducts,
  }))
  vi.stubGlobal('useApiConfig', () => ({ buildUrl: (path: string) => `https://api.example${path}` }))
  vi.stubGlobal('useRoute', () => route)
  vi.stubGlobal('useRouter', () => ({ push: vi.fn(), replace: (to: string) => replaced.push(to) }))
  vi.stubGlobal('confirm', () => true)
  stubLedger()
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

// ---------------------------------------------------------------------------
// The Orders totals stay to the cent
// ---------------------------------------------------------------------------

describe('the Orders totals', () => {
  it('are the same to the cent, with products the catalogue list never had', async () => {
    rows = [
      line({ custom_name: 'Pils', product_id: 8123, linked_product: FAR_PRODUCT, order_cost: 8.75, order_cost_gross: '10.50', status: 'received' }),
      line({ custom_name: 'Saaz', category: 'hop', order_cost: 5.75, order_cost_gross: '6.90', status: 'received' }),
      line({ custom_name: 'Shipping', category: 'shipping', order_cost: 4.08, order_cost_gross: '4.90', status: 'received' }),
      line({
        custom_name: 'Komló', category: 'hop', order_reference: 'H-77', ordered_from_supplier_id: 9,
        supplier_name: 'Test Hungarian Shop', vat_rate: '0.27', currency: 'HUF',
        order_cost: 7.87, order_cost_gross: '10.00', original_cost_gross: '4000.00',
      }),
      line({ custom_name: 'Old yeast', order_reference: 'L-5', vat_rate: null, order_cost: 4 }),
      line({ custom_name: 'Never came', order_reference: 'C-3', status: 'cancelled', order_cost: 50.00, order_cost_gross: '60.00' }),
    ]
    const page = await mountPage(OrdersPage)
    expect(fetchProducts).not.toHaveBeenCalled()
    const tiles = page.findAll('[data-testid="list-total"]')
    expect(tiles.map((t) => t.get('[data-testid="list-total-count"]').text())).toEqual(['2', '1', '3'])
    // Pending 10,00 + 4,80; received 10,50 + 6,90 + 4,90; not the cancelled 60,00.
    expect(tiles.map((t) => plain(t.get('[data-testid="list-total-value"]').text()))).toEqual(
      [euro(14.8), euro(22.3), euro(37.1)])
    // The far product's stored picture, from the row.
    expect(page.find('img[src="https://api.example/supplier-products/8123/image?v=abc123"]').exists()).toBe(true)
  })
})

// ---------------------------------------------------------------------------
// The order page
// ---------------------------------------------------------------------------

describe('one order', () => {
  beforeEach(() => {
    rows = [
      line({ custom_name: 'Pils', product_id: 8123, linked_product: FAR_PRODUCT, status: 'shipped', quantity: 2, unit: 'pkg', order_cost: 20 }),
      line({ custom_name: 'Saaz', category: 'hop', order_cost: 5 }),
      line({ custom_name: 'Other shop', ordered_from_supplier_id: 9, supplier_name: 'Test Hungarian Shop', order_cost: 99 }),
    ]
  })

  it('takes the product from the row, for the picture and Receive (#722.1)', async () => {
    const page = await mountPage(OrderPage)
    expect(fetchProducts).not.toHaveBeenCalled()
    expect(page.find('img[src="https://api.example/supplier-products/8123/image?v=abc123"]').exists()).toBe(true)
    await buttonByText(page, 'Receive').trigger('click')
    await flushPromises()
    // Two 5 kg packs: 10 kg.
    const inputs = page.get('.dialog').findAll('input')
    expect((inputs[0].element as HTMLInputElement).value).toBe('10')
  })

  it('says the Cost column is without VAT (#719.4)', async () => {
    const page = await mountPage(OrderPage)
    expect(page.findAll('.th').map((h) => h.text())).toContain('Cost excl. VAT')
  })

  it('renames in one request that takes the files along, then saves the rest (#715.2)', async () => {
    const page = await mountPage(OrderPage)
    await buttonByText(page, 'Edit Order').trigger('click')
    await flushPromises()
    const inputs = page.get('.dialog').findAll('input')
    await inputs[0].setValue('T 2026/07')
    await inputs[1].setValue('TRK-9')
    await buttonByText(page, 'Save Changes').trigger('click')
    await flushPromises()

    expect(ledger.renameOrder).toHaveBeenCalledWith('T-1001', 7, 'T 2026/07')
    // The rename came first; the rows were then saved without a reference.
    expect(ledger.renameOrder.mock.invocationCallOrder[0]).toBeLessThan(ledger.updateWantedItem.mock.invocationCallOrder[0])
    for (const [, body] of ledger.updateWantedItem.mock.calls) {
      expect(body).not.toHaveProperty('order_reference')
      expect(body.tracking_number).toBe('TRK-9')
    }
    expect(ledger.updateWantedItem.mock.calls.map(([id]) => id)).toEqual([1, 2])
    expect(replaced).toEqual(['/inventory/orders/T%202026-07?supplier=7'])
    // The other shop's row kept its reference.
    expect(rows.find((r) => r.custom_name === 'Other shop')?.order_reference).toBe('T-1001')
    expect(ledger.fetchOrderAttachments).toHaveBeenLastCalledWith('T 2026-07')
    expect(toast.success).toHaveBeenCalledWith('Order updated')
  })

  it('says when the files stayed with a reference another shop still has', async () => {
    ledger.renameOrder.mockResolvedValueOnce({ order_reference: 'NEW', supplier_id: 7, rows: 2, attachments: 0, attachments_kept: true })
    const page = await mountPage(OrderPage)
    await buttonByText(page, 'Edit Order').trigger('click')
    await flushPromises()
    await page.get('.dialog').findAll('input')[0].setValue('NEW')
    await buttonByText(page, 'Save Changes').trigger('click')
    await flushPromises()
    expect(toast.success).toHaveBeenCalledWith(
      "Order updated. Its files stay under T-1001: another supplier's order has that reference too.")
  })

  it('saves nothing else when the rename is refused', async () => {
    ledger.renameOrder.mockRejectedValueOnce(new Error('Order not found'))
    const page = await mountPage(OrderPage)
    await buttonByText(page, 'Edit Order').trigger('click')
    await flushPromises()
    await page.get('.dialog').findAll('input')[0].setValue('NEW')
    await buttonByText(page, 'Save Changes').trigger('click')
    await flushPromises()
    expect(ledger.updateWantedItem).not.toHaveBeenCalled()
    expect(toast.error).toHaveBeenCalledWith('Order not found')
    expect(page.find('.dialog').exists()).toBe(true)
  })

  it('does not call the rename when the reference is unchanged', async () => {
    const page = await mountPage(OrderPage)
    await buttonByText(page, 'Edit Order').trigger('click')
    await flushPromises()
    await buttonByText(page, 'Save Changes').trigger('click')
    await flushPromises()
    expect(ledger.renameOrder).not.toHaveBeenCalled()
    expect(ledger.updateWantedItem).toHaveBeenCalledTimes(2)
  })

  it('loads the other order on Back or Forward to the same reference (#715.5)', async () => {
    const page = await mountPage(OrderPage)
    expect(page.text()).toContain('Saaz')
    expect(page.text()).not.toContain('Other shop')

    route.query = { supplier: '9' }
    await flushPromises()
    await nextTick()
    expect(page.text()).toContain('Other shop')
    expect(page.text()).not.toContain('Saaz')

    route.query = { supplier: '7' }
    await flushPromises()
    await nextTick()
    expect(page.text()).toContain('Saaz')
    expect(ledger.fetchOrderItems).toHaveBeenCalledTimes(3)
  })

  it('uploads files dropped on the drop zone, which is a button (#719.2)', async () => {
    const page = await mountPage(OrderPage)
    const zone = page.get('[data-testid="order-attachment-drop"]')
    expect(zone.element.tagName).toBe('BUTTON')
    expect(zone.attributes('type')).toBe('button')
    const files = [
      new File(['%PDF'], 'invoice.pdf', { type: 'application/pdf' }),
      new File(['jpg'], 'box.jpg', { type: 'image/jpeg' }),
    ]
    await zone.trigger('dragover', { dataTransfer: { files: [], dropEffect: 'none' } })
    expect(zone.classes()).toContain('border-primary')
    await zone.trigger('drop', { dataTransfer: { files } })
    await flushPromises()
    expect(ledger.uploadOrderAttachment.mock.calls.map(([ref, file]) => [ref, (file as File).name])).toEqual([
      ['T-1001', 'invoice.pdf'],
      ['T-1001', 'box.jpg'],
    ])
    expect(toast.success).toHaveBeenCalledWith('invoice.pdf attached')
    expect(toast.success).toHaveBeenCalledWith('box.jpg attached')
  })

  it('opens the file box from the drop zone with the keyboard (#719.2)', async () => {
    const page = await mountPage(OrderPage)
    const input = page.get('input[type="file"]').element as HTMLInputElement
    const clicks: number[] = []
    input.click = () => clicks.push(1)
    // A native button turns Enter and Space into a click.
    await page.get('[data-testid="order-attachment-drop"]').trigger('click')
    expect(clicks).toHaveLength(1)
  })
})

// ---------------------------------------------------------------------------
// The shopping-list item page
// ---------------------------------------------------------------------------

describe('the shopping-list item page', () => {
  const open = async (over: Partial<WantedItem> & Record<string, unknown>) => {
    rows = [line({ id: 7, ...over })]
    route.params = { id: '7' }
    route.query = {}
    return await mountPage(ItemPage)
  }

  it('shows a product price in the product’s currency (#719.3)', async () => {
    const page = await open({ product_id: 8123, linked_product: FAR_PRODUCT, status: 'wanted', order_reference: undefined })
    expect(fetchProducts).not.toHaveBeenCalled()
    expect(plain(page.get('[data-testid="shopping-list-item-product-price"]').text())).toContain('3.490 HUF')
    expect(page.text()).not.toContain('3.490,00 €')
    expect(page.find('img[src="https://api.example/supplier-products/8123/image?v=abc123"]').exists()).toBe(true)
  })

  it('offers Delete on a received row with nothing on the stock ledger (#715.3)', async () => {
    const page = await open({ status: 'received', on_stock_ledger: false })
    expect(page.find('button[title="Remove from shopping list"]').exists()).toBe(true)
    expect(page.text()).not.toContain('it cannot be deleted')
  })

  it('keeps Delete off a row received into stock', async () => {
    const page = await open({ status: 'received', on_stock_ledger: true })
    expect(page.find('button[title="Remove from shopping list"]').exists()).toBe(false)
    expect(page.text()).toContain('it cannot be deleted')
  })

  it.each(['shipping', 'fee', 'discount', 'refund'])(
    'marks a %s line received without a stock item (#715.3)', async (category) => {
      const page = await open({ category, status: 'shipped', custom_name: 'Postage' })
      expect(page.find('[data-testid="shopping-list-item-mark-received"]').exists()).toBe(true)
      expect(page.text()).not.toContain('Receive & Add to Inventory')
      await buttonByText(page, 'Mark received').trigger('click')
      await flushPromises()
      expect(ledger.receiveWithoutStock).toHaveBeenCalledWith(7)
      expect(ledger.receiveOrder).not.toHaveBeenCalled()
      expect(page.text()).toContain('Received')
    })

  it('still receives goods into stock', async () => {
    const page = await open({ category: 'hop', status: 'shipped' })
    expect(page.find('[data-testid="shopping-list-item-mark-received"]').exists()).toBe(false)
    expect(page.text()).toContain('Receive & Add to Inventory')
  })
})

// ---------------------------------------------------------------------------
// Links to an order name its supplier (#715.4)
// ---------------------------------------------------------------------------

describe('links to an order', () => {
  const tableProps = (groupItems: WantedItem[]) => ({
    groupName: 'Ordered',
    groupItems,
    groupBy: 'none' as const,
    allSelected: false,
    indeterminate: false,
    isSelected: () => false,
    isOrderCollapsed: () => false,
    getItemImage: () => null,
    getItemLineCost: () => null,
  })

  it('the shopping list opens the order with its supplier, one header per shop', async () => {
    const items = [
      line({ custom_name: 'A', order_reference: 'R/1', ordered_from_supplier_id: 7, order_cost: 10 }),
      line({ custom_name: 'B', order_reference: 'R/1', ordered_from_supplier_id: 9, supplier_name: 'Test Hungarian Shop', order_cost: 5 }),
      line({ custom_name: 'C', order_reference: 'R/1', ordered_from_supplier_id: 7, order_cost: 1 }),
    ]
    // Sorted as groupWantedItems sorts them: one shop's rows together.
    const sorted = [items[0], items[2], items[1]]
    expect(sorted.map((_, i) => startsWantedOrder(sorted, i))).toEqual([true, false, true])
    expect(wantedOrderGroupInfo(sorted, items[0])).toMatchObject({ total: 11, count: 2 })
    expect(wantedOrderKey(items[0])).not.toBe(wantedOrderKey(items[1]))

    const table = mount(ShoppingListGroupTable, { props: tableProps(sorted), global: { stubs: STUBS } })
    const toggles = table.findAll('button[aria-label]').filter((b) => b.attributes('aria-label')?.includes('order R/1'))
    expect(toggles.map((b) => [b.attributes('aria-label'), b.attributes('aria-expanded')])).toEqual([
      ['Hide the items of order R/1', 'true'],
      ['Hide the items of order R/1', 'true'],
    ])
    const headers = table.findAll('span.font-semibold').filter((s) => s.text() === 'Order #R/1')
    expect(headers).toHaveLength(2)
    await headers[1].trigger('click')
    expect(table.emitted('openOrder')).toEqual([['R/1', 9]])
    await toggles[0].trigger('click')
    expect(table.emitted('toggleOrder')?.[0]?.[0]).toBe(wantedOrderKey(items[0]))
    table.unmount()
  })

  it('the toggle says it shows the items when the order is folded (#719.6)', () => {
    const items = [line({ order_reference: 'R-2' })]
    const table = mount(ShoppingListGroupTable, {
      props: { ...tableProps(items), isOrderCollapsed: () => true },
      global: { stubs: STUBS },
    })
    const toggle = table.get('button[aria-label="Show the items of order R-2"]')
    expect(toggle.attributes('aria-expanded')).toBe('false')
    table.unmount()
  })

  it('the calendar links each shop’s delivery to its own order', () => {
    const events = buildDeliveryEvents([
      line({ order_reference: 'A/1', status: 'shipped', expected_delivery: '2026-12-20', ordered_from_supplier_id: 7 }),
      line({ order_reference: 'A/1', status: 'shipped', expected_delivery: '2026-12-20', ordered_from_supplier_id: 9 }),
      line({ order_reference: 'B', status: 'shipped', expected_delivery: '2026-12-21', ordered_from_supplier_id: undefined }),
    ])
    expect(events.map((e) => e.link)).toEqual([
      '/inventory/orders/A%2F1?supplier=7',
      '/inventory/orders/A%2F1?supplier=9',
      '/inventory/orders/B?supplier=none',
    ])
  })

  it('an inventory item links to its orders with the supplier, encoded', async () => {
    const push = vi.fn()
    vi.stubGlobal('useRouter', () => ({ push }))
    vi.stubGlobal('useFormatters', () => ({ formatDate: (d: string) => d }))
    const transactions = [
      { id: 1, transaction_type: 'purchase', quantity: 1, order_reference: 'INV 2021/5', supplier_id: 7, order_id: 3 },
      { id: 2, transaction_type: 'purchase', quantity: 1, order_reference: 'INV 2021/5', supplier_id: 7, order_id: 4 },
      { id: 3, transaction_type: 'purchase', quantity: 1, order_reference: 'INV 2021/5', supplier_id: 9, order_id: 5 },
      { id: 4, transaction_type: 'purchase', quantity: 1, order_id: 6 },
    ]
    ledger.fetchStockItem = vi.fn(async () => ({ id: 2, name: 'Test malt', category: 'fermentable', recent_transactions: transactions }))
    ledger.fetchTransactions = vi.fn(async () => transactions)
    wrapper = mount(InventoryItemDetail, { props: { itemId: 2 }, global: { stubs: STUBS } })
    await flushPromises()
    const orderButtons = wrapper.findAll('button').filter((b) => /INV|Item #/.test(b.text()))
    for (const b of orderButtons) await b.trigger('click')
    expect(push.mock.calls.map(([to]) => to)).toEqual([
      '/inventory/orders/INV%202021%2F5?supplier=7',
      '/inventory/orders/INV%202021%2F5?supplier=9',
      '/inventory/shopping-list/6',
    ])
  })
})
