/**
 * The shopping-list item page and the order page (#600 items 1 and 4, #595
 * items 3, 5 and 6), mounted with the real shared Select so what the trigger
 * shows is what the brewer sees.
 *
 *  - #600.1  The linked-product card read "/ 100gg": the size as written
 *            ("100g") with the unit ("g") added again.
 *  - #595.3  Receiving a row counted in packs ("2 pkg", what Add to List
 *            stores since #594) pre-filled "2 pkg"; it is now packs × pack
 *            size in the product's unit, "200 g".
 *  - #595.5  "No supplier" was `supplier_id: 0`, which the Select does not
 *            read as empty: a blank box instead of "Select supplier".
 *  - #595.6  A supplier with no id was bound to `''`, which radix refuses;
 *            such rows are left out.
 *  - #600.4  "All 1 ordered items", "1 items marked as shipped" (said after
 *            the reload, so it was "0 items"), "all 1 items in this order".
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'

import type { WantedItem } from '@/composables/useInventoryLedger'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import ItemPage from '@/pages/inventory/shopping-list/[id].vue'
import OrderPage from '@/pages/inventory/orders/[ref].vue'
import { specGlobals } from '../utils/specGlobals'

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
  Button: { props: ['disabled'], emits: ['click'], template: '<button :disabled="disabled" @click="$emit(\'click\')"><slot /></button>' },
  Input: { props: ['modelValue'], template: '<input :value="modelValue" />' },
  Textarea: { props: ['modelValue'], template: '<textarea :value="modelValue" />' },
  Checkbox: { template: '<input type="checkbox" />' },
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
const COMPONENTS = { Select, SelectContent, SelectItem, SelectTrigger, SelectValue }

const HOPS = { id: 4, name: 'Cascade 100 g', price: 5.9, package_size: '100g', package_unit: 'g', package_size_value: 100 }
const SUPPLIERS = [{ id: 1, name: 'Example Homebrew Shop' }, { name: 'No id yet' }]

const row = (over: Partial<WantedItem>): WantedItem => ({
  id: 7,
  product_id: 4,
  product_name: 'Cascade 100 g',
  // The product comes with the row (#722.1).
  linked_product: HOPS,
  quantity: 2,
  unit: 'pkg',
  priority: 'normal',
  status: 'wanted',
  created_at: '',
  updated_at: '',
  ...over,
})

let wrapper: VueWrapper | null = null
let ledger: Record<string, ReturnType<typeof vi.fn>>
let toast: { success: ReturnType<typeof vi.fn>; error: ReturnType<typeof vi.fn> }

function stubData(items: WantedItem[]) {
  ledger = {
    fetchWantedItems: vi.fn(async () => items),
    // The order page reads the received rows too (#613).
    fetchOrderItems: vi.fn(async () => items),
    // The item page reads its own row (#607).
    fetchWantedItem: vi.fn(async (id: number) => items.find((i) => i.id === id)),
    fetchOrderAttachments: vi.fn(async () => []),
    markAsShipped: vi.fn(async () => ({})),
    receiveOrder: vi.fn(async () => ({})),
  }
  vi.stubGlobal('useInventoryLedger', () => ledger)
  vi.stubGlobal('useSupplierScraper', () => ({
    suppliers: ref(SUPPLIERS),
    products: ref([HOPS]),
    fetchSuppliers: vi.fn(async () => SUPPLIERS),
    fetchProducts: vi.fn(async () => [HOPS]),
  }))
}

async function mountPage(page: typeof ItemPage | typeof OrderPage) {
  wrapper = mount(page, { attachTo: document.body, global: { stubs: STUBS, components: COMPONENTS } })
  await flushPromises()
  await nextTick()
  return wrapper
}

/** The text of the Select trigger right after `label`. */
const triggerAfter = (w: VueWrapper, label: string) => {
  const labels = w.findAll('label')
  const at = labels.find((l) => l.text().replace('*', '').trim() === label)
  expect(at, `label ${label}`).toBeTruthy()
  return at!.element.parentElement!.querySelector('button[role="combobox"]')!.textContent!.trim()
}

/** The options of the Select trigger right after `label`, opened with the keyboard. */
const optionsAfter = async (w: VueWrapper, label: string) => {
  const at = w.findAll('label').find((l) => l.text().replace('*', '').trim() === label)!
  const trigger = at.element.parentElement!.querySelector<HTMLElement>('button[role="combobox"]')!
  trigger.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
  await flushPromises()
  return Array.from(document.querySelectorAll('[role="option"]')).map((o) => o.textContent!.trim())
}

const inputAfter = (w: VueWrapper, label: string) => {
  const at = w.findAll('label').find((l) => l.text().replace('*', '').trim() === label)!
  return at.element.parentElement!.querySelector('input')!
}

const clickButton = async (w: VueWrapper, text: string) => {
  const button = w.findAll('button').find((b) => b.text().includes(text))
  expect(button, `button ${text}`).toBeTruthy()
  await button!.trigger('click')
  await flushPromises()
  await nextTick()
}

beforeEach(() => {
  specGlobals.clearNuxtState?.()
  useState<unknown>('current-user', () => null).value = { id: 1, username: 'u', role: 'brewer', full_name: 'U' }
  useState<boolean>('current-user-loaded', () => false).value = true
  toast = { success: vi.fn(), error: vi.fn() }
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useNuxtApp', () => ({ $toast: toast }))
  vi.stubGlobal('useRoute', () => ({ params: { id: '7', ref: 'ORD-1' }, query: {} }))
  vi.stubGlobal('useUploadLimits', () => ({ checkUploadSize: vi.fn(async () => null) }))
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  document.body.innerHTML = ''
  vi.unstubAllGlobals()
})

describe('the shopping-list item page', () => {
  it('shows the product’s pack once: "/ 100g", not "/ 100gg" (#600 item 1)', async () => {
    stubData([row({})])
    const page = await mountPage(ItemPage)
    expect(page.text()).toContain('/ 100g')
    expect(page.text()).not.toContain('100gg')
  })

  it('shows "Select supplier" when the row has no supplier (#595 item 5)', async () => {
    stubData([row({})])
    const page = await mountPage(ItemPage)
    expect(triggerAfter(page, 'Supplier')).toBe('Select supplier')
  })

  it('offers only the suppliers with an id (#595 item 6)', async () => {
    stubData([row({})])
    const page = await mountPage(ItemPage)
    expect(await optionsAfter(page, 'Supplier')).toEqual(['Example Homebrew Shop'])
  })

  it('shows the row’s supplier when it has one', async () => {
    stubData([row({ ordered_from_supplier_id: 1 })])
    const page = await mountPage(ItemPage)
    expect(triggerAfter(page, 'Supplier')).toBe('Example Homebrew Shop')
  })

  it('pre-fills receiving 2 packs of 100 g as 200 g (#595 item 3)', async () => {
    stubData([row({ status: 'shipped', order_cost: 11.8 })])
    const page = await mountPage(ItemPage)
    expect(inputAfter(page, 'Received Quantity').value).toBe('200')
    expect(triggerAfter(page, 'Unit')).toBe('g')
    expect(Number(inputAfter(page, 'Unit Cost (€)').value)).toBeCloseTo(0.059, 6)
  })

  it('shows a "pkg" row’s unit in Item Details rather than a blank box', async () => {
    stubData([row({})])
    const page = await mountPage(ItemPage)
    expect(triggerAfter(page, 'Unit')).toBe('pkg')
  })
})

describe('the order page', () => {
  const ORDER = [
    row({ id: 7, status: 'shipped', order_reference: 'ORD-1', order_cost: 11.8 }),
    row({ id: 8, product_id: undefined, custom_name: 'Gypsum', quantity: 100, unit: 'g', status: 'ordered', order_reference: 'ORD-1' }),
  ]

  it('pre-fills receiving 2 packs of 100 g as 200 g (#595 item 3)', async () => {
    stubData(ORDER)
    const page = await mountPage(OrderPage)
    await clickButton(page, 'Receive')
    expect(inputAfter(page, 'Received Quantity').value).toBe('200')
    expect(triggerAfter(page, 'Unit')).toBe('g')
  })

  it('shows "Select supplier" in Edit Order when the order has no supplier, and only suppliers with an id (#595 items 5, 6)', async () => {
    stubData(ORDER)
    const page = await mountPage(OrderPage)
    await clickButton(page, 'Edit Order')
    expect(triggerAfter(page, 'Supplier')).toBe('Select supplier')
    expect(await optionsAfter(page, 'Supplier')).toEqual(['Example Homebrew Shop'])
  })

  it('words one item in the singular (#600 item 4)', async () => {
    stubData([ORDER[1]])
    const page = await mountPage(OrderPage)
    await clickButton(page, 'Edit Order')
    expect(page.text()).toContain('Changes apply to the 1 item in this order')
    await clickButton(page, 'Mark All as Shipped')
    expect(page.text()).toContain('The 1 ordered item will be marked as shipped')
    await clickButton(page, 'Mark Shipped')
    expect(toast.success).toHaveBeenCalledWith('1 item marked as shipped')
  })

  it('words several items in the plural', async () => {
    stubData([ORDER[1], { ...ORDER[1], id: 9 }])
    const page = await mountPage(OrderPage)
    await clickButton(page, 'Edit Order')
    expect(page.text()).toContain('Changes apply to all 2 items in this order')
    await clickButton(page, 'Mark All as Shipped')
    expect(page.text()).toContain('All 2 ordered items will be marked as shipped')
  })
})
