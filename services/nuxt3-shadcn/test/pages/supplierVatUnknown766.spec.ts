/**
 * #766: on the supplier page a shopping-list order row with no VAT rate was
 * counted at the old flat 20 %, so a shop that only ever charged 27 % read
 * "20%–27%". Such a row is now left out of the rates and counted as having no
 * VAT rate. The Orders pages' totals keep their 20 % for it
 * (`orderTotals.rowVatRate`), which this does not change.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'

import type { WantedItem } from '@/composables/useInventoryLedger'
import { LEGACY_VAT_RATE, rowVatRate, type OrderCostRow } from '@/composables/orderTotals'
import {
  supplierOrders,
  supplierVatRates,
  supplierVatUnknownRows,
} from '@/composables/useSupplierDetail'
import SupplierPage from '@/pages/suppliers/[id].vue'

const slot = { template: '<div><slot /></div>' }
const STUBS = {
  Icon: true,
  NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  Card: slot,
  CardHeader: slot,
  CardTitle: slot,
  CardContent: slot,
  CardDescription: slot,
  Alert: slot,
  AlertTitle: slot,
  AlertDescription: slot,
  Badge: { template: '<span class="badge"><slot /></span>' },
  Button: { template: '<button><slot /></button>' },
}

const SUPPLIER = {
  id: 7,
  name: 'Test Malt Shop',
  website_url: 'https://shop.example',
  country_code: 'HU',
  currency: 'HUF',
  is_active: true,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}

const row = (over: Partial<WantedItem & OrderCostRow>): WantedItem => ({
  id: 1,
  custom_name: 'Test malt',
  quantity: 25,
  unit: 'kg',
  priority: 'normal',
  status: 'received',
  order_reference: 'T-1001',
  ordered_from_supplier_id: 7,
  supplier_name: 'Test Malt Shop',
  order_cost: 50,
  vat_rate: 0.27,
  ordered_at: '2026-11-01T10:00:00Z',
  created_at: '',
  updated_at: '',
  ...over,
} as WantedItem)

// A received order at 27 %, and a live shopping-list order whose rows have no rate yet.
const ROWS: WantedItem[] = [
  row({ id: 1 }),
  row({ id: 2, order_reference: 'T-1002', status: 'ordered', vat_rate: null }),
  row({ id: 3, order_reference: 'T-1002', status: 'ordered', vat_rate: null, order_cost: 12 }),
  // No cost: says nothing about VAT either way.
  row({ id: 4, order_reference: 'T-1002', status: 'ordered', vat_rate: null, order_cost: null }),
]

describe('the supplier VAT rates (#766)', () => {
  it('leaves a row with no VAT rate out of the range, rather than at 20 %', () => {
    expect(supplierVatRates(supplierOrders(ROWS, 7))).toEqual([0.27])
  })

  it('counts the costed rows with no VAT rate', () => {
    expect(supplierVatUnknownRows(supplierOrders(ROWS, 7))).toBe(2)
    expect(supplierVatUnknownRows(supplierOrders([row({ id: 1 })], 7))).toBe(0)
  })

  it('leaves a cancelled order\'s rows out of the count', () => {
    const orders = supplierOrders([row({ id: 1, status: 'cancelled', vat_rate: null })], 7)
    expect(supplierVatUnknownRows(orders)).toBe(0)
    expect(supplierVatRates(orders)).toEqual([])
  })

  it('keeps the Orders pages\' 20 % for a row with no rate', () => {
    expect(rowVatRate({ order_cost: 10, vat_rate: null })).toBe(LEGACY_VAT_RATE)
  })
})

describe('the supplier page VAT line (#766)', () => {
  let wrapper: VueWrapper | null = null
  let rows: WantedItem[]

  beforeEach(() => {
    vi.setSystemTime(new Date('2026-12-13T12:00:00Z'))
    const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
    const routes: Record<string, unknown> = {
      '/api/suppliers/7': SUPPLIER,
      '/api/suppliers/7/logs?limit=1': [],
      '/api/supplier-products?supplier_id=7&limit=1': { products: [], total: 0 },
      '/api/supplier-products?supplier_id=7&in_stock=true&limit=1': { products: [], total: 0 },
      '/api/inventory/spending': { currency: 'EUR', by_supplier: [] },
    }
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      const path = url.replace(/^https?:\/\/[^/]+/, '')
      if (!(path in routes)) throw new Error(`unexpected request ${path}`)
      return json(routes[path])
    }))
    vi.stubGlobal('useInventoryLedger', () => ({ fetchOrderItems: vi.fn(async () => rows) }))
    vi.stubGlobal('useRoute', () => ({ params: { id: '7' }, query: {} }))
    vi.stubGlobal('definePageMeta', () => undefined)
  })

  afterEach(() => {
    wrapper?.unmount()
    wrapper = null
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })

  const vatLine = async () => {
    wrapper = mount(SupplierPage, { global: { stubs: STUBS } })
    await flushPromises()
    await nextTick()
    return wrapper.get('[data-testid="supplier-vat"]').text().replace(/\s+/g, ' ')
  }

  it('reads the charged rate only, and says how many rows have none', async () => {
    rows = ROWS
    const text = await vatLine()
    expect(text).toBe('27% on your orders · 2 rows with no VAT rate')
    expect(text).not.toContain('20%')
  })

  it('says the VAT is unknown when no row has a rate', async () => {
    rows = [row({ id: 2, status: 'ordered', vat_rate: null })]
    expect(await vatLine()).toBe('Unknown: your order row has no VAT rate')
  })

  it('reads as before when every row has its rate', async () => {
    rows = [row({ id: 1 })]
    expect(await vatLine()).toBe('27% on your orders')
  })
})
