/**
 * Shopping-list follow-ups (#624 items 2 and 3).
 *
 * 2. The item page's status timeline lit every step up to the current one,
 *    so an item received straight from the list showed Ordered and Shipped
 *    as done. A step before the current one is done only when its date is
 *    set; otherwise it reads "skipped".
 * 3. The calendar read the active rows only, so a delivery disappeared once
 *    it was received. It reads received rows too and shows them on the day
 *    they came in, as "delivered".
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'

import { wantedStatusTimeline } from '@/composables/shoppingList'
import { buildDeliveryEvents } from '@/composables/deliveryCalendarEvents'
import type { WantedItem } from '@/composables/useInventoryLedger'
import ItemPage from '@/pages/inventory/shopping-list/[id].vue'

const states = (item: Parameters<typeof wantedStatusTimeline>[0]) =>
  Object.fromEntries(wantedStatusTimeline(item).map((s) => [s.key, s.state]))

describe('wantedStatusTimeline', () => {
  it('shows the steps an item received straight from the list skipped', () => {
    expect(states({ status: 'received', received_at: '2026-12-12T09:00:00Z' })).toEqual({
      wanted: 'done',
      ordered: 'skipped',
      shipped: 'skipped',
      received: 'current',
    })
  })

  it('shows every step done when the item went through them', () => {
    expect(
      states({
        status: 'received',
        ordered_at: '2026-12-01T10:00:00Z',
        shipped_at: '2026-12-03T10:00:00Z',
        received_at: '2026-12-05T10:00:00Z',
      }),
    ).toEqual({ wanted: 'done', ordered: 'done', shipped: 'done', received: 'current' })
  })

  it('shows Ordered skipped on an item shipped without being ordered', () => {
    expect(states({ status: 'shipped', shipped_at: '2026-12-03T10:00:00Z' })).toEqual({
      wanted: 'done',
      ordered: 'skipped',
      shipped: 'current',
      received: 'todo',
    })
  })

  it('leaves the steps after the current one to do', () => {
    expect(states({ status: 'wanted' })).toEqual({
      wanted: 'current',
      ordered: 'todo',
      shipped: 'todo',
      received: 'todo',
    })
  })

  it('shows what a cancelled item reached before it was cancelled', () => {
    expect(states({ status: 'cancelled', ordered_at: '2026-12-01T10:00:00Z' })).toEqual({
      wanted: 'done',
      ordered: 'done',
      shipped: 'todo',
      received: 'todo',
    })
  })
})

describe('buildDeliveryEvents', () => {
  const ORIGINAL_TZ = process.env.TZ
  beforeEach(() => {
    process.env.TZ = 'Europe/Berlin'
  })
  afterEach(() => {
    if (ORIGINAL_TZ === undefined) delete process.env.TZ
    else process.env.TZ = ORIGINAL_TZ
  })

  const rowOf = (over: Partial<WantedItem>) =>
    ({ status: 'shipped', order_reference: 'ORD-1', supplier_name: 'Example Homebrew Shop', ordered_from_supplier_id: 2, ...over }) as WantedItem

  it('keeps a received delivery on the day it came in, as delivered', () => {
    const events = buildDeliveryEvents([
      rowOf({ status: 'received', expected_delivery: '2026-12-10', received_at: '2026-12-11T09:00:00Z' }),
    ])
    expect(events).toHaveLength(1)
    expect(events[0]).toMatchObject({
      date: '2026-12-11',
      type: 'delivery',
      title: 'Order #ORD-1 delivered',
      subtitle: '1 item · Example Homebrew Shop',
      // The order is its supplier and its reference (#715.4).
      link: '/inventory/orders/ORD-1?supplier=2',
    })
  })

  it('reads the received time on the local calendar', () => {
    // 23:30 UTC on the 11th is 00:30 on the 12th in Berlin.
    const [event] = buildDeliveryEvents([
      rowOf({ status: 'received', received_at: '2026-12-11T23:30:00Z' }),
    ])
    expect(event.date).toBe('2026-12-12')
  })

  it('shows an item received straight from the list, which had no expected date', () => {
    const events = buildDeliveryEvents([
      rowOf({ status: 'received', order_reference: undefined, received_at: '2026-12-11T09:00:00Z' }),
    ])
    expect(events.map((e) => [e.date, e.title])).toEqual([['2026-12-11', 'Delivered']])
  })

  it('splits an order into what came in and what is still on its way', () => {
    const events = buildDeliveryEvents([
      rowOf({ expected_delivery: '2026-12-15' }),
      rowOf({ expected_delivery: '2026-12-15' }),
      rowOf({ status: 'received', expected_delivery: '2026-12-15', received_at: '2026-12-11T09:00:00Z' }),
    ])
    expect(events.map((e) => [e.date, e.title, e.subtitle])).toEqual([
      ['2026-12-15', 'Order #ORD-1', '2 items · Example Homebrew Shop'],
      ['2026-12-11', 'Order #ORD-1 delivered', '1 item · Example Homebrew Shop'],
    ])
    expect(new Set(events.map((e) => e.id)).size).toBe(2)
  })

  it('leaves out cancelled rows and rows with no expected date', () => {
    expect(
      buildDeliveryEvents([
        rowOf({ status: 'cancelled', expected_delivery: '2026-12-15' }),
        rowOf({ status: 'ordered' }),
      ]),
    ).toEqual([])
  })
})

// ── The item page ────────────────────────────────────────────────────────────

const slot = { template: '<div><slot /></div>' }
const STUBS = {
  Icon: true,
  NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  Card: slot,
  CardHeader: slot,
  CardTitle: slot,
  CardContent: slot,
  Badge: { template: '<span class="badge"><slot /></span>' },
  Alert: slot,
  AlertTitle: slot,
  AlertDescription: slot,
  Label: { template: '<label><slot /></label>' },
  Button: { props: ['disabled'], emits: ['click'], template: '<button :disabled="disabled" @click="$emit(\'click\')"><slot /></button>' },
  Input: { props: ['modelValue'], template: '<input :value="modelValue" />' },
  Textarea: { props: ['modelValue'], template: '<textarea :value="modelValue" />' },
  Checkbox: { template: '<input type="checkbox" />' },
  Select: slot,
  SelectTrigger: slot,
  SelectValue: true,
  SelectContent: slot,
  SelectItem: { props: ['value'], template: '<div class="option"><slot /></div>' },
}

let wrapper: VueWrapper | null = null

async function mountWith(item: WantedItem) {
  vi.stubGlobal('useInventoryLedger', () => ({
    fetchWantedItem: vi.fn(async () => ({ ...item })),
  }))
  wrapper = mount(ItemPage, { global: { stubs: STUBS } })
  await flushPromises()
  await nextTick()
  return wrapper
}

const pageStates = (w: VueWrapper) =>
  Object.fromEntries(
    ['wanted', 'ordered', 'shipped', 'received'].map((k) => [
      k,
      w.find(`[data-testid="status-step-${k}"]`).attributes('data-state'),
    ]),
  )

describe('the item page timeline', () => {
  beforeEach(() => {
    ;(globalThis as { clearNuxtState?: () => void }).clearNuxtState?.()
    useState<unknown>('current-user', () => null).value = { id: 1, username: 'u', role: 'brewer', full_name: 'U' }
    useState<boolean>('current-user-loaded', () => false).value = true
    vi.stubGlobal('definePageMeta', () => {})
    vi.stubGlobal('useNuxtApp', () => ({ $toast: { success: vi.fn(), error: vi.fn() } }))
    vi.stubGlobal('useRoute', () => ({ params: { id: '7' }, query: {} }))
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

  it('marks Ordered and Shipped skipped on an item received straight from the list', async () => {
    const page = await mountWith({
      id: 7,
      custom_name: 'Gypsum',
      quantity: 1,
      priority: 'normal',
      status: 'received',
      received_at: '2026-12-12T09:00:00Z',
      received_quantity: 100,
      created_at: '',
      updated_at: '',
    })
    expect(pageStates(page)).toEqual({
      wanted: 'done',
      ordered: 'skipped',
      shipped: 'skipped',
      received: 'current',
    })
    expect(page.find('[data-testid="status-step-ordered"]').text()).toContain('skipped')
    expect(page.find('[data-testid="status-step-wanted"]').text()).not.toContain('skipped')
  })
})
