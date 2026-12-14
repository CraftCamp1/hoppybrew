/**
 * What the shopping list already holds for each planning row, matched by
 * name, read once per hydration. Moved out of `useBatchIngredientRows.ts`
 * (#66).
 */
import type { Ref } from 'vue'
import type { IngredientRowsContext } from './types'

export function shoppingListSync(
  { inventoryLedger, fermentablesData, hopsData, miscsData }: IngredientRowsContext,
  shoppingListSynced: Ref<boolean>
) {
  // Sync shopping list items with fermentables on load
  async function syncShoppingListWithFermentables() {
    if (shoppingListSynced.value) return

    try {
      // Fetch all wanted items (shopping list)
      const wantedItems = await inventoryLedger.fetchWantedItems({})


      // Match by custom_name and update fermentables
      for (let idx = 0; idx < fermentablesData.value.length; idx++) {
        const ferm = fermentablesData.value[idx]

        // Find matching wanted items for this fermentable
        const matchingItems = wantedItems.filter(item => 
          item.custom_name === ferm.name && 
          item.category === 'fermentable' &&
          item.status !== 'received' &&
          item.status !== 'cancelled'
        )

        if (matchingItems.length > 0) {
          // Sum up all quantities for this fermentable
          const totalOrderAmount = matchingItems.reduce((sum, item) => sum + (item.quantity || 0), 0)
          // Use the most recent item's ID for potential removal
          const latestItem = matchingItems[matchingItems.length - 1]


          fermentablesData.value[idx] = {
            ...fermentablesData.value[idx],
            onOrder: true,
            orderAmount: totalOrderAmount,
            savedOrderAmount: totalOrderAmount,
            orderOtherAmount: totalOrderAmount - (latestItem.quantity || 0),
            wantedItemId: latestItem.id,
            supplierProductId: latestItem.product_id
          }
        }
      }

      // Match by custom_name and update hops
      for (let idx = 0; idx < hopsData.value.length; idx++) {
        const hop = hopsData.value[idx]

        // Find matching wanted items for this hop
        const matchingItems = wantedItems.filter(item => 
          item.custom_name === hop.name && 
          item.category === 'hop' &&
          item.status !== 'received' &&
          item.status !== 'cancelled'
        )

        if (matchingItems.length > 0) {
          // Sum up all quantities for this hop
          const totalOrderAmount = matchingItems.reduce((sum, item) => sum + (item.quantity || 0), 0)
          // Use the most recent item's ID for potential removal
          const latestItem = matchingItems[matchingItems.length - 1]


          hopsData.value[idx] = {
            ...hopsData.value[idx],
            onOrder: true,
            orderAmount: totalOrderAmount,
            wantedItemId: latestItem.id,
            supplierProductId: latestItem.product_id
          }
        }
      }

      // Match by custom_name and update miscs
      for (let idx = 0; idx < miscsData.value.length; idx++) {
        const misc = miscsData.value[idx]

        const matchingItems = wantedItems.filter(item =>
          item.custom_name === misc.name &&
          item.category === 'misc' &&
          item.status !== 'received' &&
          item.status !== 'cancelled'
        )

        if (matchingItems.length > 0) {
          const totalOrderAmount = matchingItems.reduce((sum, item) => sum + (item.quantity || 0), 0)
          const latestItem = matchingItems[matchingItems.length - 1]

          miscsData.value[idx] = {
            ...miscsData.value[idx],
            onOrder: true,
            orderAmount: totalOrderAmount,
            wantedItemId: latestItem.id,
            supplierProductId: latestItem.product_id
          }
        }
      }

      shoppingListSynced.value = true
    } catch (error) {
      console.error('Failed to sync shopping list:', error)
    }
  }

  return { syncShoppingListWithFermentables }
}
