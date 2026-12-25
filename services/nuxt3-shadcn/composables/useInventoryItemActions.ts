/**
 * What Manage Inventory does to one stock item: record a purchase, a use or an
 * adjustment (each through its dialog), show its transaction history, delete
 * it.
 *
 * Extracted from `pages/inventory/manage.vue` (#66) with the requests, the
 * reloads after each and the toasts unchanged. The dialogs' open state and
 * forms live here; the dialogs themselves are components the page binds to
 * them.
 */
import { ref, type Ref } from 'vue'
import type {
  AdjustmentInput,
  PurchaseTransactionInput,
  StockItem,
  StockTransaction,
  UsageTransactionInput,
  useInventoryLedger,
} from '~/composables/useInventoryLedger'
import type { ScrapingSupplier } from '~/composables/useSupplierScraper'
import {
  adjustFormFor,
  emptyAdjustForm,
  emptyPurchaseForm,
  emptyUsageForm,
  purchaseFormFor,
  purchaseFormForNewItem,
  usageFormFor,
} from '@/composables/inventoryManage'
import { errorMessage } from '@/lib/errors'
import { tx } from '@/lib/translate'

export type InventoryToast = {
  success: (message: string) => void
  error: (message: string) => void
}

export interface InventoryItemActionsOptions {
  inventoryLedger: ReturnType<typeof useInventoryLedger>
  suppliers: Ref<ScrapingSupplier[]>
  toast: InventoryToast | undefined
  loadItems: () => Promise<void>
  loadDashboard: () => Promise<void>
}

export function useInventoryItemActions(o: InventoryItemActionsOptions) {
  const { inventoryLedger, toast } = o
  const selectedItem = ref<StockItem | null>(null)

  const showPurchaseDialog = ref(false)
  const showUsageDialog = ref(false)
  const showAdjustDialog = ref(false)
  const showTransactionsDialog = ref(false)
  /**
   * The history dialog's own list (#538). It used to load into the History
   * tab's list, so after it had been opened the tab showed that one item.
   */
  const itemTransactions = ref<StockTransaction[]>([])

  const purchaseForm = ref<PurchaseTransactionInput>(emptyPurchaseForm())
  const usageForm = ref<UsageTransactionInput>(emptyUsageForm())
  const adjustForm = ref<AdjustmentInput>(emptyAdjustForm())

  /** An item just made from a catalog product: record what was bought. */
  const openPurchaseDialogForItem = (item: StockItem) => {
    selectedItem.value = item
    purchaseForm.value = purchaseFormForNewItem(item, purchaseForm.value, o.suppliers.value)
    showPurchaseDialog.value = true
  }

  // Record purchase
  const openPurchaseDialog = (item: StockItem) => {
    selectedItem.value = item
    purchaseForm.value = purchaseFormFor(item)
    showPurchaseDialog.value = true
  }

  const handleRecordPurchase = async () => {
    try {
      await inventoryLedger.recordPurchase(purchaseForm.value)
      showPurchaseDialog.value = false
      await o.loadItems()
      await o.loadDashboard()
      toast?.success(tx('Purchase recorded'))
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to record purchase')))
    }
  }

  // Record usage
  const openUsageDialog = (item: StockItem) => {
    selectedItem.value = item
    usageForm.value = usageFormFor(item)
    showUsageDialog.value = true
  }

  const handleRecordUsage = async () => {
    try {
      await inventoryLedger.recordUsage(usageForm.value)
      showUsageDialog.value = false
      await o.loadItems()
      await o.loadDashboard()
      toast?.success(tx('Usage recorded'))
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to record usage')))
    }
  }

  // Adjust stock
  const openAdjustDialog = (item: StockItem) => {
    selectedItem.value = item
    adjustForm.value = adjustFormFor(item)
    showAdjustDialog.value = true
  }

  const handleAdjust = async () => {
    try {
      await inventoryLedger.recordAdjustment(adjustForm.value)
      showAdjustDialog.value = false
      await o.loadItems()
      await o.loadDashboard()
      toast?.success(tx('Inventory adjusted'))
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to adjust inventory')))
    }
  }

  // View item transactions
  const openTransactionsDialog = async (item: StockItem) => {
    selectedItem.value = item
    try {
      itemTransactions.value = await inventoryLedger.fetchTransactions({
        stock_item_id: item.id,
        limit: 50,
      })
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to load the history')))
      return
    }
    showTransactionsDialog.value = true
  }

  // Delete item
  const handleDeleteItem = async (item: StockItem) => {
    if (!confirm(tx('Delete "{0}"? This will also delete all transaction history.', [item.name]))) return
    try {
      await inventoryLedger.deleteStockItem(item.id)
      await o.loadItems()
      await o.loadDashboard()
      toast?.success(tx('Item deleted'))
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to delete item')))
    }
  }

  return {
    selectedItem,
    showPurchaseDialog,
    showUsageDialog,
    showAdjustDialog,
    showTransactionsDialog,
    itemTransactions,
    purchaseForm,
    usageForm,
    adjustForm,
    openPurchaseDialogForItem,
    openPurchaseDialog,
    handleRecordPurchase,
    openUsageDialog,
    handleRecordUsage,
    openAdjustDialog,
    handleAdjust,
    openTransactionsDialog,
    handleDeleteItem,
  }
}
