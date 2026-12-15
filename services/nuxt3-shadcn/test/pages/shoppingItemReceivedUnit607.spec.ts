/**
 * Order History's "Qty Received" on the shopping-list item page (#607 item 2).
 *
 * A row added from a product is N packs with unit "pkg" (#594), and Receive
 * pre-fills packs × pack size in the product's unit (#595): 2 packs of 100 g
 * are received as 200 g. The row kept the 200 and not the g, so the page read
 * "200 pkg". The API returns `received_unit` beside `received_quantity` now
 * (`0089_column_types`).
 *
 * The row is served both ways the page has asked for it -- picked out of the
 * list, and by id -- so this holds whichever one the page uses.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'

import type { WantedItem } from '@/composables/useInventoryLedger'
import ItemPage from '@/pages/inventory/shopping-list/[id].vue'

const slot = { template: '<div><slot /></div>' }
const STUBS = {
  Icon: true,
  NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  Card: slot,
  CardHeader: slot,
  CardTitle: slot,
  CardContent: slot,
  Badge: { template: '<span><slot /></span>' },
  Alert: slot,
  AlertTitle: slot,
  AlertDescription: slot,
  Label: { template: '<label><slot /></label>' },
  Button: { props: ['disabled'], template: '<button :disabled="disabled"><slot /></button>' },
  Input: { props: ['modelValue'], template: '<input :value="modelValue" />' },
  Textarea: { props: ['modelValue'], template: '<textarea :value="modelValue" />' },
  Select: slot,
  SelectContent: slot,
  SelectItem: slot,
  SelectTrigger: slot,
  SelectValue: true,
}

const HOPS = { id: 4, name: 'Cascade 100 g', price: 5.9, package_size: '100g', package_unit: 'g', package_size_value: 100 }

const received = (over: Partial<WantedItem>): WantedItem => ({
  id: 7,
  product_id: 4,
  product_name: 'Cascade 100 g',
  quantity: 2,
  unit: 'pkg',
  priority: 'normal',
  status: 'received',
  ordered_at: '2026-12-01T10:00:00Z',
  received_at: '2026-12-05T10:00:00Z',
  received_quantity: 200,
  created_at: '',
  updated_at: '',
  ...over,
})

let wrapper: VueWrapper | null = null

async function mountWith(item: WantedItem) {
  vi.stubGlobal('useInventoryLedger', () => ({
    fetchWantedItems: vi.fn(async () => [item]),
    fetchWantedItem: vi.fn(async () => ({ ...item })),
    fetchOrderAttachments: vi.fn(async () => []),
  }))
  wrapper = mount(ItemPage, { global: { stubs: STUBS } })
  await flushPromises()
  await nextTick()
  return wrapper
}

/** The `<dd>` that follows the `<dt>` reading `term`. */
const described = (w: VueWrapper, term: string) => {
  const dt = w.findAll('dt').find((d) => d.text().trim() === term)
  expect(dt, `term ${term}`).toBeTruthy()
  return dt!.element.nextElementSibling!.textContent!.replace(/\s+/g, ' ').trim()
}

beforeEach(() => {
  ;(globalThis as { clearNuxtState?: () => void }).clearNuxtState?.()
  useState<unknown>('current-user', () => null).value = { id: 1, username: 'u', role: 'brewer', full_name: 'U' }
  useState<boolean>('current-user-loaded', () => false).value = true
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useNuxtApp', () => ({ $toast: { success: vi.fn(), error: vi.fn() } }))
  vi.stubGlobal('useRoute', () => ({ params: { id: '7' }, query: {} }))
  vi.stubGlobal('useUploadLimits', () => ({ checkUploadSize: vi.fn(async () => null) }))
  vi.stubGlobal('useSupplierScraper', () => ({
    suppliers: ref([{ id: 1, name: 'Example Homebrew Shop' }]),
    products: ref([HOPS]),
    fetchSuppliers: vi.fn(async () => []),
    fetchProducts: vi.fn(async () => [HOPS]),
  }))
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

describe('Qty Received on the shopping-list item page (#607 item 2)', () => {
  it('reads in the unit the row was received in, not the unit it was ordered in', async () => {
    const page = await mountWith(received({ received_unit: 'g' }))
    expect(described(page, 'Qty Received')).toBe('200 g')
    expect(page.text()).not.toContain('200 pkg')
  })

  it('reads in the row’s own unit when no received unit was stored', async () => {
    // Received before the column existed, with its purchase gone from the ledger.
    const page = await mountWith(received({ received_unit: null }))
    expect(described(page, 'Qty Received')).toBe('200 pkg')
  })
})
