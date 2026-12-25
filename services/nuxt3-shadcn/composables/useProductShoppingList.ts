/**
 * The Product Catalog's "Add to Shopping List" dialog: quantity, priority and
 * reason for the selected products, added one by one through the inventory
 * ledger.
 *
 * Extracted from pages/products/index.vue (#66).
 */
import { ref } from 'vue'
import { errorMessage } from '@/lib/errors'
import type { Ref } from 'vue'
import { useInventoryLedger } from '~/composables/useInventoryLedger'
import type { WantedItemPriority } from '~/composables/useInventoryLedger'
import type { CatalogToast } from '@/composables/useProductImageRefresh'
import { plural } from '~/lib/plural'
import { tx } from '@/lib/translate'

export function useProductShoppingList(options: {
  selectedProducts: Ref<Set<number>>
  clearSelection: () => void
  toast?: CatalogToast
}) {
  const { selectedProducts, clearSelection, toast } = options

  // Inventory ledger for adding to shopping list
  const inventoryLedger = useInventoryLedger()

  const showShoppingListDialog = ref(false)
  const shoppingListQuantity = ref(1)
  const shoppingListPriority = ref<WantedItemPriority>('normal')
  const shoppingListReason = ref('')
  const addingToShoppingList = ref(false)

  const openShoppingListDialog = () => {
    if (selectedProducts.value.size === 0) return
    shoppingListQuantity.value = 1
    shoppingListPriority.value = 'normal'
    shoppingListReason.value = ''
    showShoppingListDialog.value = true
  }

  const handleAddToShoppingList = async () => {
    if (selectedProducts.value.size === 0) return

    addingToShoppingList.value = true
    let successCount = 0
    let errorCount = 0

    try {
      const productIds = Array.from(selectedProducts.value)

      for (const productId of productIds) {
        try {
          await inventoryLedger.addProductToShoppingList(
            productId,
            shoppingListQuantity.value,
            shoppingListPriority.value,
            shoppingListReason.value || undefined
          )
          successCount++
        } catch (e) {
          console.error(`Failed to add product ${productId} to shopping list:`, e)
          errorCount++
        }
      }

      if (successCount > 0) {
        toast?.success(tx('Added {0} to shopping list', [plural(successCount, 'product')]))
      }
      if (errorCount > 0) {
        toast?.error(tx('Failed to add {0}', [plural(errorCount, 'product')]))
      }

      showShoppingListDialog.value = false
      clearSelection()
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to add products to shopping list')))
    } finally {
      addingToShoppingList.value = false
    }
  }

  const closeShoppingListDialog = () => {
    showShoppingListDialog.value = false
    shoppingListQuantity.value = 1
    shoppingListPriority.value = 'normal'
    shoppingListReason.value = ''
  }

  return {
    showShoppingListDialog,
    shoppingListQuantity,
    shoppingListPriority,
    shoppingListReason,
    addingToShoppingList,
    openShoppingListDialog,
    handleAddToShoppingList,
    closeShoppingListDialog,
  }
}
