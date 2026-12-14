/**
 * The Spending page and the Orders pages' VAT (#688).
 *
 * Fixture orders only: made-up shops and amounts.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'

import type { WantedItem } from '@/composables/useInventoryLedger'
import type { SpendingSummary } from '@/composables/useSpending'
import { barWidths, useSpending } from '@/composables/useSpending'
import SpendingPage from '@/pages/inventory/spending.vue'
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
  Button: { props: ['disabled'], emits: ['click'], template: '<button :disabled="disabled" @click="$emit(\'click\')"><slot /></button>' },
  Input: true,
  Textarea: true,
  Label: slot,
  Checkbox: true,
  Select: slot,
  SelectTrigger: slot,
  SelectValue: true,
  SelectContent: slot,
  SelectItem: slot,
  Dialog: { props: ['open'], template: '<div v-if="open"><slot /></div>' },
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

const figures = (gross: number, exVat: number, orders = 1, lines = 1) => ({
  gross, ex_vat: exVat, vat: Math.round((gross - exVat) * 100) / 100, orders, lines,
})

const SUMMARY: SpendingSummary = {
  currency: 'EUR',
  all_time: figures(110.5, 90.43, 3, 9),
  pending: figures(0, 0, 0, 0),
  uncosted_lines: 1,
  first_ordered_at: '2021-03-04T12:00:00+00:00',
  last_ordered_at: '2024-05-01T12:00:00+00:00',
  by_year: [
    { key: '2021', label: '2021', ...figures(54.3, 45.25, 1, 6) },
    { key: '2024', label: '2024', ...figures(56.2, 45.18, 2, 3) },
  ],
  by_supplier: [
    { key: '7', label: 'Test Malt Shop', supplier_id: 7, country: 'SK', ...figures(78.3, 65.25, 2, 7) },
    { key: '9', label: 'Test Belgian Shop', supplier_id: 9, country: 'BE', ...figures(32.2, 25.18, 1, 2) },
  ],
  by_country: [
    { key: 'SK', label: 'SK', ...figures(78.3, 65.25, 2, 7) },
    { key: 'BE', label: 'BE', ...figures(32.2, 25.18, 1, 2) },
  ],
  by_group: [
    { key: 'ingredients', label: 'Ingredients', ...figures(60, 50) },
    { key: 'shipping_fees', label: 'Shipping and fees', ...figures(8, 6.67) },
    { key: 'discounts', label: 'Discounts and refunds', ...figures(-1, -0.83) },
  ],
  by_category: [],
}

let wrapper: VueWrapper | null = null

/** Intl puts a no-break space before the euro sign. */
const plain = (text: string) => text.replace(/\u00A0/g, ' ')

beforeEach(() => {
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useNuxtApp', () => ({ $toast: { success: vi.fn(), error: vi.fn() } }))
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

function stubFetch(body: unknown, status = 200) {
  const fetchMock = vi.fn(async () => ({
    ok: status < 400,
    status,
    statusText: 'x',
    json: async () => body,
    text: async () => JSON.stringify(body),
    headers: new Headers({ 'content-type': 'application/json' }),
    clone() { return this },
  }))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

describe('useSpending', () => {
  it('reads GET /api/inventory/spending', async () => {
    const fetchMock = stubFetch(SUMMARY)
    const summary = await useSpending().fetchSpending()
    expect(String((fetchMock.mock.calls[0] as unknown[])[0])).toMatch(/\/api\/inventory\/spending$/)
    expect(summary.all_time.gross).toBe(110.5)
  })

  it('gives a bar its share of the largest, and none to a negative total', () => {
    expect(barWidths(SUMMARY.by_group, 'gross')).toEqual([100, 13.3, 0])
  })
})

describe('the Spending page', () => {
  async function mountSpending() {
    wrapper = mount(SpendingPage, { global: { stubs: STUBS } })
    await flushPromises()
    await nextTick()
    return wrapper
  }

  it('shows all time, per year, per category, per country and per supplier', async () => {
    stubFetch(SUMMARY)
    const page = await mountSpending()
    const text = plain(page.text())
    expect(plain(page.get('[data-test="all-time"]').text())).toBe('110,50 €')
    expect(text).toContain('since 2021')
    expect(plain(page.get('[data-test="row-2024"]').text())).toContain('56,20 €')
    expect(page.get('[data-test="row-shipping_fees"]').text()).toContain('Shipping and fees')
    expect(plain(page.get('[data-test="row-BE"]').text())).toContain('32,20 €')
    const supplier = page.get('[data-test="supplier-7"]')
    expect(supplier.text()).toContain('SK')
    expect(supplier.get('a').attributes('href')).toBe('/suppliers/7')
    // A row with no cost is not quietly left out.
    expect(page.get('[data-test="uncosted"]').text()).toContain('1 ordered item has no cost')
  })

  it('switches every figure to without VAT', async () => {
    stubFetch(SUMMARY)
    const page = await mountSpending()
    const button = page.findAll('button').find((b) => b.text() === 'Excl. VAT')!
    await button.trigger('click')
    expect(plain(page.get('[data-test="all-time"]').text())).toBe('90,43 €')
    expect(plain(page.get('[data-test="row-2021"]').text())).toContain('45,25 €')
  })

  it('says so when nothing was spent', async () => {
    stubFetch({ ...SUMMARY, all_time: figures(0, 0, 0, 0), by_year: [], by_supplier: [], by_country: [], by_group: [] })
    const page = await mountSpending()
    expect(page.text()).toContain('Nothing spent yet')
  })

  it('shows the refusal when the summary cannot be read', async () => {
    stubFetch({ detail: 'Not enough permissions' }, 403)
    const page = await mountSpending()
    expect(page.text()).toContain('Not enough permissions')
  })
})

// --------------------------------------------------------------------------
// The Orders pages
// --------------------------------------------------------------------------

// The API sends the decimals as strings, which `WantedItem` does not say.
const row = (over: Record<string, unknown>): WantedItem => ({
  id: 1,
  custom_name: 'Test hops',
  quantity: 1,
  unit: 'pcs',
  priority: 'normal',
  status: 'received',
  order_reference: 'HU-7',
  order_cost: 20.16,
  ordered_at: '2024-01-10T12:00:00Z',
  created_at: '',
  updated_at: '',
  ...over,
}) as unknown as WantedItem

const HUF_ORDER = [
  row({ vat_rate: '0.2700', order_cost: '20.16', order_cost_gross: '25.60', currency: 'HUF', original_cost_gross: '10160.00' }),
  row({ id: 2, custom_name: 'Test shipping', category: 'shipping', vat_rate: '0.2700', order_cost: '5.04', order_cost_gross: '6.40', currency: 'HUF', original_cost_gross: '2540.00' }),
]

function stubOrders(items: WantedItem[]) {
  vi.stubGlobal('useInventoryLedger', () => ({
    fetchOrderItems: vi.fn(async () => items),
    fetchOrderAttachments: vi.fn(async () => []),
  }))
  vi.stubGlobal('useRoute', () => ({ params: { ref: 'HU-7' }, query: {} }))
  vi.stubGlobal('useUploadLimits', () => ({ checkUploadSize: vi.fn(async () => null) }))
  vi.stubGlobal('useSupplierScraper', () => ({
    suppliers: ref([]),
    products: ref([]),
    fetchSuppliers: vi.fn(async () => []),
    fetchProducts: vi.fn(async () => []),
  }))
}

async function mountOrders(page: typeof OrdersPage | typeof OrderPage) {
  wrapper = mount(page, { global: { stubs: STUBS } })
  await flushPromises()
  await nextTick()
  return wrapper
}

describe('the Orders list at each row’s VAT', () => {
  it('totals a 27 % order in HUF as invoiced, not at 20 %', async () => {
    stubOrders(HUF_ORDER)
    const text = plain((await mountOrders(OrdersPage)).text())
    // 32,00 € with VAT: 25,20 € at 20 % would be 30,24 €.
    expect(text).toContain('32,00 €')
    expect(text).not.toContain('30,24')
    expect(text).toContain('VAT 27%: 6,80 €')
    expect(text).toContain('HUF')
    expect(text).not.toContain('VAT 20%')
  })

  it('leads to the Spending page', async () => {
    stubOrders(HUF_ORDER)
    const push = vi.fn()
    vi.stubGlobal('useRouter', () => ({ push }))
    const page = await mountOrders(OrdersPage)
    await page.findAll('button').find((b) => b.text().includes('Spending'))!.trigger('click')
    expect(push).toHaveBeenCalledWith('/inventory/spending')
  })

  it('totals rows from before #688 at 20 %, as before', async () => {
    stubOrders([row({ order_reference: 'OLD-1', order_cost: 40 }), row({ id: 2, order_reference: 'OLD-1', order_cost: 9.9 })])
    const text = plain((await mountOrders(OrdersPage)).text())
    expect(text).toContain('excl. VAT: 49,90 €')
    expect(text).toContain('VAT 20%: 9,98 €')
    expect(text).toContain('59,88 €')
  })
})

describe('one order at its rows’ VAT', () => {
  it('shows the invoice total and what the shop charged in HUF', async () => {
    stubOrders(HUF_ORDER)
    const page = await mountOrders(OrderPage)
    const text = plain(page.text())
    expect(text).toContain('32,00 €')
    expect(text).toContain('VAT 27% 6,80 €')
    expect(text).toMatch(/10\.160(,00)? HUF/)
  })
})
