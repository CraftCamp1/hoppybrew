/**
 * The shopping-list item page after Receive (#607 item 1).
 *
 * The page loaded its row out of `GET /inventory/wanted`, which holds only
 * the active rows. Receive worked, the page re-read that list, the row was
 * no longer on it, and the page said "Error: Item not found" over a
 * successful receive. A received or cancelled row opened from the list's
 * status filter said the same.
 *
 * It now asks for its own row (`GET /inventory/wanted/{id}`), which answers
 * in any status. A received or cancelled row is shown, with its details as
 * text: there is no step left to take on it.
 *
 * And the order and ship steps answered with the bare row, without the
 * linked names, so a product row lost its title ("Shopping List Item") the
 * moment it was marked as ordered. #607 re-read the row after every step;
 * since #613 every step answers with the row as `GET /inventory/wanted/{id}`
 * gives it (Receive in its `item`), and the page shows that answer.
 *
 * #613 also: Receive is offered from wanted and ordered as well as shipped,
 * as the API and the list allow; a received row links to the stock item it
 * went to; and a received row cannot be deleted, so it offers no Delete.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'

import { useInventoryLedger, type WantedItem } from '@/composables/useInventoryLedger'
import ItemPage from '@/pages/inventory/shopping-list/[id].vue'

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

const HOPS = { id: 4, name: 'Cascade 100 g', price: 5.9, package_size: '100g', package_unit: 'g', package_size_value: 100, supplier_id: 1 }

/** The row as `GET /inventory/wanted/{id}` gives it: with the linked names. */
const row = (over: Partial<WantedItem> = {}): WantedItem => ({
  id: 7,
  product_id: 4,
  product_name: 'Cascade 100 g',
  // The product comes with the row (#722.1).
  linked_product: HOPS,
  supplier_name: 'Example Homebrew Shop',
  ordered_from_supplier_id: 1,
  quantity: 2,
  unit: 'pkg',
  priority: 'high',
  status: 'shipped',
  reason: 'Next IPA',
  notes: 'Fresh crop',
  order_reference: 'ORD-1',
  order_cost: 11.8,
  ordered_at: '2026-12-01T10:00:00Z',
  shipped_at: '2026-12-03T10:00:00Z',
  created_at: '',
  updated_at: '',
  ...over,
})

const notFound = () => Object.assign(new Error('Wanted item not found'), { status: 404 })

let wrapper: VueWrapper | null = null
let stored: WantedItem | null
let ledger: Record<string, ReturnType<typeof vi.fn>>
let toast: { success: ReturnType<typeof vi.fn>; error: ReturnType<typeof vi.fn> }

/** A ledger that keeps one row, as the API does. */
function stubLedger(item: WantedItem | null) {
  stored = item
  ledger = {
    // The list, as the API serves it by default: the active rows only.
    fetchWantedItems: vi.fn(async () =>
      stored && ['wanted', 'ordered', 'shipped'].includes(stored.status) ? [stored] : []
    ),
    fetchWantedItem: vi.fn(async (id: number) => {
      if (!stored || stored.id !== id) throw notFound()
      return { ...stored }
    }),
    // Each step answers with the row as GET gives it, linked names and all
    // (#613); Receive in its `item`, with the stock item it went to.
    receiveOrder: vi.fn(async (_id: number, form: { received_quantity: number; unit: string }) => {
      stored = {
        ...stored!,
        status: 'received',
        received_at: '2026-12-12T09:00:00Z',
        received_quantity: form.received_quantity,
        received_unit: form.unit,
        stock_item_id: 3,
        stock_item_name: 'Cascade',
      }
      return { message: 'Order received successfully', stock_item_id: 3, transaction_id: 9, wanted_item_id: 7, item: { ...stored } }
    }),
    markAsOrdered: vi.fn(async () => {
      stored = { ...stored!, status: 'ordered', ordered_at: '2026-12-12T09:00:00Z' }
      return { ...stored }
    }),
    markAsShipped: vi.fn(async () => {
      stored = { ...stored!, status: 'shipped', shipped_at: '2026-12-12T09:00:00Z' }
      return { ...stored }
    }),
    updateWantedItem: vi.fn(async (_id: number, updates: Partial<WantedItem>) => {
      stored = { ...stored!, ...updates }
      return { ...stored }
    }),
  }
  vi.stubGlobal('useInventoryLedger', () => ledger)
}

function setRole(role: string) {
  useState<unknown>('current-user', () => null).value = { id: 1, username: 'u', role, full_name: 'U' }
  useState<boolean>('current-user-loaded', () => false).value = true
}

async function mountPage() {
  wrapper = mount(ItemPage, { global: { stubs: STUBS } })
  await flushPromises()
  await nextTick()
  return wrapper
}

const buttons = (w: VueWrapper) => w.findAll('button').map((b) => b.text().trim())

const click = async (w: VueWrapper, text: string) => {
  const button = w.findAll('button').find((b) => b.text().includes(text))
  expect(button, `button ${text}`).toBeTruthy()
  await button!.trigger('click')
  await flushPromises()
  await nextTick()
}

beforeEach(() => {
  ;(globalThis as { clearNuxtState?: () => void }).clearNuxtState?.()
  setRole('brewer')
  toast = { success: vi.fn(), error: vi.fn() }
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useNuxtApp', () => ({ $toast: toast }))
  vi.stubGlobal('useRoute', () => ({ params: { id: '7' }, query: {} }))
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

describe('loading the item', () => {
  it('asks for its own row by id, not for the list', async () => {
    stubLedger(row())
    await mountPage()
    expect(ledger.fetchWantedItem).toHaveBeenCalledWith(7)
    expect(ledger.fetchWantedItems).not.toHaveBeenCalled()
  })

  it('says "Item not found" for a row that does not exist', async () => {
    stubLedger(null)
    const page = await mountPage()
    expect(page.text()).toContain('Item not found')
    expect(page.text()).not.toContain('Wanted item not found')
  })

  it('says "Item not found" for an id that is not a number, without asking', async () => {
    stubLedger(row())
    vi.stubGlobal('useRoute', () => ({ params: { id: 'abc' }, query: {} }))
    const page = await mountPage()
    expect(page.text()).toContain('Item not found')
    expect(ledger.fetchWantedItem).not.toHaveBeenCalled()
  })

  it('shows another failure as it is', async () => {
    stubLedger(row())
    ledger.fetchWantedItem.mockRejectedValueOnce(Object.assign(new Error('Service unavailable'), { status: 503 }))
    const page = await mountPage()
    expect(page.text()).toContain('Service unavailable')
  })
})

describe('after Receive', () => {
  it('shows the received item instead of "Item not found"', async () => {
    stubLedger(row())
    const page = await mountPage()
    expect(page.text()).toContain('Receive Order')

    await click(page, 'Receive & Add to Inventory')

    expect(ledger.receiveOrder).toHaveBeenCalledTimes(1)
    expect(toast.success).toHaveBeenCalledWith('Received and added to inventory')
    expect(toast.error).not.toHaveBeenCalled()
    const text = page.text()
    expect(text).not.toContain('Item not found')
    expect(text).not.toContain('Error')
    expect(text).toContain('Cascade 100 g')
    // Order History has the receipt.
    expect(text).toContain('Qty Received')
    expect(text).toContain('12 Dec 2026')
  })

  it('offers no step and no form on the received item, and says why', async () => {
    stubLedger(row())
    const page = await mountPage()
    await click(page, 'Receive & Add to Inventory')

    const text = page.text()
    expect(text).not.toContain('Receive Order')
    expect(text).not.toContain('Save Changes')
    expect(page.findAll('input, textarea')).toHaveLength(0)
    // No Delete either: a received row is the record of its purchase (#613).
    expect(buttons(page)).toEqual([])
    expect(page.find('[data-testid="shopping-list-item-closed"]').text()).toContain('received on 12 Dec 2026')
    // The details are still there to read.
    expect(text).toContain('Next IPA')
    expect(text).toContain('Fresh crop')
    expect(text).toContain('High')
  })

  it('shows the row Receive answers with, without reading it again (#613)', async () => {
    stubLedger(row())
    const page = await mountPage()

    await click(page, 'Receive & Add to Inventory')

    expect(ledger.fetchWantedItem).toHaveBeenCalledTimes(1)
    expect(page.text()).toContain('Qty Received')
    expect(page.text()).not.toContain('Receive Order')
  })

  it('reads Qty Received in the unit it was received in (#613 item 5)', async () => {
    // 2 packs of 100 g are pre-filled, and received, as 200 g.
    stubLedger(row())
    const page = await mountPage()

    await click(page, 'Receive & Add to Inventory')

    const dt = page.findAll('dt').find((d) => d.text().trim() === 'Qty Received')!
    expect(dt.element.nextElementSibling!.textContent!.replace(/\s+/g, ' ').trim()).toBe('200 g')
  })

  it('links to the stock item the purchase went to (#613)', async () => {
    stubLedger(row())
    const page = await mountPage()

    await click(page, 'Receive & Add to Inventory')

    const link = page.find('[data-testid="shopping-list-item-stock-item"]')
    expect(link.exists()).toBe(true)
    expect(link.attributes('href')).toBe('/inventory/items/3')
    expect(link.text()).toBe('Cascade')
  })

  it('leaves the form as it was when the receive itself is refused', async () => {
    stubLedger(row())
    const page = await mountPage()
    ledger.receiveOrder.mockRejectedValueOnce(Object.assign(new Error('This item was already received'), { status: 409 }))

    await click(page, 'Receive & Add to Inventory')

    expect(toast.error).toHaveBeenCalledWith('This item was already received')
    expect(toast.success).not.toHaveBeenCalled()
    expect(page.text()).toContain('Receive Order')
  })
})

describe('a closed item opened from the list', () => {
  it('shows a received item', async () => {
    stubLedger(row({ status: 'received', received_at: '2026-12-10T09:00:00Z', received_quantity: 200 }))
    const page = await mountPage()
    const text = page.text()
    expect(text).toContain('Cascade 100 g')
    expect(text).toContain('Qty Received')
    expect(text).not.toContain('Item not found')
    expect(text).not.toContain('Save Changes')
    expect(page.findAll('input, textarea')).toHaveLength(0)
  })

  it('shows a cancelled item as cancelled, with nothing to do on it', async () => {
    stubLedger(row({ status: 'cancelled', ordered_at: undefined, shipped_at: undefined }))
    const page = await mountPage()
    const text = page.text()
    expect(text).toContain('Cascade 100 g')
    expect(page.findAll('.badge').map((b) => b.text())).toContain('Cancelled')
    expect(page.find('[data-testid="shopping-list-item-closed"]').text()).toContain('cancelled')
    expect(text).not.toContain('Mark as Ordered')
    expect(text).not.toContain('Save Changes')
    // A cancelled row has nothing on the ledger: it can still be deleted.
    expect(buttons(page)).toEqual([''])
  })

  it('links a received row to its stock item, and offers no Delete (#613)', async () => {
    stubLedger(row({
      status: 'received', received_at: '2026-12-10T09:00:00Z', received_quantity: 200,
      stock_item_id: 5, stock_item_name: 'Cascade (freezer)',
    }))
    const page = await mountPage()
    const link = page.find('[data-testid="shopping-list-item-stock-item"]')
    expect(link.attributes('href')).toBe('/inventory/items/5')
    expect(link.text()).toBe('Cascade (freezer)')
    expect(buttons(page)).toEqual([])
    expect(page.find('[data-testid="shopping-list-item-closed"]').text()).toContain('kept as the record')
  })

  it('shows no stock-item link on an older received row that has none', async () => {
    stubLedger(row({ status: 'received', received_at: '2026-12-10T09:00:00Z', received_quantity: 200 }))
    const page = await mountPage()
    expect(page.find('[data-testid="shopping-list-item-stock-item"]').exists()).toBe(false)
  })

  it('shows a viewer a received item, with the viewer’s note only', async () => {
    setRole('viewer')
    stubLedger(row({ status: 'received', received_at: '2026-12-10T09:00:00Z', received_quantity: 200 }))
    const page = await mountPage()
    expect(page.text()).toContain('Read-only account')
    expect(page.find('[data-testid="shopping-list-item-closed"]').exists()).toBe(false)
    expect(buttons(page)).toEqual([])
    expect(page.text()).toContain('Qty Received')
  })
})

describe('the other steps', () => {
  it('keeps the product’s name and the supplier after Mark as Ordered', async () => {
    stubLedger(row({ status: 'wanted', ordered_at: undefined, shipped_at: undefined, order_reference: undefined }))
    const page = await mountPage()

    await click(page, 'Mark as Ordered')

    expect(ledger.markAsOrdered).toHaveBeenCalledTimes(1)
    const text = page.text()
    expect(text).toContain('Cascade 100 g')
    expect(text).not.toContain('Shopping List Item')
    expect(text).toContain('Mark as Shipped')
    expect(page.findAll('dd').map((d) => d.text())).toContain('Example Homebrew Shop')
  })

  it('keeps them after Mark as Shipped and after Save Changes', async () => {
    stubLedger(row({ status: 'ordered', shipped_at: undefined }))
    const page = await mountPage()

    await click(page, 'Mark as Shipped')
    expect(page.text()).toContain('Receive Order')
    expect(page.find('h1').text()).toBe('Cascade 100 g')

    await click(page, 'Save Changes')
    expect(toast.success).toHaveBeenLastCalledWith('Saved')
    expect(page.find('h1').text()).toBe('Cascade 100 g')
  })

  it('shows each step’s answer without reading the row again (#613)', async () => {
    stubLedger(row({ status: 'wanted', ordered_at: undefined, shipped_at: undefined, order_reference: undefined }))
    const page = await mountPage()

    await click(page, 'Mark as Ordered')
    await click(page, 'Mark as Shipped')
    await click(page, 'Save Changes')

    expect(ledger.fetchWantedItem).toHaveBeenCalledTimes(1)
    expect(page.find('h1').text()).toBe('Cascade 100 g')
    expect(page.findAll('dd').map((d) => d.text())).toContain('Example Homebrew Shop')
  })

  it('shows the estimate the save answers with (#613)', async () => {
    stubLedger(row({ status: 'wanted', estimated_cost: 11.8 }))
    ledger.updateWantedItem.mockImplementationOnce(async () => {
      // The API works the estimate out again for the new quantity.
      stored = { ...stored!, quantity: 3, estimated_cost: 17.7 }
      return { ...stored }
    })
    const page = await mountPage()

    await click(page, 'Save Changes')

    const estimate = page.findAll('label').find((l) => l.text().startsWith('Est. Cost'))!
    expect(estimate.element.parentElement!.querySelector('input')!.value).toBe('17.7')
  })
})

describe('Receive before the item is shipped (#613)', () => {
  for (const status of ['wanted', 'ordered'] as const) {
    it(`is offered on a ${status} item, behind a button`, async () => {
      stubLedger(row({ status, shipped_at: undefined, ...(status === 'wanted' ? { ordered_at: undefined } : {}) }))
      const page = await mountPage()
      expect(page.text()).not.toContain('Receive & Add to Inventory')

      await click(page, 'Receive now')

      expect(page.text()).toContain('Receive & Add to Inventory')
      await click(page, 'Receive & Add to Inventory')
      expect(ledger.receiveOrder).toHaveBeenCalledTimes(1)
      expect(page.text()).toContain('Qty Received')
      expect(page.text()).not.toContain('Receive now')
    })
  }

  it('shows the form straight away on a shipped item', async () => {
    stubLedger(row())
    const page = await mountPage()
    expect(page.text()).toContain('Receive & Add to Inventory')
    expect(page.text()).not.toContain('Receive now')
  })

  it('is not offered to a viewer', async () => {
    setRole('viewer')
    stubLedger(row({ status: 'wanted' }))
    const page = await mountPage()
    expect(page.text()).not.toContain('Receive now')
    expect(page.text()).not.toContain('Receive & Add to Inventory')
  })
})

describe('useInventoryLedger().fetchWantedItem', () => {
  it('reads GET /inventory/wanted/{id}', async () => {
    vi.unstubAllGlobals()
    const calls: { url: string; method: string }[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init: RequestInit = {}) => {
        calls.push({ url, method: init.method || 'GET' })
        return { ok: true, status: 200, json: async () => row({ status: 'received' }) }
      })
    )

    const item = await useInventoryLedger().fetchWantedItem(7)

    expect(calls).toHaveLength(1)
    expect(calls[0].url).toMatch(/\/api\/inventory\/wanted\/7$/)
    expect(calls[0].method).toBe('GET')
    expect(item.status).toBe('received')
  })

  it('passes the API’s 404 on with its status', async () => {
    vi.unstubAllGlobals()
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => ({ ok: false, status: 404, json: async () => ({ detail: 'Wanted item not found' }) }))
    )

    await expect(useInventoryLedger().fetchWantedItem(7)).rejects.toMatchObject({
      message: 'Wanted item not found',
      status: 404,
    })
  })
})
