/**
 * The shopping list's pieces (#66), split out of
 * pages/inventory/shopping-list/index.vue: what each shows from its props and
 * which events it sends up to the page.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { WantedItem } from '@/composables/useInventoryLedger'
import { shoppingListStats, wantedOrderKey } from '@/composables/shoppingList'
import ShoppingListBulkBar from '@/components/inventory/shopping-list/ShoppingListBulkBar.vue'
import ShoppingListCardGrid from '@/components/inventory/shopping-list/ShoppingListCardGrid.vue'
import ShoppingListFilters from '@/components/inventory/shopping-list/ShoppingListFilters.vue'
import ShoppingListGroupTable from '@/components/inventory/shopping-list/ShoppingListGroupTable.vue'
import ShoppingListHeader from '@/components/inventory/shopping-list/ShoppingListHeader.vue'
import ShoppingListStats from '@/components/inventory/shopping-list/ShoppingListStats.vue'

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

const ITEMS = [
  item({ id: 1, custom_name: 'SafAle US-05', status: 'ordered', order_reference: 'ORD-1', order_cost: 12.6, supplier_name: 'Hopfen', ordered_from_supplier_id: 2, product_id: 3 }),
  // One order is one supplier's rows with the reference (#701).
  item({ id: 2, custom_name: 'Irish Moss', status: 'ordered', order_reference: 'ORD-1', order_cost: 3.2, ordered_from_supplier_id: 2 }),
  item({ id: 3, custom_name: 'Gypsum', status: 'shipped', estimated_cost: 2 }),
  item({ id: 4, custom_name: 'Star San', status: 'wanted', reason: 'Sanitiser' }),
]

describe('ShoppingListHeader and ShoppingListStats', () => {
  it('sends the links and Add Item up', async () => {
    const wrapper = mount(ShoppingListHeader, { global })
    const buttons = wrapper.findAll('button')
    await buttons[0].trigger('click')
    await buttons[3].trigger('click')
    expect(wrapper.emitted('go')).toEqual([['/inventory/orders']])
    expect(wrapper.emitted('add')).toHaveLength(1)
  })

  it('shows the totals with VAT and filters from the first two cards', async () => {
    const stats = shoppingListStats(ITEMS, new Map())
    const wrapper = mount(ShoppingListStats, { props: { stats }, global })
    expect(wrapper.text()).toContain('Ordered / Shipped 321,36')
    expect(wrapper.text()).toContain('excl. VAT: 17,80')
    // No VAT rate set and nothing wanted costed: the Wanted card names no
    // rate (2.1.1). The ordered rows predate 2.1.1, at the old 20 %.
    expect(wrapper.text()).toContain('Wanted 1– Ordered')
    expect(wrapper.text()).toContain('VAT 20%: 3,56')
    const cards = wrapper.findAll('.cursor-pointer')
    await cards[0].trigger('click')
    await cards[1].trigger('click')
    // Ordered / Shipped covers both statuses (#581).
    expect(wrapper.emitted('filter')).toEqual([['wanted'], ['in_progress']])
  })
})

describe('ShoppingListFilters', () => {
  it('passes the search and the view up by v-model', async () => {
    const wrapper = mount(ShoppingListFilters, {
      props: { search: '', status: 'all', priority: 'all', groupBy: 'status', viewMode: 'table' } as any,
      global,
    })
    await wrapper.find('input[placeholder="Search items..."]').setValue('cas')
    expect(wrapper.emitted('update:search')).toEqual([['cas']])
    await wrapper.find('button[title="Card view"]').trigger('click')
    expect(wrapper.emitted('update:viewMode')).toEqual([['cards']])
    expect(wrapper.find('button[title="Card view"]').classes()).toContain('bg-muted')
    expect(wrapper.find('button[title="Table view"]').classes()).not.toContain('bg-muted')
  })
})

describe('ShoppingListGroupTable', () => {
  const mountTable = (over: Record<string, unknown> = {}) =>
    mount(ShoppingListGroupTable, {
      props: {
        groupName: 'Ordered',
        groupItems: ITEMS.slice(0, 3),
        groupBy: 'status',
        allSelected: false,
        indeterminate: false,
        isSelected: (i: WantedItem) => i.id === 2,
        isOrderCollapsed: () => false,
        getItemImage: (): null => null,
        getItemLineCost: (): null => null,
        ...over,
      } as any,
      global,
    })

  it('puts one header row over the items of an order, with its total incl. VAT', () => {
    const wrapper = mountTable()
    const rows = wrapper.findAll('tbody tr')
    expect(rows).toHaveLength(4)
    expect(rows[0].text()).toContain('Order #ORD-1')
    expect(rows[0].text()).toContain('2 items')
    expect(rows[0].text()).toContain('18,96 €')
    expect(rows[2].classes()).toContain('bg-primary/5')
    expect(wrapper.text()).not.toContain('Status')
    expect(wrapper.find('h2').text()).toContain('Ordered')
  })

  it('hides a folded order’s items, and shows the status column when not grouped by status', () => {
    // Folded by order: its supplier and its reference (#701).
    const wrapper = mountTable({ isOrderCollapsed: (key: string) => key === wantedOrderKey(ITEMS[0]), groupBy: 'none' })
    const rows = wrapper.findAll('tbody tr')
    expect(rows[1].attributes('style')).toContain('display: none')
    expect(rows[3].attributes('style') ?? '').not.toContain('display: none')
    expect(wrapper.findAll('th').map((th) => th.text())).toContain('Status')
    expect(rows[0].find('button').attributes('title')).toBe('Expand')
  })

  it('sends each row action up with its item', async () => {
    const wrapper = mountTable()
    const rows = wrapper.findAll('tbody tr')
    await rows[0].trigger('click')
    await rows[0].find('button').trigger('click')
    await rows[1].trigger('click')
    await rows[1].find('button[title="Mark as Shipped"]').trigger('click')
    await rows[3].find('button[title="Receive Order"]').trigger('click')
    await rows[3].find('button.text-destructive').trigger('click')
    await rows[1].find('span.font-medium').trigger('click')
    // With the supplier, for the order page's address (#715.4).
    expect(wrapper.emitted('openOrder')).toEqual([['ORD-1', 2]])
    expect(wrapper.emitted('toggleOrder')?.[0][0]).toBe(wantedOrderKey(ITEMS[0]))
    expect(wrapper.emitted('open')).toEqual([[ITEMS[0]]])
    expect(wrapper.emitted('ship')).toEqual([[ITEMS[0]]])
    expect(wrapper.emitted('receive')).toEqual([[ITEMS[2]]])
    expect(wrapper.emitted('delete')).toEqual([[ITEMS[2]]])
    expect(wrapper.emitted('openProduct')).toEqual([[3]])
  })
})

describe('ShoppingListCardGrid', () => {
  it('offers the next step for each status, and sends it up', async () => {
    const wrapper = mount(ShoppingListCardGrid, {
      props: { items: ITEMS, isSelected: (i: WantedItem) => i.id === 4, getItemImage: () => null, getItemLineCost: () => null },
      global,
    })
    const cards = wrapper.findAll('.flex-col.cursor-pointer')
    expect(cards).toHaveLength(4)
    expect(cards[3].classes()).toContain('ring-2')
    expect(cards[0].text()).toContain('12,60 €')
    expect(cards[2].text()).toContain('2,00 €')
    await cards[3].find('button[title="Mark as Ordered"]').trigger('click')
    await cards[1].find('button[title="Mark as Shipped"]').trigger('click')
    await cards[2].find('button[title="Receive Order"]').trigger('click')
    await cards[0].find('button[title="Delete"]').trigger('click')
    expect(wrapper.emitted('order')).toEqual([[ITEMS[3]]])
    expect(wrapper.emitted('ship')).toEqual([[ITEMS[1]]])
    expect(wrapper.emitted('receive')).toEqual([[ITEMS[2]]])
    expect(wrapper.emitted('delete')).toEqual([[ITEMS[0]]])
    expect(wrapper.emitted('open')).toBeUndefined()
  })
})

describe('a received row (#613)', () => {
  // The list shows received rows under its status filter. Such a row is the
  // record of a purchase on the stock ledger, and the API refuses to delete it.
  const RECEIVED = item({ id: 5, custom_name: 'Pale Ale Malt', status: 'received', order_reference: 'ORD-2' })
  const CANCELLED = item({ id: 6, custom_name: 'Lactose', status: 'cancelled' })

  it('offers no Delete in the table, while a cancelled row still does', () => {
    const wrapper = mount(ShoppingListGroupTable, {
      props: {
        groupName: 'Done',
        groupItems: [RECEIVED, CANCELLED],
        groupBy: 'none',
        allSelected: false,
        indeterminate: false,
        isSelected: () => false,
        isOrderCollapsed: () => false,
        getItemImage: (): null => null,
        getItemLineCost: (): null => null,
      } as any,
      global,
    })
    const rows = wrapper.findAll('tbody tr').filter((r) => r.text().includes('Pale Ale Malt') || r.text().includes('Lactose'))
    const received = rows.find((r) => r.text().includes('Pale Ale Malt'))!
    const cancelled = rows.find((r) => r.text().includes('Lactose'))!
    expect(received.find('button.text-destructive').exists()).toBe(false)
    expect(cancelled.find('button.text-destructive').exists()).toBe(true)
  })

  it('offers no Delete on its card', () => {
    const wrapper = mount(ShoppingListCardGrid, {
      props: { items: [RECEIVED, CANCELLED], isSelected: () => false, getItemImage: () => null, getItemLineCost: () => null },
      global,
    })
    const cards = wrapper.findAll('.flex-col.cursor-pointer')
    expect(cards[0].find('button[title="Delete"]').exists()).toBe(false)
    expect(cards[1].find('button[title="Delete"]').exists()).toBe(true)
  })
})

describe('ShoppingListBulkBar', () => {
  it('shows only while something is ticked, and orders only wanted items', async () => {
    expect(mount(ShoppingListBulkBar, { props: { count: 0, wantedCount: 0 }, global }).text()).toBe('')
    const none = mount(ShoppingListBulkBar, { props: { count: 1, wantedCount: 0 }, global })
    expect(none.text()).toContain('1 item selected')
    expect(none.findAll('button')[0].attributes('disabled')).toBeDefined()
    const wrapper = mount(ShoppingListBulkBar, { props: { count: 3, wantedCount: 2 }, global })
    expect(wrapper.text()).toContain('3 items selected')
    expect(wrapper.text()).toContain('(2)')
    await wrapper.findAll('button')[0].trigger('click')
    await wrapper.find('button[title="Clear selection"]').trigger('click')
    expect(wrapper.emitted('order')).toHaveLength(1)
    expect(wrapper.emitted('clear')).toHaveLength(1)
  })
})
