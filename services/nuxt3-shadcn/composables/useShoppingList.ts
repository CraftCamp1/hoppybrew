/**
 * The shopping list's items, filters, groups and totals (#66).
 *
 * Extracted from pages/inventory/shopping-list/index.vue. The priority filter
 * is sent to the API; so is a status filter for received or cancelled items,
 * which the API's list leaves out. A status among the active ones (wanted,
 * ordered, shipped, or ordered and shipped together) is filtered here from
 * that list, so the stat cards keep counting all of it (#581). The search and
 * the grouping are done here too. The rules themselves are in
 * `shoppingList.ts`.
 *
 * The products behind the rows' pictures and catalog prices come with the
 * rows (`linked_product`, #722.1); the first 1000 products of the catalogue
 * were loaded for them before, which missed most of a full scrape.
 */
import { computed, ref } from 'vue'
import type { WantedItem, WantedItemPriority, WantedItemStatus, useInventoryLedger } from '~/composables/useInventoryLedger'
import {
  apiStatusFor,
  filterWantedItems,
  filterWantedItemsByStatus,
  groupWantedItems,
  linkedProductImageMap,
  linkedProductsOf,
  productIdMap,
  shoppingListStats,
  wantedItemLineCost,
  type ShoppingListGroupBy,
  type ShoppingListStatusFilter,
} from '@/composables/shoppingList'
import { errorMessage } from '@/lib/errors'
import { useVatRate } from '@/composables/useVatRate'
import { tx } from '@/lib/translate'

export interface ShoppingListSources {
  inventoryLedger: ReturnType<typeof useInventoryLedger>
  fetchSuppliers: () => Promise<unknown>
  /** The API's URL for a path, for the products' stored pictures (#690). */
  buildUrl: (path: string) => string
}

export function useShoppingList(o: ShoppingListSources) {
  const loading = ref(true)
  const error = ref<string | null>(null)
  const items = ref<WantedItem[]>([])

  const searchQuery = ref('')
  const statusFilter = ref<ShoppingListStatusFilter>('all')
  const priorityFilter = ref<WantedItemPriority | 'all'>('all')
  const groupBy = ref<ShoppingListGroupBy>('status')

  const loadItems = async () => {
    const params: { status?: WantedItemStatus; priority?: WantedItemPriority } = {}
    const status = apiStatusFor(statusFilter.value)
    if (status) params.status = status
    if (priorityFilter.value !== 'all') params.priority = priorityFilter.value
    items.value = await o.inventoryLedger.fetchWantedItems(params)
  }

  /** A stat card's click: show only its items (#581). */
  const filterByStatus = async (status: ShoppingListStatusFilter) => {
    statusFilter.value = status
    await loadItems()
  }

  /** Is anything hiding items: the search, the status or the priority? */
  const hasActiveFilters = computed(
    () => searchQuery.value.trim() !== '' || statusFilter.value !== 'all' || priorityFilter.value !== 'all'
  )

  /** The empty state's Clear filters (#581). */
  const clearFilters = async () => {
    searchQuery.value = ''
    statusFilter.value = 'all'
    priorityFilter.value = 'all'
    await loadItems()
  }

  const loadAll = async () => {
    loading.value = true
    error.value = null
    try {
      await Promise.all([loadItems(), o.fetchSuppliers()])
    } catch (e) {
      error.value = errorMessage(e, tx('Failed to load data'))
    } finally {
      loading.value = false
    }
  }

  const filteredItems = computed(() =>
    filterWantedItems(filterWantedItemsByStatus(items.value, statusFilter.value), searchQuery.value)
  )
  const groupedItems = computed(() => groupWantedItems(filteredItems.value, groupBy.value))

  const productImageById = computed(() => linkedProductImageMap(items.value, o.buildUrl))
  const productById = computed(() => productIdMap(linkedProductsOf(items.value)))

  // The install's VAT rate (Settings, 2.1.1) for the items still wanted.
  const vatRate = useVatRate()
  const stats = computed(() => shoppingListStats(items.value, productById.value, vatRate.value))

  const getItemImage = (item: WantedItem) => {
    if (!item.product_id) return null
    return productImageById.value.get(item.product_id) || null
  }

  const getItemLineCost = (item: WantedItem) => wantedItemLineCost(item, productById.value)

  // Collapsed order groups in the table. Kept here, not in the table, so a
  // switch to cards and back leaves them as they were.
  const collapsedOrders = ref<Set<string>>(new Set())
  // By `wantedOrderKey`: an order is its supplier and its reference (#701).
  const isOrderCollapsed = (orderKey: string) => collapsedOrders.value.has(orderKey)
  const toggleOrderCollapse = (orderKey: string, e: Event) => {
    e.stopPropagation()
    const next = new Set(collapsedOrders.value)
    if (next.has(orderKey)) next.delete(orderKey)
    else next.add(orderKey)
    collapsedOrders.value = next
  }

  return {
    loading,
    error,
    items,
    searchQuery,
    statusFilter,
    priorityFilter,
    groupBy,
    loadItems,
    loadAll,
    filterByStatus,
    hasActiveFilters,
    clearFilters,
    filteredItems,
    groupedItems,
    stats,
    getItemImage,
    getItemLineCost,
    isOrderCollapsed,
    toggleOrderCollapse,
  }
}
