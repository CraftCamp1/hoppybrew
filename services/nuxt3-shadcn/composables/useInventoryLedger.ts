// composables/useInventoryLedger.ts
/**
 * Inventory Ledger Composable
 *
 * Transaction-based inventory management with:
 * - Inventory items with computed balances
 * - Transactions (purchases, usage, adjustments)
 * - Shopping list (wanted items) with order workflow
 * - Inventory dashboard & cost analytics
 */

// The code lives in `composables/inventoryLedger/`, one module per concern
// (#66); this module puts them together and re-exports every name it always
// exported, so callers and Nuxt's auto-imports are unchanged.

import { ledgerFetch } from './inventoryLedger/apiFetch'
import { stockLedgerApi } from './inventoryLedger/stockApi'
import { shoppingListApi } from './inventoryLedger/shoppingApi'
import { reactiveLedgerLists } from './inventoryLedger/reactiveLists'

export type {
  StockItem,
  StockTransaction,
  BatchStockLine,
  BatchStockKind,
  WantedItemStatus,
  WantedItemPriority,
  WantedItem,
  LinkedProduct,
  OrderRenameResult,
  CreateStockItem,
  PurchaseTransactionInput,
  UsageTransactionInput,
  AdjustmentInput,
  PurchaseTransactionBody,
  UsageTransactionBody,
  AdjustmentBody,
  StockCountInput,
  StockCountLineResult,
  StockCountResult,
  CreateWantedItem,
  WantedItemUpdateInput,
  MarkAsOrderedInput,
  MarkAsShippedInput,
  ReceiveOrderInput,
  InventoryDashboard,
  CostAnalysisReport,
  ItemCostHistory,
} from './inventoryLedger/types'

export {
  purchaseRequestBody,
  usageRequestBody,
  adjustmentRequestBody,
  wantedItemRequestBody,
  wantedItemUpdateRequestBody,
  markAsOrderedRequestBody,
  markAsShippedRequestBody,
  receiveOrderRequestBody,
} from './inventoryLedger/requestBodies'

// =============================================================================
// Composable
// =============================================================================

export function useInventoryLedger() {
  const { buildUrl } = useApiConfig()
  const apiFetch = ledgerFetch(buildUrl)
  const stock = stockLedgerApi(apiFetch)
  const shopping = shoppingListApi(apiFetch)
  const { useStockItems, useShoppingList } = reactiveLedgerLists(
    stock.fetchStockItems,
    shopping.fetchWantedItems
  )

  return {
    // Inventory Items
    fetchStockItems: stock.fetchStockItems,
    fetchStockItem: stock.fetchStockItem,
    fetchBatchStock: stock.fetchBatchStock,
    createStockItem: stock.createStockItem,
    createStockItemFromProduct: stock.createStockItemFromProduct,
    updateStockItem: stock.updateStockItem,
    deleteStockItem: stock.deleteStockItem,

    // Transactions
    fetchTransactions: stock.fetchTransactions,
    recordPurchase: stock.recordPurchase,
    recordUsage: stock.recordUsage,
    recordAdjustment: stock.recordAdjustment,
    recordStockCount: stock.recordStockCount,

    // Shopping List
    fetchWantedItems: shopping.fetchWantedItems,
    fetchWantedItem: shopping.fetchWantedItem,
    fetchOrderItems: shopping.fetchOrderItems,
    addToShoppingList: shopping.addToShoppingList,
    addProductToShoppingList: shopping.addProductToShoppingList,
    updateWantedItem: shopping.updateWantedItem,
    markAsOrdered: shopping.markAsOrdered,
    markAsShipped: shopping.markAsShipped,
    receiveOrder: shopping.receiveOrder,
    receiveWithoutStock: shopping.receiveWithoutStock,
    deleteWantedItem: shopping.deleteWantedItem,

    // Order Attachments
    fetchOrderAttachments: shopping.fetchOrderAttachments,
    uploadOrderAttachment: shopping.uploadOrderAttachment,
    deleteOrderAttachment: shopping.deleteOrderAttachment,
    renameOrder: shopping.renameOrder,

    // Dashboard & Analytics
    fetchDashboard: stock.fetchDashboard,
    fetchCostAnalysis: stock.fetchCostAnalysis,
    fetchItemCostHistory: stock.fetchItemCostHistory,

    // Reactive Helpers
    useStockItems,
    useShoppingList,
  }
}
