/**
 * The supplier page (#719 item 1).
 *
 * The supplier links on the order list, the order page, Spending, the
 * shopping list and the product grid went to `/suppliers/{id}`, which did not
 * exist: a 404. The page now exists, read-only: the shop's details, its
 * scrape, what was spent there and its orders, with a way to its products.
 */
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'

import type { WantedItem } from '@/composables/useInventoryLedger'
import type { OrderCostRow } from '@/composables/orderTotals'
import {
  parseSupplierId,
  supplierOrders,
  supplierSpendingEntry,
  supplierVatRates,
  supplierVatText,
} from '@/composables/useSupplierDetail'
import SupplierPage from '@/pages/suppliers/[id].vue'
import SupplierTable from '@/components/suppliers/SupplierTable.vue'
import SupplierCardGrid from '@/components/suppliers/SupplierCardGrid.vue'
import { frontendRoot } from '../theme/themeFile'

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
  name: 'Sladovna Test',
  website_url: 'https://shop.example',
  country_code: 'CZ',
  currency: 'CZK',
  is_active: true,
  last_scraped_at: '2026-12-12T08:00:00Z',
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}

const LOG = {
  id: 3,
  supplier_id: 7,
  status: 'running',
  started_at: '2026-12-13T07:00:00Z',
  products_found: 412,
  products_created: 0,
  products_updated: 0,
  errors: [],
  created_at: '2026-12-13T07:00:00Z',
}

const SPENDING = {
  currency: 'EUR',
  by_supplier: [
    { key: '3', label: 'Other shop', supplier_id: 3, country: 'SK', gross: 10, ex_vat: 8.33, vat: 1.67, orders: 1, lines: 1 },
    { key: '7', label: 'Sladovna Test', supplier_id: 7, country: 'CZ', gross: 121, ex_vat: 100, vat: 21, orders: 2, lines: 3 },
  ],
}

const row = (over: Partial<WantedItem & OrderCostRow>): WantedItem => ({
  id: 1,
  custom_name: 'Pilsner malt',
  quantity: 25,
  unit: 'kg',
  priority: 'normal',
  status: 'received',
  order_reference: 'CZ-1001',
  ordered_from_supplier_id: 7,
  supplier_name: 'Sladovna Test',
  order_cost: 50,
  vat_rate: 0.21,
  ordered_at: '2026-11-01T10:00:00Z',
  created_at: '',
  updated_at: '',
  ...over,
} as WantedItem)

const ROWS: WantedItem[] = [
  row({ id: 1 }),
  row({ id: 2, custom_name: 'Saaz', order_cost: 10 }),
  row({ id: 3, order_reference: 'CZ-1002', status: 'ordered', ordered_at: '2026-12-01T10:00:00Z', order_cost: 40 }),
  // The same reference from another shop is another order (#701), not this one's.
  row({ id: 4, order_reference: 'CZ-1001', ordered_from_supplier_id: 3, supplier_name: 'Other shop' }),
]

let wrapper: VueWrapper | null = null
let routes: Record<string, () => Response>
const json = (body: unknown, status = 200) => () =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

beforeEach(() => {
  vi.setSystemTime(new Date('2026-12-13T12:00:00Z'))
  routes = {
    '/api/suppliers/7': json(SUPPLIER),
    '/api/suppliers/7/logs?limit=1': json([LOG]),
    '/api/supplier-products?supplier_id=7&limit=1': json({ products: [], total: 1139 }),
    '/api/supplier-products?supplier_id=7&in_stock=true&limit=1': json({ products: [], total: 1020 }),
    '/api/inventory/spending': json(SPENDING),
  }
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const path = url.replace(/^https?:\/\/[^/]+/, '')
    const answer = routes[path]
    if (!answer) throw new Error(`unexpected request ${path}`)
    return answer()
  }))
  vi.stubGlobal('useInventoryLedger', () => ({ fetchOrderItems: vi.fn(async () => ROWS) }))
  vi.stubGlobal('useRoute', () => ({ params: { id: '7' }, query: {} }))
  vi.stubGlobal('definePageMeta', () => undefined)
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

/** A money figure with the non-breaking space `Intl` puts before € as a plain one. */
const money = (page: VueWrapper, testid: string) =>
  page.get(`[data-testid="${testid}"]`).text().replace(/\s/g, ' ')

async function mountPage() {
  wrapper = mount(SupplierPage, { global: { stubs: STUBS } })
  await flushPromises()
  await nextTick()
  return wrapper
}

describe('the supplier page', () => {
  it('shows the shop: name, country, currency, website and the VAT its orders were charged', async () => {
    const page = await mountPage()
    expect(page.get('[data-testid="supplier-name"]').text()).toContain('Sladovna Test')
    expect(page.get('[data-testid="supplier-country"]').text()).toContain('CZ')
    expect(page.get('[data-testid="supplier-currency"]').text()).toBe('CZK')
    expect(page.get('[data-testid="supplier-website"]').attributes('href')).toBe('https://shop.example')
    expect(page.get('[data-testid="supplier-vat"]').text()).toBe('21% on your orders')
  })

  it('shows the scrape: the catalogue, in stock, and the latest run', async () => {
    const page = await mountPage()
    const catalogue = page.get('[data-testid="supplier-catalogue"]').text()
    expect(catalogue).toContain('1,139')
    expect(catalogue).toContain('1,020')
    expect(catalogue).toContain('in stock')
    expect(page.get('[data-testid="supplier-scrape-status"]').text()).toBe('Running')
    expect(page.get('[data-testid="supplier-scrape-found"]').text()).toBe('412 products found so far')
  })

  it('never starts a scrape: every request is a GET', async () => {
    await mountPage()
    const calls = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls
    expect(calls.length).toBeGreaterThan(0)
    for (const [url, init] of calls) {
      expect(init?.method ?? 'GET', url).toBe('GET')
      expect(url).not.toContain('/scrape')
    }
  })

  it("shows this supplier's spending from the Spending summary", async () => {
    const page = await mountPage()
    expect(money(page, 'supplier-spent-gross')).toBe('121,00 €')
    expect(money(page, 'supplier-spent-ex-vat')).toBe('100,00 €')
    expect(money(page, 'supplier-spent-vat')).toBe('21,00 €')
    expect(page.get('[data-testid="supplier-spent-orders"]').text()).toBe('2')
  })

  it('lists its orders, newest first, each linking to its order page', async () => {
    const page = await mountPage()
    const links = page.findAll('[data-testid^="supplier-order-"]')
    expect(links.map((l) => l.attributes('data-testid'))).toEqual([
      'supplier-order-CZ-1002',
      'supplier-order-CZ-1001',
    ])
    expect(links[1].attributes('href')).toBe('/inventory/orders/CZ-1001?supplier=7')
    expect(links[1].text()).toContain('2 items')
  })

  it('links to the products page filtered to this supplier', async () => {
    const page = await mountPage()
    expect(page.get('[data-testid="supplier-products-link"]').attributes('href')).toBe('/products?supplier=7')
  })

  it('says so when there is no such supplier', async () => {
    routes['/api/suppliers/7'] = json({ detail: 'Supplier not found' }, 404)
    const page = await mountPage()
    expect(page.find('[data-testid="supplier-not-found"]').exists()).toBe(true)
    expect(page.find('[data-testid="supplier-name"]').exists()).toBe(false)
  })

  it('keeps the rest of the page when one part fails', async () => {
    routes['/api/inventory/spending'] = json({ detail: 'boom' }, 500)
    const page = await mountPage()
    expect(page.get('[data-testid="supplier-spending"]').text()).toContain('boom')
    expect(page.get('[data-testid="supplier-name"]').text()).toContain('Sladovna Test')
    expect(page.findAll('[data-testid^="supplier-order-"]')).toHaveLength(2)
  })

  it('says when there are no orders, no spending and no scrape yet', async () => {
    routes['/api/suppliers/7/logs?limit=1'] = json([])
    routes['/api/inventory/spending'] = json({ ...SPENDING, by_supplier: [] })
    vi.stubGlobal('useInventoryLedger', () => ({ fetchOrderItems: vi.fn(async () => []) }))
    const page = await mountPage()
    expect(page.find('[data-testid="supplier-never-scraped"]').exists()).toBe(true)
    expect(page.find('[data-testid="supplier-no-spending"]').exists()).toBe(true)
    expect(page.find('[data-testid="supplier-no-orders"]').exists()).toBe(true)
    expect(page.get('[data-testid="supplier-vat"]').text()).toBe('No orders yet')
  })
})

describe('the helpers', () => {
  it('read the route id', () => {
    expect(parseSupplierId('7')).toBe(7)
    expect(parseSupplierId(['12'])).toBe(12)
    expect(parseSupplierId('0')).toBeNull()
    expect(parseSupplierId('abc')).toBeNull()
    expect(parseSupplierId(undefined)).toBeNull()
  })

  it("keep only this supplier's orders and spending", () => {
    expect(supplierOrders(ROWS, 3).map((o) => o.ref)).toEqual(['CZ-1001'])
    expect(supplierSpendingEntry(SPENDING as never, 7)?.gross).toBe(121)
    expect(supplierSpendingEntry(SPENDING as never, 99)).toBeNull()
  })

  it('write the VAT rates without repeating "VAT"', () => {
    expect(supplierVatText([0.27])).toBe('27%')
    expect(supplierVatText([0.19, 0.2])).toBe('19%–20%')
    expect(supplierVatText([])).toBeNull()
  })

  it('leave cancelled orders out of the VAT rates', () => {
    const orders = supplierOrders(
      [row({ id: 1, vat_rate: 0.21 }), row({ id: 2, order_reference: 'X', status: 'cancelled', vat_rate: 0.1 })],
      7
    )
    expect(supplierVatRates(orders)).toEqual([0.21])
  })
})

describe('Supplier Management links each supplier to its page', () => {
  const suppliers = [{ ...SUPPLIER }]
  it.each([
    ['table', SupplierTable],
    ['cards', SupplierCardGrid],
  ])('in the %s view', (_view, component) => {
    const list = mount(component as typeof SupplierTable, {
      props: { suppliers, scraping: false },
      global: { stubs: { ...STUBS, DropdownMenu: slot, DropdownMenuTrigger: slot, DropdownMenuContent: slot, DropdownMenuItem: slot, DropdownMenuSeparator: true, Table: slot, TableHeader: slot, TableBody: slot, TableRow: slot, TableHead: slot, TableCell: slot } },
    })
    expect(list.get('[data-testid="supplier-link-7"]').attributes('href')).toBe('/suppliers/7')
    expect(list.get('[data-testid="supplier-link-7"]').text()).toBe('Sladovna Test')
  })
})

describe('the route', () => {
  // `pages/suppliers.vue` next to `pages/suppliers/[id].vue` makes the list a
  // parent route: `/suppliers/7` would render the list, with nowhere to put
  // the supplier. A page file with a folder of the same name has to render a
  // <NuxtPage> for its children (as beer-styles.vue does).
  it('has no parent page without a <NuxtPage> for its children', () => {
    const pages = join(frontendRoot, 'pages')
    const walk = (dir: string): string[] =>
      readdirSync(dir, { withFileTypes: true }).flatMap((entry) =>
        entry.isDirectory() ? walk(join(dir, entry.name)) : [join(dir, entry.name)]
      )
    const parents = walk(pages).filter((file) => file.endsWith('.vue') && existsSync(file.slice(0, -4)))
    for (const parent of parents) {
      expect(readFileSync(parent, 'utf8'), parent).toMatch(/<NuxtPage\b/)
    }
    expect(existsSync(join(pages, 'suppliers', '[id].vue'))).toBe(true)
    expect(existsSync(join(pages, 'suppliers', 'index.vue'))).toBe(true)
  })
})
