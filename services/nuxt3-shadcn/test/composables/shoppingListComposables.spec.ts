/**
 * The shopping list's composables (#66): the list and its filters
 * (useShoppingList), the bulk selection (useShoppingListSelection) and the
 * dialogs' actions (useShoppingListActions). The ledger is a fake, so what is
 * asked of it, and in which order, is what is checked.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'

import type { WantedItem } from '@/composables/useInventoryLedger'
import { useShoppingList } from '@/composables/useShoppingList'
import { useShoppingListActions } from '@/composables/useShoppingListActions'
import { useShoppingListSelection } from '@/composables/useShoppingListSelection'

const withSetup = <T>(fn: () => T): T => {
  let result!: T
  mount(defineComponent({ setup() { result = fn(); return () => h('div') } }))
  return result
}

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
  // The product comes with the row (#722.1), not from a catalogue list.
  item({
    id: 1, custom_name: 'Cascade', product_id: 1, quantity: 200, unit: 'g', ordered_from_supplier_id: 1,
    linked_product: { id: 1, price: 6.5, price_per_unit: 0.065, package_size: '100g', package_unit: 'g', package_size_value: 100, image_url: '/c.png' },
  }),
  item({ id: 2, custom_name: 'Star San', estimated_cost: 18.5 }),
  item({ id: 3, custom_name: 'US-05', status: 'ordered', order_reference: 'ORD-1' }),
]

const fakeLedger = (fail?: string, failStatus?: Record<string, number>) => {
  const calls: string[] = []
  const step = (name: string) => {
    calls.push(name)
    if (fail && name.startsWith(fail)) throw new Error(`${name} refused`)
    // A refusal with its HTTP status, as useInventoryLedger's apiFetch throws it.
    for (const [prefix, status] of Object.entries(failStatus ?? {})) {
      if (name.startsWith(prefix)) throw Object.assign(new Error(`${prefix} answered ${status}`), { status })
    }
  }
  const ledger: any = {
    fetchWantedItems: vi.fn(async (params: any) => { step(`list ${JSON.stringify(params)}`); return ITEMS }),
    addToShoppingList: vi.fn(async (body: any) => { step(`add ${JSON.stringify(body)}`) }),
    markAsOrdered: vi.fn(async (id: number, body: any) => { step(`order ${id} ${JSON.stringify(body)}`) }),
    markAsShipped: vi.fn(async (id: number, body: any) => { step(`ship ${id} ${JSON.stringify(body)}`) }),
    receiveOrder: vi.fn(async (id: number, body: any) => { step(`receive ${id} ${body.stock_item_name}`) }),
    deleteWantedItem: vi.fn(async (id: number) => { step(`delete ${id}`) }),
  }
  return { ledger, calls }
}

const setupList = (ledger: any, fetchSuppliers = vi.fn(async () => [])) =>
  withSetup(() =>
    useShoppingList({
      inventoryLedger: ledger,
      fetchSuppliers,
      buildUrl: (path: string) => `https://api.example${path}`,
    })
  )

describe('useShoppingList', () => {
  it('loads the items and the suppliers together; the products come with the rows (#722.1)', async () => {
    const { ledger, calls } = fakeLedger()
    const fetchSuppliers = vi.fn(async () => [])
    const list = setupList(ledger, fetchSuppliers)
    expect(list.loading.value).toBe(true)
    await list.loadAll()
    expect(calls).toEqual(['list {}'])
    expect(fetchSuppliers).toHaveBeenCalledOnce()
    expect(list.loading.value).toBe(false)
    expect(list.items.value).toHaveLength(3)
    expect(Object.keys(list.groupedItems.value)).toEqual(['Wanted', 'Ordered'])
    expect(list.stats.value.wantedExVat).toBe(13 + 18.5)
    expect(list.getItemImage(ITEMS[0])).toBe('/c.png')
    expect(list.getItemImage(ITEMS[1])).toBeNull()
    expect(list.getItemLineCost(ITEMS[0])?.total).toBe(13)
  })

  it('finds a product the first 1000 of the catalogue did not have, and its stored picture (#722.1)', async () => {
    const { ledger } = fakeLedger()
    const rows = [
      item({
        id: 9, product_id: 8123, quantity: 2, unit: 'pkg',
        linked_product: { id: 8123, price: 4.25, currency: 'EUR', package_size: '1kg', image_url: 'https://shop.example/x.jpg', image_local_path: 'products/ab/abc123.jpg' },
      }),
    ]
    ledger.fetchWantedItems = vi.fn(async () => rows)
    const list = setupList(ledger)
    await list.loadAll()
    expect(list.getItemImage(rows[0])).toBe('https://api.example/supplier-products/8123/image?v=abc123')
    expect(list.getItemLineCost(rows[0])?.total).toBe(8.5)
    expect(list.stats.value.wantedExVat).toBe(8.5)
  })

  it('sends the priority filter, filters the active statuses and searches here', async () => {
    const { ledger, calls } = fakeLedger()
    const list = setupList(ledger)
    list.statusFilter.value = 'wanted'
    list.priorityFilter.value = 'high'
    await list.loadItems()
    // The API's own list is every active item; "wanted" is picked out here,
    // so the stat cards still count the ordered one (#581).
    expect(calls).toEqual(['list {"priority":"high"}'])
    expect(list.filteredItems.value.map((i) => i.id)).toEqual([1, 2])
    expect(list.stats.value.ordered).toBe(1)
    list.searchQuery.value = 'star'
    expect(list.filteredItems.value.map((i) => i.id)).toEqual([2])
  })

  it('asks the API for received and cancelled items, which its list leaves out', async () => {
    const { ledger, calls } = fakeLedger()
    const list = setupList(ledger)
    list.statusFilter.value = 'received'
    await list.loadItems()
    list.statusFilter.value = 'cancelled'
    await list.loadItems()
    expect(calls).toEqual(['list {"status":"received"}', 'list {"status":"cancelled"}'])
  })

  it('filters and reloads from a stat card: Wanted, and Ordered / Shipped together (#581)', async () => {
    const { ledger, calls } = fakeLedger()
    const list = setupList(ledger)
    await list.loadItems()
    calls.length = 0

    await list.filterByStatus('wanted')
    expect(calls).toEqual(['list {}'])
    expect(list.statusFilter.value).toBe('wanted')
    expect(list.filteredItems.value.map((i) => i.id)).toEqual([1, 2])

    await list.filterByStatus('in_progress')
    expect(calls).toEqual(['list {}', 'list {}'])
    expect(list.filteredItems.value.map((i) => i.id)).toEqual([3])
  })

  it('tells filters that hide everything from an empty list, and clears them (#581)', async () => {
    const { ledger, calls } = fakeLedger()
    const list = setupList(ledger)
    expect(list.hasActiveFilters.value).toBe(false)
    list.searchQuery.value = 'nothing like this'
    expect(list.hasActiveFilters.value).toBe(true)
    list.searchQuery.value = '  '
    expect(list.hasActiveFilters.value).toBe(false)
    list.priorityFilter.value = 'urgent'
    expect(list.hasActiveFilters.value).toBe(true)
    list.priorityFilter.value = 'all'
    list.statusFilter.value = 'in_progress'
    list.searchQuery.value = 'zzz'
    expect(list.hasActiveFilters.value).toBe(true)

    await list.clearFilters()
    expect([list.searchQuery.value, list.statusFilter.value, list.priorityFilter.value]).toEqual(['', 'all', 'all'])
    expect(list.hasActiveFilters.value).toBe(false)
    expect(calls).toEqual(['list {}'])
    expect(list.filteredItems.value).toHaveLength(3)
  })

  it('shows the error of a failed load', async () => {
    const { ledger } = fakeLedger('list')
    const list = setupList(ledger)
    await list.loadAll()
    expect(list.error.value).toBe('list {} refused')
    expect(list.loading.value).toBe(false)
  })

  it('folds an order and opens it again, without the click reaching the row', () => {
    const list = setupList(fakeLedger().ledger)
    const event = { stopPropagation: vi.fn() } as unknown as Event
    list.toggleOrderCollapse('ORD-1', event)
    expect(list.isOrderCollapsed('ORD-1')).toBe(true)
    list.toggleOrderCollapse('ORD-1', event)
    expect(list.isOrderCollapsed('ORD-1')).toBe(false)
    expect(event.stopPropagation).toHaveBeenCalledTimes(2)
  })
})

describe('useShoppingListSelection', () => {
  const event = () => ({ stopPropagation: vi.fn() }) as unknown as Event

  it('ticks items and whole groups, and knows which are still wanted', () => {
    const s = useShoppingListSelection(ref(ITEMS))
    s.toggleItem(ITEMS[0], event())
    expect(s.isSelected(ITEMS[0])).toBe(true)
    expect(s.isGroupIndeterminate(ITEMS)).toBe(true)
    s.toggleGroup(ITEMS, event())
    expect(s.isGroupAllSelected(ITEMS)).toBe(true)
    expect(s.selectedItems.value).toHaveLength(3)
    expect(s.selectedWantedItems.value.map((i) => i.id)).toEqual([1, 2])
    s.toggleGroup(ITEMS, event())
    expect(s.selectedItemIds.value).toEqual([])
    s.toggleItem(ITEMS[2], event())
    s.clearSelection()
    expect(s.selectedItemIds.value).toEqual([])
    expect(s.isGroupAllSelected([])).toBe(false)
  })

  it('unticks some items and keeps the rest (#581)', () => {
    const s = useShoppingListSelection(ref(ITEMS))
    s.toggleGroup(ITEMS, event())
    s.deselect([1, 3])
    expect(s.selectedItemIds.value).toEqual([2])
    s.deselect([])
    expect(s.selectedItemIds.value).toEqual([2])
  })
})

describe('useShoppingListActions', () => {
  const setup = (fail?: string, confirmed = true, failStatus?: Record<string, number>) => {
    const { ledger, calls } = fakeLedger(fail, failStatus)
    const toast = { success: vi.fn(), error: vi.fn() }
    const loadItems = vi.fn(async () => { calls.push('reload') })
    const selection = useShoppingListSelection(ref(ITEMS))
    const actions = useShoppingListActions({
      inventoryLedger: ledger,
      toast,
      loadItems,
      selectedWantedItems: selection.selectedWantedItems,
      clearSelection: selection.clearSelection,
      deselect: selection.deselect,
      confirm: vi.fn(() => confirmed),
    })
    return { actions, calls, toast, selection }
  }

  it('adds an item, closes the dialog and empties the form', async () => {
    const { actions, calls, toast } = setup()
    actions.showAddDialog.value = true
    actions.newItem.value.custom_name = 'Whirlfloc'
    await actions.handleAddItem()
    expect(calls).toEqual(['add {"custom_name":"Whirlfloc","quantity":1,"unit":"g","priority":"normal"}', 'reload'])
    expect(actions.showAddDialog.value).toBe(false)
    expect(actions.newItem.value.custom_name).toBe('')
    expect(toast.success).toHaveBeenCalledWith('Item added to shopping list')
  })

  it('keeps the Add dialog and what was typed when the add is refused', async () => {
    const { actions, toast } = setup('add')
    actions.showAddDialog.value = true
    actions.newItem.value.custom_name = 'Whirlfloc'
    await actions.handleAddItem()
    expect(actions.showAddDialog.value).toBe(true)
    expect(actions.newItem.value.custom_name).toBe('Whirlfloc')
    expect(toast.error).toHaveBeenCalledOnce()
  })

  it('walks an item through ordered, shipped and received', async () => {
    const { actions, calls, toast } = setup()
    actions.openOrderDialog(ITEMS[0])
    expect(actions.showOrderDialog.value).toBe(true)
    expect(actions.orderForm.value.supplier_id).toBe(1)
    actions.orderForm.value.order_reference = 'ORD-9'
    await actions.handleMarkOrdered()
    actions.openShipDialog(ITEMS[0])
    await actions.handleMarkShipped()
    actions.openReceiveDialog(ITEMS[0])
    expect(actions.receiveForm.value.stock_item_name).toBe('Cascade')
    await actions.handleReceiveOrder()
    expect(calls).toEqual([
      'order 1 {"supplier_id":1,"order_reference":"ORD-9","notes":""}',
      'reload',
      'ship 1 {"tracking_number":"","expected_delivery":"","notes":""}',
      'reload',
      'receive 1 Cascade',
      'reload',
    ])
    expect(toast.success.mock.calls.map((c) => c[0])).toEqual(['Marked as ordered', 'Marked as shipped', 'Order received and inventory updated'])
    expect([actions.showOrderDialog.value, actions.showShipDialog.value, actions.showReceiveDialog.value]).toEqual([false, false, false])
  })

  it('does not order without a supplier', async () => {
    const { actions, calls } = setup()
    actions.openOrderDialog(ITEMS[1])
    await actions.handleMarkOrdered()
    expect(calls).toEqual([])
  })

  it('deletes only after the brewer confirms', async () => {
    const declined = setup(undefined, false)
    await declined.actions.handleDelete(ITEMS[1])
    expect(declined.calls).toEqual([])
    const { actions, calls, toast } = setup()
    await actions.handleDelete(ITEMS[1])
    expect(calls).toEqual(['delete 2', 'reload'])
    expect(toast.success).toHaveBeenCalledWith('Item removed')
  })

  it('orders the selected wanted items together and clears the selection', async () => {
    const { actions, calls, toast, selection } = setup()
    const ev = { stopPropagation: vi.fn() } as unknown as Event
    selection.toggleGroup(ITEMS, ev)
    actions.openBulkOrderDialog()
    expect(actions.bulkOrderForm.value.supplier_id).toBe(1)
    actions.bulkOrderForm.value.order_reference = 'ORD-5'
    await actions.handleBulkOrder()
    expect(calls).toEqual([
      'order 1 {"supplier_id":1,"order_reference":"ORD-5"}',
      'order 2 {"supplier_id":1,"order_reference":"ORD-5"}',
      'reload',
    ])
    expect(selection.selectedItemIds.value).toEqual([])
    expect(actions.showBulkOrderDialog.value).toBe(false)
    // Counted before the selection is cleared: it said "0 items" (#581).
    expect(toast.success).toHaveBeenCalledWith('2 items marked as ordered')
    expect(actions.bulkOrderFailures.value).toEqual([])
  })

  it('after a partial failure, unticks what went through and retries only the rest (#581)', async () => {
    const { actions, calls, toast, selection } = setup('order 2')
    selection.toggleGroup(ITEMS, { stopPropagation: vi.fn() } as unknown as Event)
    actions.openBulkOrderDialog()
    await actions.handleBulkOrder()
    await flushPromises()

    // Item 1 went through and is unticked; item 2 failed and stays, with why.
    // Item 3 (ordered, not wanted) was never sent and stays ticked as before.
    expect(selection.selectedItemIds.value).toEqual([2, 3])
    expect(actions.showBulkOrderDialog.value).toBe(true)
    expect(actions.bulkOrderFailures.value).toEqual([
      { id: 2, name: 'Star San', reason: 'order 2 {"supplier_id":1} refused' },
    ])
    expect(toast.success).toHaveBeenCalledWith('1 item marked as ordered')
    expect(toast.error).toHaveBeenCalledWith('1 of 2 not ordered. Star San: order 2 {"supplier_id":1} refused')
    expect(calls.at(-1)).toBe('reload')

    // The retry sends item 2 only.
    calls.length = 0
    expect(selection.selectedWantedItems.value.map((i) => i.id)).toEqual([2])
    await actions.handleBulkOrder()
    expect(calls.filter((c) => c.startsWith('order'))).toEqual(['order 2 {"supplier_id":1}'])
  })

  it('counts a 409 (no longer wanted) as done, not as a failure to retry (#581)', async () => {
    const { actions, toast, selection } = setup(undefined, true, { 'order 1': 409, 'order 2': 500 })
    selection.toggleItem(ITEMS[0], { stopPropagation: vi.fn() } as unknown as Event)
    selection.toggleItem(ITEMS[1], { stopPropagation: vi.fn() } as unknown as Event)
    actions.openBulkOrderDialog()
    await actions.handleBulkOrder()

    expect(selection.selectedItemIds.value).toEqual([2])
    expect(actions.bulkOrderFailures.value).toEqual([{ id: 2, name: 'Star San', reason: 'order 2 answered 500' }])
    expect(toast.success).toHaveBeenCalledWith('1 item marked as ordered')
  })

  it('closes when every item answers 409 or succeeds', async () => {
    const { actions, toast, selection } = setup(undefined, true, { 'order 2': 409 })
    selection.toggleGroup(ITEMS, { stopPropagation: vi.fn() } as unknown as Event)
    actions.openBulkOrderDialog()
    await actions.handleBulkOrder()
    expect(actions.showBulkOrderDialog.value).toBe(false)
    expect(selection.selectedItemIds.value).toEqual([])
    expect(toast.success).toHaveBeenCalledWith('2 items marked as ordered')
    expect(toast.error).not.toHaveBeenCalled()
  })

  it('starts a new Create Order without the last failures', async () => {
    const { actions, selection } = setup('order')
    selection.toggleGroup(ITEMS, { stopPropagation: vi.fn() } as unknown as Event)
    actions.openBulkOrderDialog()
    await actions.handleBulkOrder()
    expect(actions.bulkOrderFailures.value).toHaveLength(2)
    actions.openBulkOrderDialog()
    expect(actions.bulkOrderFailures.value).toEqual([])
  })
})
