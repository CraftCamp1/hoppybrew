/**
 * Inventory management composable
 * Handles ingredient stock tracking for homebrewing
 */

import type {
  InventoryHop,
  InventoryFermentable,
  InventoryYeast,
  InventoryMisc,
} from '~/types/inventory'
import type { BatchStockKind } from '~/composables/inventoryLedger/types'
import { requestApiJson, sendApiRequest } from '~/composables/useApi'

// Domain types live in types/inventory.ts (single source of truth). Re-exported
// here to keep them importable from this composable.
export type {
  InventoryHop,
  InventoryFermentable,
  InventoryYeast,
  InventoryMisc,
}

/** One of a batch's own ingredient rows. */
export interface BatchLineRef {
  inventory_item_type: BatchStockKind
  inventory_item_id: number
}

/** What to take from stock for one of them. */
export interface ConsumeLine extends BatchLineRef {
  quantity_used: number
  unit: string
  stock_item_id: number
}

/** `POST /batches/{id}/consume-ingredients`, the parts the page reads. */
export interface ConsumeResult {
  already_consumed: BatchLineRef[]
  covered_by_import: BatchLineRef[]
  ledger_skipped: (BatchLineRef & { name?: string | null })[]
  ledger_warnings: (BatchLineRef & { name?: string | null; stock_item_id: number })[]
}

export const useInventory = () => {
  const api = useApi()
  const { buildUrl } = useApiConfig()

  // Shared, SSR-safe state (keyed via Nuxt's useState) so every useInventory()
  // call returns the same reactive instances. See FRONTEND_ARCHITECTURE.md.
  // Hops
  const hops = useState<InventoryHop[]>('inventory:hops', () => [])
  const hopsLoading = useState('inventory:hops:loading', () => false)
  const hopsError = useState<string | null>('inventory:hops:error', () => null)

  async function fetchHops() {
    hopsLoading.value = true
    hopsError.value = null

    const response = await api.get<InventoryHop[]>('/inventory/hops')

    if (response.error.value) {
      hopsError.value = response.error.value
    } else {
      hops.value = response.data.value || []
    }

    hopsLoading.value = false
    return { data: hops, loading: hopsLoading, error: hopsError }
  }

  async function addHop(hopData: Partial<InventoryHop>) {
    hopsLoading.value = true
    const response = await api.post<InventoryHop>('/inventory/hops', hopData)

    if (!response.error.value && response.data.value) {
      hops.value.push(response.data.value)
    }

    hopsLoading.value = false
    return response
  }

  async function updateHop(id: string, hopData: Partial<InventoryHop>) {
    hopsLoading.value = true
    const response = await api.put<InventoryHop>(
      `/inventory/hops/${id}`,
      hopData
    )

    if (!response.error.value && response.data.value) {
      const index = hops.value.findIndex((h) => h.id === id)
      if (index !== -1) hops.value[index] = response.data.value
    }

    hopsLoading.value = false
    return response
  }

  async function removeHop(id: string) {
    hopsLoading.value = true
    const response = await api.delete(`/inventory/hops/${id}`)

    if (!response.error.value) {
      hops.value = hops.value.filter((h) => h.id !== id)
    }

    hopsLoading.value = false
    return response
  }

  // Fermentables
  const fermentables = useState<InventoryFermentable[]>('inventory:fermentables', () => [])
  const fermentablesLoading = useState('inventory:fermentables:loading', () => false)
  const fermentablesError = useState<string | null>('inventory:fermentables:error', () => null)

  async function fetchFermentables() {
    fermentablesLoading.value = true
    fermentablesError.value = null

    const response = await api.get<InventoryFermentable[]>(
      '/inventory/fermentables'
    )

    if (response.error.value) {
      fermentablesError.value = response.error.value
    } else {
      fermentables.value = response.data.value || []
    }

    fermentablesLoading.value = false
    return {
      data: fermentables,
      loading: fermentablesLoading,
      error: fermentablesError,
    }
  }

  async function addFermentable(
    fermentableData: Partial<InventoryFermentable>
  ) {
    fermentablesLoading.value = true
    const response = await api.post<InventoryFermentable>(
      '/inventory/fermentables',
      fermentableData
    )

    if (!response.error.value && response.data.value) {
      fermentables.value.push(response.data.value)
    }

    fermentablesLoading.value = false
    return response
  }

  async function updateFermentable(
    id: string,
    fermentableData: Partial<InventoryFermentable>
  ) {
    fermentablesLoading.value = true
    const response = await api.put<InventoryFermentable>(
      `/inventory/fermentables/${id}`,
      fermentableData
    )

    if (!response.error.value && response.data.value) {
      const index = fermentables.value.findIndex((f) => f.id === id)
      if (index !== -1) fermentables.value[index] = response.data.value
    }

    fermentablesLoading.value = false
    return response
  }

  async function removeFermentable(id: string) {
    fermentablesLoading.value = true
    const response = await api.delete(`/inventory/fermentables/${id}`)

    if (!response.error.value) {
      fermentables.value = fermentables.value.filter((f) => f.id !== id)
    }

    fermentablesLoading.value = false
    return response
  }

  // Yeasts
  const yeasts = useState<InventoryYeast[]>('inventory:yeasts', () => [])
  const yeastsLoading = useState('inventory:yeasts:loading', () => false)
  const yeastsError = useState<string | null>('inventory:yeasts:error', () => null)

  async function fetchYeasts() {
    yeastsLoading.value = true
    yeastsError.value = null

    const response = await api.get<InventoryYeast[]>('/inventory/yeasts')

    if (response.error.value) {
      yeastsError.value = response.error.value
    } else {
      yeasts.value = response.data.value || []
    }

    yeastsLoading.value = false
    return { data: yeasts, loading: yeastsLoading, error: yeastsError }
  }

  async function addYeast(yeastData: Partial<InventoryYeast>) {
    yeastsLoading.value = true
    const response = await api.post<InventoryYeast>(
      '/inventory/yeasts',
      yeastData
    )

    if (!response.error.value && response.data.value) {
      yeasts.value.push(response.data.value)
    }

    yeastsLoading.value = false
    return response
  }

  async function updateYeast(id: string, yeastData: Partial<InventoryYeast>) {
    yeastsLoading.value = true
    const response = await api.put<InventoryYeast>(
      `/inventory/yeasts/${id}`,
      yeastData
    )

    if (!response.error.value && response.data.value) {
      const index = yeasts.value.findIndex((y) => y.id === id)
      if (index !== -1) yeasts.value[index] = response.data.value
    }

    yeastsLoading.value = false
    return response
  }

  async function removeYeast(id: string) {
    yeastsLoading.value = true
    const response = await api.delete(`/inventory/yeasts/${id}`)

    if (!response.error.value) {
      yeasts.value = yeasts.value.filter((y) => y.id !== id)
    }

    yeastsLoading.value = false
    return response
  }

  // Miscs
  const miscs = useState<InventoryMisc[]>('inventory:miscs', () => [])
  const miscsLoading = useState('inventory:miscs:loading', () => false)
  const miscsError = useState<string | null>('inventory:miscs:error', () => null)

  async function fetchMiscs() {
    miscsLoading.value = true
    miscsError.value = null

    const response = await api.get<InventoryMisc[]>('/inventory/miscs')

    if (response.error.value) {
      miscsError.value = response.error.value
    } else {
      miscs.value = response.data.value || []
    }

    miscsLoading.value = false
    return { data: miscs, loading: miscsLoading, error: miscsError }
  }

  async function addMisc(miscData: Partial<InventoryMisc>) {
    miscsLoading.value = true
    const response = await api.post<InventoryMisc>('/inventory/miscs', miscData)

    if (!response.error.value && response.data.value) {
      miscs.value.push(response.data.value)
    }

    miscsLoading.value = false
    return response
  }

  async function updateMisc(id: string, miscData: Partial<InventoryMisc>) {
    miscsLoading.value = true
    const response = await api.put<InventoryMisc>(
      `/inventory/miscs/${id}`,
      miscData
    )

    if (!response.error.value && response.data.value) {
      const index = miscs.value.findIndex((m) => m.id === id)
      if (index !== -1) miscs.value[index] = response.data.value
    }

    miscsLoading.value = false
    return response
  }

  async function removeMisc(id: string) {
    miscsLoading.value = true
    const response = await api.delete(`/inventory/miscs/${id}`)

    if (!response.error.value) {
      miscs.value = miscs.value.filter((m) => m.id !== id)
    }

    miscsLoading.value = false
    return response
  }

  // Get low stock items (amount < threshold)
  function getLowStockItems(threshold: number = 100) {
    const lowHops = hops.value.filter((h) => h.amount < threshold)
    const lowFermentables = fermentables.value.filter(
      (f) => f.amount < threshold
    )
    const lowYeasts = yeasts.value.filter((y) => y.amount < threshold)
    const lowMiscs = miscs.value.filter((m) => m.amount < threshold)

    return {
      hops: lowHops,
      fermentables: lowFermentables,
      yeasts: lowYeasts,
      miscs: lowMiscs,
      total:
        lowHops.length +
        lowFermentables.length +
        lowYeasts.length +
        lowMiscs.length,
    }
  }

  // Check inventory availability for a recipe
  async function checkInventoryAvailability(recipeId: string) {
    const response = await api.get(
      `/batches/check-inventory-availability/${recipeId}`
    )
    return response
  }

  // Consume ingredients for a batch
  //
  // `toastOnError: false` on both: the caller says what did and did not happen
  // (the brew day started, the stock did not change).
  async function consumeIngredients(batchId: number | string, ingredients: ConsumeLine[]) {
    return await api.post<ConsumeResult>(
      `/batches/${batchId}/consume-ingredients`,
      { ingredients },
      { toastOnError: false }
    )
  }

  // Put ingredients the batch took back into stock
  async function returnIngredients(batchId: number | string, ingredients: BatchLineRef[]) {
    return await api.post<{ returned: BatchLineRef[]; not_taken: BatchLineRef[] }>(
      `/batches/${batchId}/return-ingredients`,
      { ingredients },
      { toastOnError: false }
    )
  }

  // Get ingredient tracking for a batch
  async function getIngredientTracking(batchId: string) {
    const response = await api.get(`/batches/${batchId}/ingredient-tracking`)
    return response
  }

  // -- Requests that reject instead of returning an error ref (#5) -----------
  //
  // Moved out of the planning phase's misc card and the recipe page with the
  // requests unchanged. They reject with an `ApiError` on a non-2xx answer and
  // with fetch's own error when there is no answer, and touch none of the
  // shared state above; `addMisc` and friends toast and swallow instead.

  /** The active miscs of the ingredient library, to pick one from. */
  async function listLibraryMiscs<T = unknown>() {
    return await requestApiJson<T[]>(
      buildUrl('/api/library/miscs?active_only=true&limit=500')
    )
  }

  /** Add a misc to a batch (the body carries `batch_id`). */
  async function addBatchMisc(misc: Record<string, unknown>) {
    await sendApiRequest(buildUrl('/inventory/miscs'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(misc),
    })
  }

  /**
   * Add a fermentable row to a batch (the body carries `batch_id`): what a
   * cider is back-sweetened with, a row with the stage "Back-sweeten".
   */
  async function addBatchFermentable(fermentable: Record<string, unknown>) {
    await sendApiRequest(buildUrl('/inventory/fermentables'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(fermentable),
    })
  }

  /** Take a fermentable row off its batch again. */
  async function removeBatchFermentable(id: number | string) {
    await sendApiRequest(buildUrl(`/inventory/fermentables/${id}`), { method: 'DELETE' })
  }

  /**
   * One stock item, for an ingredient a recipe links to. Uses `$fetch`, like
   * the recipe page it came from, so its errors keep the `data.detail` the
   * page's toasts read.
   */
  async function getStockItem(id: number | string) {
    return await $fetch(buildUrl(`/inventory/items/${id}`))
  }

  /**
   * Does the install have a stock item at all (active or not)? The recipe
   * page asks before calling an ingredient "unlinked": with no stock there is
   * nothing to link it to. One row is enough to tell.
   */
  async function hasAnyStockItem(): Promise<boolean> {
    const items = await $fetch<unknown[]>(
      buildUrl('/inventory/items?limit=1&active_only=false')
    )
    return Array.isArray(items) && items.length > 0
  }

  // Force a refetch of every inventory category (e.g. after a mutation).
  const refresh = () =>
    Promise.all([fetchHops(), fetchFermentables(), fetchYeasts(), fetchMiscs()])

  return {
    refresh,

    // Hops
    hops,
    hopsLoading,
    hopsError,
    fetchHops,
    addHop,
    updateHop,
    removeHop,

    // Fermentables
    fermentables,
    fermentablesLoading,
    fermentablesError,
    fetchFermentables,
    addFermentable,
    updateFermentable,
    removeFermentable,

    // Yeasts
    yeasts,
    yeastsLoading,
    yeastsError,
    fetchYeasts,
    addYeast,
    updateYeast,
    removeYeast,

    // Miscs
    miscs,
    miscsLoading,
    miscsError,
    fetchMiscs,
    addMisc,
    updateMisc,
    removeMisc,

    // Utility
    getLowStockItems,
    hasAnyStockItem,
    checkInventoryAvailability,
    consumeIngredients,
    returnIngredients,
    getIngredientTracking,

    // Rejecting requests (#5)
    listLibraryMiscs,
    addBatchMisc,
    addBatchFermentable,
    removeBatchFermentable,
    getStockItem,
  }
}
