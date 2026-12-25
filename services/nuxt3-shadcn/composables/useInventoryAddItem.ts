/**
 * Manage Inventory's Add Inventory Item dialog: picking a product from the
 * supplier catalog (searched as you type), or a custom item, and creating it.
 *
 * Extracted from `pages/inventory/manage.vue` (#66) with the requests, the
 * 300 ms search debounce and the messages unchanged. An item made from a
 * product goes straight on to its purchase (`openPurchaseDialogForItem`); a
 * product that already has an item opens that one instead.
 */
import { ref, watch } from 'vue'
import type {
  CreateStockItem,
  StockItem,
  useInventoryLedger,
} from '~/composables/useInventoryLedger'
import type { SupplierProduct } from '~/composables/useSupplierScraper'
import { refusedAs } from '@/composables/useApi'
import { emptyNewItemForm } from '@/composables/inventoryManage'
import type { InventoryToast } from '@/composables/useInventoryItemActions'
import { errorMessage } from '@/lib/errors'
import { tx } from '@/lib/translate'

export interface InventoryAddItemOptions {
  inventoryLedger: ReturnType<typeof useInventoryLedger>
  searchSupplierProducts: (params: URLSearchParams) => Promise<unknown>
  fetchSuppliers: () => Promise<unknown>
  toast: InventoryToast | undefined
  loadItems: () => Promise<void>
  loadDashboard: () => Promise<void>
  openPurchaseDialogForItem: (item: StockItem) => void
}

export function useInventoryAddItem(o: InventoryAddItemOptions) {
  const { inventoryLedger, toast } = o

  const showAddItemDialog = ref(false)
  const addItemMode = ref<'product' | 'custom'>('product')
  const productSearchQuery = ref('')
  const productSupplierFilter = ref<number | 'all'>('all')
  const productSearchResults = ref<SupplierProduct[]>([])
  const productSearchLoading = ref(false)
  const productSearchError = ref<string | null>(null)
  const selectedProduct = ref<SupplierProduct | null>(null)
  const creatingFromProduct = ref(false)
  let productSearchDebounce: ReturnType<typeof setTimeout> | null = null

  const newItemForm = ref<CreateStockItem>(emptyNewItemForm())

  const resetNewItemForm = () => {
    newItemForm.value = emptyNewItemForm()
  }

  const resetAddItemDialog = () => {
    addItemMode.value = 'product'
    productSearchQuery.value = ''
    productSupplierFilter.value = 'all'
    productSearchResults.value = []
    productSearchLoading.value = false
    productSearchError.value = null
    selectedProduct.value = null
    creatingFromProduct.value = false
    resetNewItemForm()
  }

  // Create inventory item
  const handleCreateItem = async () => {
    try {
      await inventoryLedger.createStockItem(newItemForm.value)
      showAddItemDialog.value = false
      resetNewItemForm()
      await o.loadItems()
      await o.loadDashboard()
      toast?.success(tx('Inventory item created'))
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to create item')))
    }
  }

  const fetchProductSearch = async () => {
    const q = productSearchQuery.value.trim()
    if (q.length < 2) {
      productSearchResults.value = []
      productSearchError.value = null
      return
    }

    productSearchLoading.value = true
    productSearchError.value = null
    try {
      const params = new URLSearchParams()
      params.set('limit', '25')
      params.set('search', q)
      if (productSupplierFilter.value !== 'all') {
        params.set('supplier_id', String(productSupplierFilter.value))
      }

      const data = (await o
        .searchSupplierProducts(params)
        .catch(refusedAs(tx('Failed to search products')))) as { products?: SupplierProduct[] } | null
      productSearchResults.value = data?.products || []
    } catch (e) {
      productSearchError.value = errorMessage(e, tx('Failed to search products'))
      productSearchResults.value = []
    } finally {
      productSearchLoading.value = false
    }
  }

  const selectProduct = (p: SupplierProduct) => {
    selectedProduct.value = p
  }

  const handleCreateFromProduct = async () => {
    if (!selectedProduct.value?.id) return
    creatingFromProduct.value = true
    try {
      let created: StockItem | null = null
      try {
        created = await inventoryLedger.createStockItemFromProduct(selectedProduct.value.id)
      } catch (e) {
        const msg = errorMessage(e, '')
        if (msg.toLowerCase().includes('already exists')) {
          const existing = await inventoryLedger.fetchStockItems({
            product_id: selectedProduct.value.id,
            active_only: true,
            limit: 10,
          })
          if (existing.length > 0) {
            created = existing[0]
          }
        } else {
          throw e
        }
      }

      if (!created) throw new Error(tx('Could not create inventory item'))

      showAddItemDialog.value = false
      await Promise.all([o.loadDashboard(), o.loadItems()])
      o.openPurchaseDialogForItem(created)
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to create item from product')))
    } finally {
      creatingFromProduct.value = false
    }
  }

  watch(showAddItemDialog, (open) => {
    if (open) {
      resetAddItemDialog()
      o.fetchSuppliers()
    }
  })

  watch([productSearchQuery, productSupplierFilter], () => {
    if (addItemMode.value !== 'product') return
    if (productSearchDebounce) clearTimeout(productSearchDebounce)
    productSearchDebounce = setTimeout(() => {
      fetchProductSearch()
    }, 300)
  })

  return {
    showAddItemDialog,
    addItemMode,
    productSearchQuery,
    productSupplierFilter,
    productSearchResults,
    productSearchLoading,
    productSearchError,
    selectedProduct,
    creatingFromProduct,
    newItemForm,
    selectProduct,
    handleCreateItem,
    handleCreateFromProduct,
  }
}
