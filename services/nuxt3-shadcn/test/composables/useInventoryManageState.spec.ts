/**
 * Manage Inventory's composables (#66): the lists and filters
 * (useInventoryManage), the per-item actions (useInventoryItemActions) and the
 * Add Inventory Item dialog (useInventoryAddItem). The ledger is a fake, so
 * what is asked of it, and in which order, is what is checked.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick, ref } from 'vue'

import { useInventoryAddItem } from '@/composables/useInventoryAddItem'
import { useInventoryItemActions } from '@/composables/useInventoryItemActions'
import { useInventoryManage } from '@/composables/useInventoryManage'

const withSetup = <T>(fn: () => T): T => {
  let result!: T
  mount(defineComponent({ setup() { result = fn(); return () => h('div') } }))
  return result
}

const ITEM = {
  id: 4,
  name: 'Cascade',
  category: 'hop',
  default_unit: 'g',
  is_active: true,
  created_at: '',
  updated_at: '',
  current_stock: 50,
}

const fakeLedger = () => {
  const calls: string[] = []
  const ledger: any = {
    fetchDashboard: vi.fn(async () => { calls.push('dashboard'); return { total_items: 1 } }),
    fetchStockItems: vi.fn(async (params: any) => { calls.push(`items ${JSON.stringify(params)}`); return [ITEM] }),
    fetchTransactions: vi.fn(async (params: any) => { calls.push(`transactions ${JSON.stringify(params)}`); return [] }),
    createStockItem: vi.fn(async () => { calls.push('create'); return ITEM }),
    createStockItemFromProduct: vi.fn(async () => { calls.push('from-product'); return ITEM }),
    recordPurchase: vi.fn(async () => { calls.push('purchase') }),
    recordUsage: vi.fn(async () => { calls.push('use') }),
    recordAdjustment: vi.fn(async () => { calls.push('adjust') }),
    deleteStockItem: vi.fn(async () => { calls.push('delete') }),
  }
  return { ledger, calls }
}

describe('useInventoryManage', () => {
  it('opens the Items tab filtered by ?category= and ?search=', () => {
    const { ledger } = fakeLedger()
    const m = withSetup(() => useInventoryManage(ledger, async () => {}))
    m.applyRouteFilters({})
    expect(m.viewMode.value).toBe('dashboard')
    m.applyRouteFilters({ category: 'malts', search: 'pils' })
    expect(m.viewMode.value).toBe('items')
    expect(m.categoryFilter.value).toBe('fermentable')
    expect(m.searchQuery.value).toBe('pils')
  })

  it('asks for the items under the filters', async () => {
    const { ledger } = fakeLedger()
    const m = withSetup(() => useInventoryManage(ledger, async () => {}))
    await m.loadItems()
    expect(ledger.fetchStockItems).toHaveBeenLastCalledWith({
      category: undefined, search: undefined, low_stock_only: undefined, active_only: true,
    })
    m.categoryFilter.value = 'hop'
    m.searchQuery.value = 'cas'
    m.lowStockOnly.value = true
    await m.loadItems()
    expect(ledger.fetchStockItems).toHaveBeenLastCalledWith({
      category: 'hop', search: 'cas', low_stock_only: true, active_only: true,
    })
    expect(m.filteredItems.value.map((i) => i.id)).toEqual([4])
    m.searchQuery.value = 'nothing like it'
    expect(m.filteredItems.value).toEqual([])
  })

  it('loads the dashboard, the items and the suppliers together, and says what failed', async () => {
    const { ledger, calls } = fakeLedger()
    const fetchSuppliers = vi.fn(async () => { calls.push('suppliers') })
    const m = withSetup(() => useInventoryManage(ledger, fetchSuppliers))
    expect(m.loading.value).toBe(true)
    await m.loadAll()
    expect(calls).toEqual(['dashboard', expect.stringMatching(/^items /), 'suppliers'])
    expect(m.loading.value).toBe(false)
    expect(m.error.value).toBeNull()
    ledger.fetchDashboard.mockRejectedValueOnce(new Error('Server down'))
    await m.loadAll()
    expect(m.error.value).toBe('Server down')
  })

  it('loads the latest 50 transactions of every item', async () => {
    const { ledger } = fakeLedger()
    const m = withSetup(() => useInventoryManage(ledger, async () => {}))
    await m.loadTransactions()
    expect(ledger.fetchTransactions).toHaveBeenLastCalledWith({ limit: 50 })
  })

  it('loads the History tab when it is opened, each time (#538)', async () => {
    const { ledger } = fakeLedger()
    const TX = { id: 9, stock_item_id: 4, transaction_type: 'purchase' }
    ledger.fetchTransactions.mockResolvedValue([TX])
    const m = withSetup(() => useInventoryManage(ledger, async () => {}))
    expect(ledger.fetchTransactions).not.toHaveBeenCalled()

    m.viewMode.value = 'items'
    await flushPromises()
    expect(ledger.fetchTransactions).not.toHaveBeenCalled()

    m.viewMode.value = 'transactions'
    await flushPromises()
    expect(ledger.fetchTransactions).toHaveBeenCalledTimes(1)
    expect(ledger.fetchTransactions).toHaveBeenLastCalledWith({ limit: 50 })
    expect(m.transactions.value).toEqual([TX])

    m.viewMode.value = 'dashboard'
    await flushPromises()
    m.viewMode.value = 'transactions'
    await flushPromises()
    expect(ledger.fetchTransactions).toHaveBeenCalledTimes(2)
  })

  it('says on the tab, not over the page, when the history cannot be loaded', async () => {
    const { ledger } = fakeLedger()
    ledger.fetchTransactions.mockRejectedValueOnce(new Error('Server down'))
    const m = withSetup(() => useInventoryManage(ledger, async () => {}))
    m.viewMode.value = 'transactions'
    await flushPromises()
    expect(m.transactionsError.value).toBe('Server down')
    expect(m.error.value).toBeNull()
    await m.loadTransactions()
    expect(m.transactionsError.value).toBeNull()
  })

  describe('the item search', () => {
    beforeEach(() => vi.useFakeTimers())
    afterEach(() => vi.useRealTimers())

    it('reloads the items once, 300 ms after the typing stops (#538)', async () => {
      const { ledger } = fakeLedger()
      const m = withSetup(() => useInventoryManage(ledger, async () => {}))
      await m.loadItems()
      expect(ledger.fetchStockItems).toHaveBeenCalledTimes(1)

      for (const q of ['c', 'ca', 'cas', 'casx']) {
        m.searchQuery.value = q
        m.searchItems()
        await vi.advanceTimersByTimeAsync(100)
      }
      expect(ledger.fetchStockItems).toHaveBeenCalledTimes(1)
      // Filtered on the page meanwhile, without waiting for the server.
      expect(m.filteredItems.value).toEqual([])
      await vi.advanceTimersByTimeAsync(200)
      expect(ledger.fetchStockItems).toHaveBeenCalledTimes(2)
      expect(ledger.fetchStockItems).toHaveBeenLastCalledWith(
        expect.objectContaining({ search: 'casx' })
      )
    })
  })
})

describe('useInventoryItemActions', () => {
  afterEach(() => vi.unstubAllGlobals())

  const setup = () => {
    const { ledger, calls } = fakeLedger()
    const toast = { success: vi.fn(), error: vi.fn() }
    const loadItems = vi.fn(async () => { calls.push('reload items') })
    const loadDashboard = vi.fn(async () => { calls.push('reload dashboard') })
    const actions = withSetup(() =>
      useInventoryItemActions({
        inventoryLedger: ledger,
        suppliers: ref([{ id: 3, name: 'BrewShop', currency: 'CZK' } as any]),
        toast,
        loadItems,
        loadDashboard,
      })
    )
    return { actions, ledger, calls, toast }
  }

  it('records a purchase, then reloads the items and the dashboard', async () => {
    const { actions, calls, toast } = setup()
    actions.openPurchaseDialog(ITEM as any)
    expect(actions.showPurchaseDialog.value).toBe(true)
    expect(actions.selectedItem.value?.id).toBe(4)
    await actions.handleRecordPurchase()
    expect(calls).toEqual(['purchase', 'reload items', 'reload dashboard'])
    expect(actions.showPurchaseDialog.value).toBe(false)
    expect(toast.success).toHaveBeenCalledWith('Purchase recorded')
  })

  it('keeps the dialog open and says why when the ledger refuses', async () => {
    const { actions, ledger, toast } = setup()
    ledger.recordUsage.mockRejectedValueOnce(new Error('Batch not found'))
    actions.openUsageDialog(ITEM as any)
    await actions.handleRecordUsage()
    expect(actions.showUsageDialog.value).toBe(true)
    expect(toast.error).toHaveBeenCalledWith('Batch not found')
  })

  it('adjusts from what is on hand', async () => {
    const { actions, calls } = setup()
    actions.openAdjustDialog(ITEM as any)
    expect(actions.adjustForm.value.new_quantity).toBe(50)
    await actions.handleAdjust()
    expect(calls).toEqual(['adjust', 'reload items', 'reload dashboard'])
  })

  it("loads an item's history into its own list before showing it (#538)", async () => {
    const { ledger } = fakeLedger()
    const ITEM_TX = { id: 1, stock_item_id: 4, transaction_type: 'use' }
    ledger.fetchTransactions.mockImplementation(async (params: any) =>
      params?.stock_item_id === 4 ? [ITEM_TX] : [{ id: 2 }, { id: 3 }]
    )
    // The page's History tab and the dialog, side by side as on the page.
    const { m, actions } = withSetup(() => {
      const m = useInventoryManage(ledger, async () => {})
      const actions = useInventoryItemActions({
        inventoryLedger: ledger,
        suppliers: ref([]),
        toast: undefined,
        loadItems: m.loadItems,
        loadDashboard: m.loadDashboard,
      })
      return { m, actions }
    })
    m.viewMode.value = 'transactions'
    await flushPromises()
    expect(m.transactions.value).toHaveLength(2)

    const opening = actions.openTransactionsDialog(ITEM as any)
    expect(actions.showTransactionsDialog.value).toBe(false)
    await opening
    expect(ledger.fetchTransactions).toHaveBeenLastCalledWith({ stock_item_id: 4, limit: 50 })
    expect(actions.itemTransactions.value).toEqual([ITEM_TX])
    expect(actions.showTransactionsDialog.value).toBe(true)
    // The History tab still lists every item.
    expect(m.transactions.value).toHaveLength(2)
  })

  it("says so, and opens nothing, when an item's history cannot be loaded", async () => {
    const { actions, ledger, toast } = setup()
    ledger.fetchTransactions.mockRejectedValueOnce(new Error('Server down'))
    await actions.openTransactionsDialog(ITEM as any)
    expect(toast.error).toHaveBeenCalledWith('Server down')
    expect(actions.showTransactionsDialog.value).toBe(false)
  })

  it('deletes only after the confirm', async () => {
    const { actions, calls } = setup()
    vi.stubGlobal('confirm', vi.fn(() => false))
    await actions.handleDeleteItem(ITEM as any)
    expect(calls).toEqual([])
    vi.stubGlobal('confirm', vi.fn(() => true))
    await actions.handleDeleteItem(ITEM as any)
    expect(calls).toEqual(['delete', 'reload items', 'reload dashboard'])
  })

  it("fills in a new item's supplier for its first purchase", () => {
    const { actions } = setup()
    actions.openPurchaseDialogForItem({ ...ITEM, preferred_supplier_id: 3 } as any)
    expect(actions.purchaseForm.value).toMatchObject({ supplier_name: 'BrewShop', currency: 'CZK', quantity: 0 })
    expect(actions.showPurchaseDialog.value).toBe(true)
  })
})

describe('useInventoryAddItem', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  const setup = () => {
    const { ledger, calls } = fakeLedger()
    const toast = { success: vi.fn(), error: vi.fn() }
    const searchSupplierProducts = vi.fn(async (params: URLSearchParams) => {
      calls.push(`search ${params}`)
      return { products: [{ id: 21, name: 'Cascade 100 g', supplier_id: 3 }] }
    })
    const fetchSuppliers = vi.fn(async () => { calls.push('suppliers') })
    const openPurchaseDialogForItem = vi.fn()
    const add = withSetup(() =>
      useInventoryAddItem({
        inventoryLedger: ledger,
        searchSupplierProducts,
        fetchSuppliers,
        toast,
        loadItems: async () => { calls.push('reload items') },
        loadDashboard: async () => { calls.push('reload dashboard') },
        openPurchaseDialogForItem,
      })
    )
    return { add, ledger, calls, toast, openPurchaseDialogForItem }
  }

  it('resets and reloads the suppliers each time it opens', async () => {
    const { add, calls } = setup()
    add.addItemMode.value = 'custom'
    add.newItemForm.value.name = 'Left over'
    add.showAddItemDialog.value = true
    await nextTick()
    expect(add.addItemMode.value).toBe('product')
    expect(add.newItemForm.value.name).toBe('')
    expect(calls).toEqual(['suppliers'])
  })

  it('searches the catalog 300 ms after the typing stops, from two characters', async () => {
    const { add, calls } = setup()
    add.productSearchQuery.value = 'c'
    await nextTick()
    await vi.advanceTimersByTimeAsync(300)
    expect(calls).toEqual([])
    add.productSearchQuery.value = 'ca'
    await nextTick()
    add.productSearchQuery.value = 'cas'
    await nextTick()
    await vi.advanceTimersByTimeAsync(299)
    expect(calls).toEqual([])
    await vi.advanceTimersByTimeAsync(1)
    expect(calls).toEqual(['search limit=25&search=cas'])
    expect(add.productSearchResults.value).toHaveLength(1)
    add.productSupplierFilter.value = 3
    await nextTick()
    await vi.advanceTimersByTimeAsync(300)
    expect(calls.at(-1)).toBe('search limit=25&search=cas&supplier_id=3')
  })

  it('does not search on the Custom Item tab', async () => {
    const { add, calls } = setup()
    add.addItemMode.value = 'custom'
    add.productSearchQuery.value = 'cascade'
    await nextTick()
    await vi.advanceTimersByTimeAsync(300)
    expect(calls).toEqual([])
  })

  it('creates a custom item and reloads', async () => {
    const { add, calls, toast } = setup()
    add.showAddItemDialog.value = true
    await nextTick()
    add.newItemForm.value.name = 'Crystal 60'
    await add.handleCreateItem()
    expect(calls).toEqual(['suppliers', 'create', 'reload items', 'reload dashboard'])
    expect(add.showAddItemDialog.value).toBe(false)
    expect(toast.success).toHaveBeenCalledWith('Inventory item created')
  })

  it('creates an item from a product and goes on to its purchase', async () => {
    const { add, calls, openPurchaseDialogForItem } = setup()
    await add.handleCreateFromProduct()
    expect(calls).toEqual([])
    add.selectProduct({ id: 21, name: 'Cascade 100 g' } as any)
    await add.handleCreateFromProduct()
    expect(calls).toEqual(['from-product', 'reload dashboard', 'reload items'])
    expect(openPurchaseDialogForItem).toHaveBeenCalledWith(ITEM)
    expect(add.creatingFromProduct.value).toBe(false)
  })

  it('opens the existing item when the product already has one', async () => {
    const { add, ledger, openPurchaseDialogForItem, toast } = setup()
    ledger.createStockItemFromProduct.mockRejectedValueOnce(new Error('Stock item already exists'))
    add.selectProduct({ id: 21 } as any)
    await add.handleCreateFromProduct()
    expect(ledger.fetchStockItems).toHaveBeenCalledWith({ product_id: 21, active_only: true, limit: 10 })
    expect(openPurchaseDialogForItem).toHaveBeenCalledWith(ITEM)

    ledger.createStockItemFromProduct.mockRejectedValueOnce(new Error('Server error'))
    await add.handleCreateFromProduct()
    expect(toast.error).toHaveBeenCalledWith('Server error')
  })
})
