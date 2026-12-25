/**
 * Manage Inventory's lists: the dashboard, the stock items under the page's
 * filters, and the transaction history, with the tab the page shows.
 *
 * Extracted from `pages/inventory/manage.vue` (#66). The page decides when to
 * load the items (`loadAll` on mount, `loadItems` when a filter or the query
 * changes, `searchItems` as the search box is typed in); the History tab loads
 * itself when it is opened. `?category=` and `?search=` open the Items tab
 * filtered (`applyRouteFilters`).
 */
import { computed, ref, watch } from 'vue'
import { useDebounceFn } from '@vueuse/core'
import type {
  InventoryDashboard,
  StockItem,
  StockTransaction,
  useInventoryLedger,
} from '~/composables/useInventoryLedger'
import { filterStockItems, normalizeCategoryParam } from '@/composables/inventoryManage'
import { errorMessage } from '@/lib/errors'
import { tx } from '@/lib/translate'

export type InventoryViewMode = 'dashboard' | 'items' | 'transactions'

export function useInventoryManage(
  inventoryLedger: ReturnType<typeof useInventoryLedger>,
  fetchSuppliers: () => Promise<unknown>
) {
  const loading = ref(true)
  const error = ref<string | null>(null)
  const items = ref<StockItem[]>([])
  const dashboard = ref<InventoryDashboard | null>(null)
  const transactions = ref<StockTransaction[]>([])
  const transactionsError = ref<string | null>(null)

  // View mode
  const viewMode = ref<InventoryViewMode>('dashboard')

  // Filters
  const searchQuery = ref('')
  const categoryFilter = ref<string | 'all'>('all')
  const lowStockOnly = ref(false)

  const applyRouteFilters = (query: Record<string, unknown>) => {
    const cat = normalizeCategoryParam(query.category)
    if (cat) {
      categoryFilter.value = cat
      viewMode.value = 'items'
    }

    const q = typeof query.search === 'string' ? query.search : ''
    if (q) {
      searchQuery.value = q
      viewMode.value = 'items'
    }
  }

  const loadDashboard = async () => {
    dashboard.value = await inventoryLedger.fetchDashboard()
  }

  const loadItems = async () => {
    items.value = await inventoryLedger.fetchStockItems({
      category: categoryFilter.value !== 'all' ? categoryFilter.value : undefined,
      search: searchQuery.value || undefined,
      low_stock_only: lowStockOnly.value || undefined,
      active_only: true,
    })
  }

  /**
   * The History tab's list: the latest 50 transactions of every item. The
   * per-item history dialog has its own list (`useInventoryItemActions`), so
   * opening it no longer leaves this tab showing one item (#538).
   */
  const loadTransactions = async () => {
    transactionsError.value = null
    try {
      transactions.value = await inventoryLedger.fetchTransactions({ limit: 50 })
    } catch (e) {
      // Said on the tab, not in `error`: that one replaces the whole page.
      transactionsError.value = errorMessage(e, tx('Failed to load transactions'))
    }
  }

  // The History tab loads each time it is opened (#538: it stayed empty until
  // Refresh was pressed), so it also shows what was recorded since.
  watch(viewMode, (mode) => {
    // loadTransactions catches its own failure: nothing to await here.
    if (mode === 'transactions') loadTransactions()
  })

  /**
   * Reload the items as the search box is typed in, 300 ms after the last
   * keystroke (#538: it reloaded on every one). The list is filtered on the
   * page as each key lands (`filteredItems`), so nothing waits on this.
   */
  const searchItems = useDebounceFn(() => loadItems(), 300)

  const loadAll = async () => {
    loading.value = true
    error.value = null
    try {
      await Promise.all([
        loadDashboard(),
        loadItems(),
        fetchSuppliers(),
      ])
    } catch (e) {
      error.value = errorMessage(e, tx('Failed to load data'))
    } finally {
      loading.value = false
    }
  }

  // Filtered items
  const filteredItems = computed(() => filterStockItems(items.value, searchQuery.value))

  return {
    loading,
    error,
    items,
    dashboard,
    transactions,
    transactionsError,
    viewMode,
    searchQuery,
    categoryFilter,
    lowStockOnly,
    applyRouteFilters,
    loadAll,
    loadDashboard,
    loadItems,
    loadTransactions,
    searchItems,
    filteredItems,
  }
}
