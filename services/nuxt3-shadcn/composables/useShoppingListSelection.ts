/**
 * The shopping list's bulk selection (#66): ticked rows, ticking a whole
 * group, and which of the ticked items are still wanted (only those can be
 * ordered together).
 *
 * Extracted from pages/inventory/shopping-list/index.vue unchanged. The
 * selection is kept by id, so it survives a reload of the list.
 */
import { computed, ref, type Ref } from 'vue'
import type { WantedItem } from '~/composables/useInventoryLedger'

export function useShoppingListSelection(items: Ref<WantedItem[]>) {
  const selectedItemIds = ref<number[]>([])

  const isSelected = (item: WantedItem) => selectedItemIds.value.includes(item.id)

  const toggleItem = (item: WantedItem, e: Event) => {
    e.stopPropagation()
    const idx = selectedItemIds.value.indexOf(item.id)
    if (idx >= 0) selectedItemIds.value.splice(idx, 1)
    else selectedItemIds.value.push(item.id)
  }

  const isGroupAllSelected = (groupItems: WantedItem[]) =>
    groupItems.length > 0 && groupItems.every((i) => selectedItemIds.value.includes(i.id))

  const isGroupIndeterminate = (groupItems: WantedItem[]) =>
    groupItems.some((i) => selectedItemIds.value.includes(i.id)) && !isGroupAllSelected(groupItems)

  const toggleGroup = (groupItems: WantedItem[], e: Event) => {
    e.stopPropagation()
    if (isGroupAllSelected(groupItems)) {
      selectedItemIds.value = selectedItemIds.value.filter((id) => !groupItems.some((i) => i.id === id))
    } else {
      const toAdd = groupItems.filter((i) => !selectedItemIds.value.includes(i.id)).map((i) => i.id)
      selectedItemIds.value.push(...toAdd)
    }
  }

  const clearSelection = () => {
    selectedItemIds.value = []
  }

  /** Untick these items, the rest stay ticked (a partly failed bulk order, #581). */
  const deselect = (ids: number[]) => {
    selectedItemIds.value = selectedItemIds.value.filter((id) => !ids.includes(id))
  }

  const selectedItems = computed(() => items.value.filter((i) => selectedItemIds.value.includes(i.id)))
  const selectedWantedItems = computed(() => selectedItems.value.filter((i) => i.status === 'wanted'))

  return {
    selectedItemIds,
    isSelected,
    toggleItem,
    isGroupAllSelected,
    isGroupIndeterminate,
    toggleGroup,
    clearSelection,
    deselect,
    selectedItems,
    selectedWantedItems,
  }
}
