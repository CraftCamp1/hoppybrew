/**
 * The stock count's Add an item: an item on the shelf that is not in the
 * list goes into the inventory straight away with nothing on hand, and the
 * count is what puts its quantity there (#66).
 *
 * Extracted from pages/inventory/count.vue with the request unchanged. The
 * usual unit follows the category until the brewer picks one himself.
 */
import { ref, watch } from 'vue'
import type { useInventoryLedger } from '~/composables/useInventoryLedger'
import type { StockCountState } from '@/composables/useStockCount'
import { newStockCountItem, stockCountUnitFor, type NewStockCountItem } from '@/composables/stockCountView'
import { errorMessage } from '@/lib/errors'
import { tx } from '@/lib/translate'

export interface StockCountAddItemOptions {
  ledger: ReturnType<typeof useInventoryLedger>
  count: StockCountState
  toast: { success: (message: string) => void } | undefined
  scrollToRow: (id: number, focus?: boolean) => Promise<void>
}

export function useStockCountAddItem(o: StockCountAddItemOptions) {
  const { count } = o

  const showAddItem = ref(false)
  const addingItem = ref(false)
  const addItemError = ref<string | null>(null)
  const newItem = ref<NewStockCountItem>({ name: '', category: 'fermentable', default_unit: 'kg' })
  const unitChosen = ref(false)

  const openAddItem = (name = '') => {
    newItem.value = newStockCountItem(name, count.category.value)
    unitChosen.value = false
    addItemError.value = null
    showAddItem.value = true
  }

  watch(
    () => newItem.value.category,
    (value) => {
      if (!unitChosen.value) newItem.value.default_unit = stockCountUnitFor(value)
    }
  )

  const addItem = async () => {
    const name = newItem.value.name.trim()
    if (!name || addingItem.value) return
    addingItem.value = true
    addItemError.value = null
    try {
      const created = await o.ledger.createStockItem({ ...newItem.value, name })
      // New in the ledger, so nothing on hand yet: the count is what puts it there.
      count.items.value = [...count.items.value, { ...created, current_stock: 0 }]
      showAddItem.value = false
      count.resetFilters()
      o.toast?.success(tx('{0} added. Type how much there is.', [created.name]))
      o.scrollToRow(created.id, true)
    } catch (e) {
      addItemError.value = errorMessage(e, tx('Failed to add the item'))
    } finally {
      addingItem.value = false
    }
  }

  return { showAddItem, addingItem, addItemError, newItem, unitChosen, openAddItem, addItem }
}
