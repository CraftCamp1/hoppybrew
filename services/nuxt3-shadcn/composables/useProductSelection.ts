/**
 * The Product Catalog's bulk selection: which product ids are ticked, and the
 * select-all box. Any change to the filtered list clears it.
 *
 * Extracted from pages/products/index.vue (#66).
 */
import { ref, watch } from 'vue'
import type { Ref } from 'vue'
import type { SupplierProduct } from '~/composables/useSupplierScraper'

export function useProductSelection(filteredProducts: Ref<SupplierProduct[]>) {
  const selectedProducts = ref<Set<number>>(new Set())
  const selectAll = ref(false)

  const toggleSelectAll = () => {
    if (selectAll.value) {
      // Deselect all
      selectedProducts.value.clear()
      selectAll.value = false
    } else {
      // Select all filtered products
      filteredProducts.value.forEach((p) => {
        if (p.id) selectedProducts.value.add(p.id)
      })
      selectAll.value = true
    }
  }

  const toggleProductSelection = (productId: number) => {
    if (selectedProducts.value.has(productId)) {
      selectedProducts.value.delete(productId)
    } else {
      selectedProducts.value.add(productId)
    }
    // Update selectAll state
    selectAll.value = selectedProducts.value.size === filteredProducts.value.length
  }

  const isProductSelected = (productId: number) => {
    return selectedProducts.value.has(productId)
  }

  const clearSelection = () => {
    selectedProducts.value.clear()
    selectAll.value = false
  }

  // Watch for filter changes to update selectAll state
  watch(filteredProducts, () => {
    // Clear selection when filters change
    clearSelection()
  })

  return {
    selectedProducts,
    selectAll,
    toggleSelectAll,
    toggleProductSelection,
    isProductSelected,
    clearSelection,
  }
}
