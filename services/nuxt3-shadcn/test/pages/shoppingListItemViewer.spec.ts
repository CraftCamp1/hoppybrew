/**
 * The shopping-list item page and the order header row (#589).
 *
 * PR #588 made the list read-only for a viewer, but the item page behind each
 * row (`/inventory/shopping-list/[id]`) still offered Delete, Mark as Ordered
 * / Shipped / Receive and the editable Item Details with Save -- every one
 * refused by the API -- and asked for the suppliers, which a viewer may not
 * read. It now shows a viewer the item and a note, as the list does.
 *
 * And the order header row said "1 items".
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import type { WantedItem } from '@/composables/useInventoryLedger'
import ShoppingListOrderRow from '@/components/inventory/shopping-list/ShoppingListOrderRow.vue'
import ItemPage from '@/pages/inventory/shopping-list/[id].vue'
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
  Button: { props: ['disabled'], template: '<button :disabled="disabled"><slot /></button>' },
  Input: { props: ['modelValue'], template: '<input :value="modelValue" />' },
  Textarea: { props: ['modelValue'], template: '<textarea :value="modelValue" />' },
  Checkbox: { template: '<input type="checkbox" />' },
  Select: slot,
  SelectTrigger: slot,
  SelectValue: true,
  SelectContent: slot,
  SelectItem: { props: ['value'], template: '<div class="option"><slot /></div>' },
}

const ITEM: WantedItem = {
  id: 7,
  custom_name: 'Cascade',
  quantity: 200,
  unit: 'g',
  priority: 'high',
  status: 'wanted',
  reason: 'Next IPA',
  notes: 'Fresh crop',
  estimated_cost: 19.8,
  created_at: '',
  updated_at: '',
}

let fetchSuppliers: ReturnType<typeof vi.fn>
let wrapper: VueWrapper | null = null

function setRole(role: string) {
  useState<unknown>('current-user', () => null).value = { id: 1, username: 'u', role, full_name: 'U' }
  useState<boolean>('current-user-loaded', () => false).value = true
}

async function mountPage(status: WantedItem['status'] = 'wanted') {
  vi.stubGlobal('useInventoryLedger', () => ({
    fetchWantedItem: vi.fn(async () => ({ ...ITEM, status })),
  }))
  vi.stubGlobal('useSupplierScraper', () => ({
    suppliers: ref([{ id: 1, name: 'Example Homebrew Shop' }]),
    products: ref([]),
    fetchSuppliers,
    fetchProducts: vi.fn(async () => []),
  }))
  wrapper = mount(ItemPage, { global: { stubs: STUBS } })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  specGlobals.clearNuxtState?.()
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useRoute', () => ({ params: { id: '7' }, query: {} }))
  fetchSuppliers = vi.fn(async () => [])
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

const buttons = (w: VueWrapper) => w.findAll('button').map((b) => b.text().trim())

describe('the shopping-list item page for a viewer', () => {
  it.each(['wanted', 'ordered', 'shipped'] as const)(
    'shows a %s item with no write controls, and says why',
    async (status) => {
      setRole('viewer')
      const page = await mountPage(status)
      const text = page.text()
      expect(text).toContain('Cascade')
      expect(text).toContain('Read-only account')
      expect(buttons(page)).toEqual([])
      expect(page.findAll('input, textarea')).toHaveLength(0)
      expect(text).not.toContain('Mark as Ordered')
      expect(text).not.toContain('Mark as Shipped')
      expect(text).not.toContain('Receive Order')
      expect(text).not.toContain('Save Changes')
      // The details are still there to read.
      expect(text).toContain('Next IPA')
      expect(text).toContain('Fresh crop')
      expect(text).toContain('High')
    }
  )

  it('does not ask for the suppliers, which a viewer may not read', async () => {
    setRole('viewer')
    await mountPage()
    expect(fetchSuppliers).not.toHaveBeenCalled()
  })
})

describe('the shopping-list item page for a brewer', () => {
  it('keeps Delete, the workflow step and the editable details', async () => {
    setRole('brewer')
    const page = await mountPage('wanted')
    expect(page.text()).not.toContain('Read-only account')
    // Receive is offered from wanted too, behind "Receive now" (#613).
    expect(buttons(page)).toEqual(['', 'Mark as Ordered', 'Receive now', 'Save Changes'])
    expect(page.findAll('input, textarea').length).toBeGreaterThan(0)
    expect(fetchSuppliers).toHaveBeenCalled()
  })
})

describe('the order header row', () => {
  const row = (count: number) =>
    mount(ShoppingListOrderRow, {
      props: { orderRef: 'ORD-1', info: { total: 0, count, supplier_name: 'Example Homebrew Shop' }, collapsed: false },
      global: { stubs: { Icon: true } },
      attachTo: document.createElement('tbody'),
    }).text()

  it('says "1 item", and "items" for any other count', () => {
    expect(row(1)).toContain('1 item')
    expect(row(1)).not.toContain('1 items')
    expect(row(2)).toContain('2 items')
  })
})
