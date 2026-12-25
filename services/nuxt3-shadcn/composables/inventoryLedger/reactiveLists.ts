/**
 * The inventory ledger's reactive helpers: a stock-item list and a shopping
 * list that load on mount.
 *
 * Internal to `composables/useInventoryLedger`, which is the public face of
 * these modules and re-exports what callers use. This folder is not
 * auto-imported by Nuxt (only the top level of `composables/` is).
 */

import type { Ref } from 'vue'
import { errorMessage } from '@/lib/errors'
import type { StockItem, WantedItem, WantedItemStatus } from './types'
import { tx } from '@/lib/translate'

type FetchStockItems = (params?: {
  category?: string
  search?: string
  low_stock_only?: boolean
}) => Promise<StockItem[]>
type FetchWantedItems = (params?: { status?: WantedItemStatus }) => Promise<WantedItem[]>

export function reactiveLedgerLists(
  fetchStockItems: FetchStockItems,
  fetchWantedItems: FetchWantedItems
) {
  // ---------------------------------------------------------------------------
  // Reactive State Helpers
  // ---------------------------------------------------------------------------

  /**
   * Creates reactive stock items list with auto-fetch
   */
  const useStockItems = (params?: {
    category?: string
    search?: Ref<string>
    lowStockOnly?: boolean
  }) => {
    const items = ref<StockItem[]>([])
    const loading = ref(false)
    const error = ref<string | null>(null)

    const load = async () => {
      loading.value = true
      error.value = null
      try {
        items.value = await fetchStockItems({
          category: params?.category,
          search: params?.search?.value,
          low_stock_only: params?.lowStockOnly,
        })
      } catch (e) {
        error.value = errorMessage(e, tx('Failed to load inventory items'))
      } finally {
        loading.value = false
      }
    }

    // Watch for search changes
    if (params?.search) {
      let debounceTimer: ReturnType<typeof setTimeout> | null = null
      watch(params.search, () => {
        if (debounceTimer) clearTimeout(debounceTimer)
        debounceTimer = setTimeout(() => {
          load()
        }, 300)
      })
    }

    // Initial load
    onMounted(load)

    return { items, loading, error, reload: load }
  }

  /**
   * Creates reactive shopping list with auto-fetch
   */
  const useShoppingList = (params?: { status?: WantedItemStatus }) => {
    const items = ref<WantedItem[]>([])
    const loading = ref(false)
    const error = ref<string | null>(null)

    const load = async () => {
      loading.value = true
      error.value = null
      try {
        items.value = await fetchWantedItems({
          status: params?.status,
        })
      } catch (e) {
        error.value = errorMessage(e, tx('Failed to load shopping list'))
      } finally {
        loading.value = false
      }
    }

    onMounted(load)

    return { items, loading, error, reload: load }
  }

  return { useStockItems, useShoppingList }
}
