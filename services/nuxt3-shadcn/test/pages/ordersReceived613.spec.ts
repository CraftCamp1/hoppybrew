/**
 * Received rows on the Orders pages (#613 item 6).
 *
 * The Orders pages read `GET /inventory/wanted`, which by default holds only
 * the active rows (wanted, ordered, shipped). A row left its order the moment
 * it was received: an order received in full vanished from Orders, the
 * "Received" totals card stayed at nothing, and a part-received order showed
 * only what was still to come. The API now refuses to delete a received row
 * (it is the record of a purchase on the stock ledger), and the Orders pages
 * read the received rows as well (`fetchOrderItems`), so the order history
 * is whole.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'

import { useInventoryLedger, type WantedItem } from '@/composables/useInventoryLedger'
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

const row = (over: Partial<WantedItem>): WantedItem => ({
  id: 1,
  custom_name: 'Pale Ale Malt',
  quantity: 25,
  unit: 'kg',
  priority: 'normal',
  status: 'received',
  order_reference: 'ORD-7',
  order_cost: 40,
  ordered_at: '2026-12-01T10:00:00Z',
  received_at: '2026-12-05T10:00:00Z',
  created_at: '',
  updated_at: '',
  ...over,
})

let wrapper: VueWrapper | null = null
let ledger: Record<string, ReturnType<typeof vi.fn>>

function stubLedger(items: WantedItem[]) {
  ledger = {
    // The active rows only, as `GET /inventory/wanted` gives them.
    fetchWantedItems: vi.fn(async () => items.filter((i) => i.status !== 'received')),
    fetchOrderItems: vi.fn(async () => items),
    fetchOrderAttachments: vi.fn(async () => []),
  }
  vi.stubGlobal('useInventoryLedger', () => ledger)
}

async function mountPage(page: typeof OrdersPage | typeof OrderPage) {
  wrapper = mount(page, { global: { stubs: STUBS } })
  await flushPromises()
  await nextTick()
  return wrapper
}

beforeEach(() => {
  ;(globalThis as { clearNuxtState?: () => void }).clearNuxtState?.()
  useState<unknown>('current-user', () => null).value = { id: 1, username: 'u', role: 'brewer', full_name: 'U' }
  useState<boolean>('current-user-loaded', () => false).value = true
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useNuxtApp', () => ({ $toast: { success: vi.fn(), error: vi.fn() } }))
  vi.stubGlobal('useRoute', () => ({ params: { ref: 'ORD-7' }, query: {} }))
  vi.stubGlobal('useUploadLimits', () => ({ checkUploadSize: vi.fn(async () => null) }))
  vi.stubGlobal('useSupplierScraper', () => ({
    suppliers: ref([]),
    products: ref([]),
    fetchSuppliers: vi.fn(async () => []),
    fetchProducts: vi.fn(async () => []),
  }))
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

describe('the Orders list', () => {
  it('keeps an order that was received in full, under Received', async () => {
    stubLedger([row({}), row({ id: 2, custom_name: 'Cascade', quantity: 100, unit: 'g', order_cost: 9.9 })])
    const page = await mountPage(OrdersPage)

    expect(ledger.fetchOrderItems).toHaveBeenCalledTimes(1)
    expect(page.text()).not.toContain('No orders yet')
    expect(page.text()).toContain('ORD-7')
    expect(page.text()).toContain('2 items')
    // 49,90 excl. VAT, received.
    expect(page.text()).toContain('excl. VAT: 49,90')
    expect(page.findAll('.badge').map((b) => b.text())).toContain('Received')
  })

  it('counts a part-received order’s received items in its total', async () => {
    stubLedger([row({}), row({ id: 2, custom_name: 'Cascade', status: 'shipped', received_at: undefined, order_cost: 10 })])
    const page = await mountPage(OrdersPage)

    expect(page.text()).toContain('excl. 50,00')
    expect(page.findAll('.badge').map((b) => b.text())).toContain('Shipped')
  })
})

describe('one order', () => {
  it('lists its received items', async () => {
    stubLedger([row({}), row({ id: 2, custom_name: 'Cascade', status: 'shipped', received_at: undefined })])
    const page = await mountPage(OrderPage)

    expect(ledger.fetchOrderItems).toHaveBeenCalled()
    expect(page.text()).toContain('Pale Ale Malt')
    expect(page.text()).toContain('Cascade')
  })

  it('offers no Revert on a received item, as it does on a shipped one', async () => {
    stubLedger([row({}), row({ id: 2, custom_name: 'Cascade', status: 'shipped', received_at: undefined })])
    const page = await mountPage(OrderPage)

    const reverts = page.findAll('button[title^="Revert to"]').map((b) => b.attributes('title'))
    // The shipped item's only: a received one put back could be received twice.
    expect(reverts).toEqual(['Revert to ordered'])
  })
})

describe('useInventoryLedger().fetchOrderItems', () => {
  it('reads the active rows and the received ones, each row once', async () => {
    vi.unstubAllGlobals()
    const urls: string[] = []
    const active = [row({ id: 1, status: 'shipped' })]
    const received = [row({ id: 2 }), row({ id: 1, status: 'shipped' })]
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        urls.push(url)
        const body = url.includes('status=received') ? received : active
        return { ok: true, status: 200, json: async () => body }
      })
    )

    const items = await useInventoryLedger().fetchOrderItems()

    expect(urls).toHaveLength(2)
    expect(urls.some((u) => /\/api\/inventory\/wanted$/.test(u))).toBe(true)
    expect(urls.some((u) => /\/api\/inventory\/wanted\?status=received$/.test(u))).toBe(true)
    expect(items.map((i) => i.id).sort()).toEqual([1, 2])
  })
})
