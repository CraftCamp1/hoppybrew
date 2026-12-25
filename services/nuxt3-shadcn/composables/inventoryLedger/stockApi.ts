/**
 * The stock side of the inventory ledger: items, transactions, stock counts,
 * the dashboard and cost analytics.
 *
 * Internal to `composables/useInventoryLedger`, which is the public face of
 * these modules and re-exports what callers use. This folder is not
 * auto-imported by Nuxt (only the top level of `composables/` is).
 */

import { calendarDay } from '@/composables/calendarDay'
import type { LedgerFetch } from './apiFetch'
import {
  adjustmentRequestBody,
  purchaseRequestBody,
  usageRequestBody,
} from './requestBodies'
import type {
  AdjustmentInput,
  BatchStockLine,
  CostAnalysisReport,
  CreateStockItem,
  InventoryDashboard,
  ItemCostHistory,
  PurchaseTransactionInput,
  StockCountInput,
  StockCountResult,
  StockItem,
  StockTransaction,
  UsageTransactionInput,
} from './types'

/** The brewer's calendar day, `YYYY-MM-DD`, sent with the stock reads (#628). */
const brewerToday = (): string => calendarDay(new Date()) as string

export function stockLedgerApi(apiFetch: LedgerFetch) {
  // ---------------------------------------------------------------------------
  // Inventory Items
  // ---------------------------------------------------------------------------

  const fetchStockItems = async (params?: {
    category?: string
    product_id?: number
    search?: string
    low_stock_only?: boolean
    active_only?: boolean
    limit?: number
    offset?: number
  }): Promise<StockItem[]> => {
    const query = new URLSearchParams()
    if (params?.category) query.set('category', params.category)
    if (params?.product_id !== undefined)
      query.set('product_id', String(params.product_id))
    if (params?.search) query.set('search', params.search)
    if (params?.low_stock_only) query.set('low_stock_only', 'true')
    if (params?.active_only !== undefined)
      query.set('active_only', String(params.active_only))
    if (params?.limit) query.set('limit', String(params.limit))
    if (params?.offset) query.set('offset', String(params.offset))
    // The brewer's day, which the server judges "nearest expiry" by (#628):
    // its own is UTC, already tomorrow in the evening west of Greenwich.
    query.set('today', brewerToday())

    return await apiFetch<StockItem[]>(`/inventory/items?${query}`)
  }

  const fetchStockItem = async (
    id: number,
    includeTransactions = false
  ): Promise<StockItem> => {
    const query = new URLSearchParams()
    if (includeTransactions) query.set('include_transactions', 'true')
    query.set('today', brewerToday())
    return await apiFetch<StockItem>(`/inventory/items/${id}?${query}`)
  }

  /**
   * Each of a batch's ingredients with its stock: what is on hand, which
   * stock item it is taken from, and whether it was taken already. The server
   * finds the stock item, so the planning cards, the list on brew day and
   * what is taken agree.
   */
  const fetchBatchStock = async (batchId: number | string): Promise<BatchStockLine[]> =>
    await apiFetch<BatchStockLine[]>(`/batches/${batchId}/stock`)

  const createStockItem = async (item: CreateStockItem): Promise<StockItem> => {
    return await apiFetch<StockItem>(`/inventory/items`, {
      method: 'POST',
      body: JSON.stringify(item),
    })
  }

  const createStockItemFromProduct = async (
    productId: number
  ): Promise<StockItem> => {
    return await apiFetch<StockItem>(
      `/inventory/items/from-product/${productId}`,
      {
      method: 'POST',
      }
    )
  }

  const updateStockItem = async (
    id: number,
    updates: Partial<CreateStockItem>
  ): Promise<StockItem> => {
    return await apiFetch<StockItem>(`/inventory/items/${id}`, {
      method: 'PUT',
      body: JSON.stringify(updates),
    })
  }

  const deleteStockItem = async (id: number): Promise<void> => {
    await apiFetch<void>(`/inventory/items/${id}`, { method: 'DELETE' })
  }

  // ---------------------------------------------------------------------------
  // Transactions
  // ---------------------------------------------------------------------------

  const fetchTransactions = async (params?: {
    stock_item_id?: number
    transaction_type?: string
    batch_id?: number
    from_date?: string
    to_date?: string
    limit?: number
    offset?: number
  }): Promise<StockTransaction[]> => {
    const query = new URLSearchParams()
    if (params?.stock_item_id)
      query.set('stock_item_id', String(params.stock_item_id))
    if (params?.transaction_type)
      query.set('transaction_type', params.transaction_type)
    if (params?.batch_id) query.set('batch_id', String(params.batch_id))
    if (params?.from_date) query.set('from_date', params.from_date)
    if (params?.to_date) query.set('to_date', params.to_date)
    if (params?.limit) query.set('limit', String(params.limit))
    if (params?.offset) query.set('offset', String(params.offset))

    const url = query.toString()
      ? `/inventory/transactions?${query}`
      : `/inventory/transactions`
    return await apiFetch<StockTransaction[]>(url)
  }

  const recordPurchase = async (
    purchase: PurchaseTransactionInput
  ): Promise<StockTransaction> => {
    return await apiFetch<StockTransaction>(
      `/inventory/transactions/purchase`,
      {
      method: 'POST',
      body: JSON.stringify(purchaseRequestBody(purchase)),
      }
    )
  }

  const recordUsage = async (
    usage: UsageTransactionInput
  ): Promise<StockTransaction> => {
    return await apiFetch<StockTransaction>(`/inventory/transactions/use`, {
      method: 'POST',
      body: JSON.stringify(usageRequestBody(usage)),
    })
  }

  const recordAdjustment = async (
    adjustment: AdjustmentInput
  ): Promise<StockTransaction> => {
    return await apiFetch<StockTransaction>(`/inventory/transactions/adjust`, {
      method: 'POST',
      body: JSON.stringify(adjustmentRequestBody(adjustment)),
    })
  }

  /**
   * Save a whole stock count in one request. The server compares each count
   * with the ledger as it stands and writes one adjustment per item that
   * differs -- all of them, or none.
   */
  const recordStockCount = async (
    count: StockCountInput
  ): Promise<StockCountResult> => {
    return await apiFetch<StockCountResult>(`/inventory/stock-count`, {
      method: 'POST',
      body: JSON.stringify(count),
    })
  }

  // ---------------------------------------------------------------------------
  // Dashboard & Analytics
  // ---------------------------------------------------------------------------

  const fetchDashboard = async (): Promise<InventoryDashboard> => {
    // "Expiring soon" is 30 days from the brewer's day, not the server's (#628).
    return await apiFetch<InventoryDashboard>(`/inventory/dashboard?today=${brewerToday()}`)
  }

  const fetchCostAnalysis = async (params?: {
    from_date?: string
    to_date?: string
  }): Promise<CostAnalysisReport> => {
    const query = new URLSearchParams()
    if (params?.from_date) query.set('from_date', params.from_date)
    if (params?.to_date) query.set('to_date', params.to_date)

    const url = query.toString()
      ? `/inventory/analytics/costs?${query}`
      : `/inventory/analytics/costs`
    return await apiFetch<CostAnalysisReport>(url)
  }

  const fetchItemCostHistory = async (
    itemId: number
  ): Promise<ItemCostHistory> => {
    return await apiFetch<ItemCostHistory>(
      `/inventory/analytics/item/${itemId}/history`
    )
  }

  return {
    // Inventory Items
    fetchStockItems,
    fetchStockItem,
    fetchBatchStock,
    createStockItem,
    createStockItemFromProduct,
    updateStockItem,
    deleteStockItem,

    // Transactions
    fetchTransactions,
    recordPurchase,
    recordUsage,
    recordAdjustment,
    recordStockCount,

    // Dashboard & Analytics
    fetchDashboard,
    fetchCostAnalysis,
    fetchItemCostHistory,
  }
}
