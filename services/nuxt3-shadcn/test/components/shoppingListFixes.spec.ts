/**
 * The shopping-list fixes of #581, component by component: the order header
 * with no cost, a viewer's read-only list, the empty state that knows about
 * filters, the supplier the order dialogs open with, and what a partly failed
 * bulk order shows.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'

import type { WantedItem } from '@/composables/useInventoryLedger'
import ShoppingListBulkOrderDialog from '@/components/inventory/shopping-list/ShoppingListBulkOrderDialog.vue'
import ShoppingListCardGrid from '@/components/inventory/shopping-list/ShoppingListCardGrid.vue'
import ShoppingListGroupTable from '@/components/inventory/shopping-list/ShoppingListGroupTable.vue'
import ShoppingListHeader from '@/components/inventory/shopping-list/ShoppingListHeader.vue'
import ShoppingListOrderDialog from '@/components/inventory/shopping-list/ShoppingListOrderDialog.vue'
import ShoppingListOrderRow from '@/components/inventory/shopping-list/ShoppingListOrderRow.vue'

const global = { stubs: { Icon: true, NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } }

const item = (over: Partial<WantedItem>): WantedItem => ({
  id: 1,
  quantity: 1,
  priority: 'normal',
  status: 'wanted',
  created_at: '',
  updated_at: '',
  ...over,
})

const SUPPLIERS = [
  { id: 1, name: 'Example Homebrew Shop', website_url: '', country_code: 'SK', currency: 'EUR', is_active: true },
  { id: 2, name: 'Hopfen', website_url: '', country_code: 'DE', currency: 'EUR', is_active: true },
]

afterEach(() => {
  document.body.innerHTML = ''
})

describe('ShoppingListOrderRow', () => {
  const row = (total: number, gross = total * 1.2) =>
    mount(ShoppingListOrderRow, {
      props: { orderRef: 'ORD-1', info: { total, gross, count: 2, supplier_name: 'Example Homebrew Shop' }, collapsed: false },
      global,
      attachTo: document.createElement('tbody'),
    })

  it('shows the total with VAT for an order with a cost', () => {
    expect(row(15).text()).toMatch(/18,00\s€ incl. VAT/)
  })

  it('says no "incl. VAT" for an order at no VAT (2.1.1)', () => {
    const text = row(15, 15).text()
    expect(text).toMatch(/15,00\s€/)
    expect(text).not.toContain('incl. VAT')
  })

  it('shows no "– incl. VAT" for an order with no cost (a bulk order sends none)', () => {
    const text = row(0).text()
    expect(text).not.toContain('incl. VAT')
    expect(text).not.toContain('–')
    expect(text).toContain('Order #ORD-1')
  })
})

describe('a viewer’s shopping list', () => {
  const ITEMS = [
    item({ id: 1, custom_name: 'Cascade', status: 'wanted', supplier_name: 'Example Homebrew Shop', ordered_from_supplier_id: 1 }),
    item({ id: 2, custom_name: 'US-05', status: 'ordered' }),
    item({ id: 3, custom_name: 'Gypsum', status: 'shipped' }),
  ]

  const table = (readOnly: boolean) =>
    mount(ShoppingListGroupTable, {
      props: {
        groupName: 'All Items',
        groupItems: ITEMS,
        groupBy: 'none',
        allSelected: false,
        indeterminate: false,
        isSelected: () => false,
        isOrderCollapsed: () => false,
        getItemImage: () => null,
        getItemLineCost: () => null,
        readOnly,
      },
      global,
    })

  it('has no tick boxes and no buttons in the table, and the supplier is not a link', () => {
    const viewer = table(true)
    expect(viewer.findAll('input[type="checkbox"]')).toHaveLength(0)
    expect(viewer.findAll('tbody button')).toHaveLength(0)
    expect(viewer.find('tbody a').exists()).toBe(false)
    expect(viewer.text()).toContain('Example Homebrew Shop')

    const brewer = table(false)
    expect(brewer.findAll('input[type="checkbox"]').length).toBe(4)
    expect(brewer.findAll('tbody button').length).toBe(6)
    expect(brewer.find('tbody a').attributes('href')).toBe('/suppliers/1')
  })

  it('has no tick boxes and no buttons on the cards', () => {
    const props = { items: ITEMS, isSelected: () => false, getItemImage: (): null => null, getItemLineCost: (): null => null }
    const viewer = mount(ShoppingListCardGrid, { props: { ...props, readOnly: true }, global })
    expect(viewer.findAll('input[type="checkbox"]')).toHaveLength(0)
    expect(viewer.findAll('button')).toHaveLength(0)
    const brewer = mount(ShoppingListCardGrid, { props, global })
    expect(brewer.findAll('button').length).toBeGreaterThan(0)
  })

  it('has no Add Item in the header, and keeps the links', () => {
    const viewer = mount(ShoppingListHeader, { props: { readOnly: true }, global })
    expect(viewer.text()).not.toContain('Add Item')
    expect(viewer.text()).toContain('Orders')
    expect(mount(ShoppingListHeader, { global }).text()).toContain('Add Item')
  })
})

// The empty and no-match panels are the shared list page's now (#122): see
// "/inventory/shopping-list" in test/pages/listPagesScaffoldRest.spec.ts.

describe('the order dialogs’ supplier box', () => {
  const trigger = () => document.body.querySelector('[role="combobox"]') as HTMLElement

  it('shows the supplier Mark as Ordered starts with', async () => {
    mount(ShoppingListOrderDialog, {
      props: {
        open: true,
        form: { supplier_id: 2, order_reference: '', notes: '' },
        itemName: 'Cascade',
        suppliers: SUPPLIERS,
      },
      global,
      attachTo: document.body,
    })
    await flushPromises()
    expect(trigger().textContent?.trim()).toBe('Hopfen')
  })

  it('shows the placeholder, not an empty box, when there is no supplier yet', async () => {
    mount(ShoppingListOrderDialog, {
      props: {
        open: true,
        form: { supplier_id: 0, order_reference: '', notes: '' },
        itemName: 'Cascade',
        suppliers: SUPPLIERS,
      },
      global,
      attachTo: document.body,
    })
    await flushPromises()
    expect(trigger().textContent?.trim()).toBe('Select supplier')
  })

  it('shows the pre-selected supplier in Create Order, and lists what failed last time', async () => {
    mount(ShoppingListBulkOrderDialog, {
      props: {
        open: true,
        form: { supplier_id: 1, order_reference: '', notes: '' },
        selectedCount: 1,
        wantedItems: [item({ id: 7, custom_name: 'Star San' })],
        suppliers: SUPPLIERS,
        getItemImage: () => null,
        failures: [{ id: 7, name: 'Star San', reason: 'Supplier not found' }],
      },
      global,
      attachTo: document.body,
    })
    await flushPromises()
    expect(trigger().textContent?.trim()).toBe('Example Homebrew Shop')
    const failures = document.body.querySelector('[data-testid="bulk-order-failures"]')
    expect(failures?.textContent).toContain('1 item was not ordered')
    expect(failures?.textContent).toContain('Star San: Supplier not found')
  })
})
