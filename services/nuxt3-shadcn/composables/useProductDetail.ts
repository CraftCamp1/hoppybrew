/**
 * State and actions of the product view page (pages/products/[id]/index.vue):
 * the product and its supplier, the Refresh details action, the price history,
 * the cross-supplier listings, the linked inventory, the alias editor
 * (useProductAliases), the Add to Shopping List dialog, and Edit / Delete /
 * Back.
 *
 * Everything lives on the page, so nothing is lost when a card or the dialog
 * unmounts. Extracted from pages/products/[id]/index.vue (#66).
 */
import { computed, onMounted, ref } from 'vue'
import { refusedAs } from '~/composables/useApi'
import { useInventoryLedger } from '~/composables/useInventoryLedger'
import type { StockItem, WantedItemPriority } from '~/composables/useInventoryLedger'
import { useSupplierProducts } from '~/composables/useSupplierProducts'
import type { SupplierProduct } from '~/composables/useSupplierScraper'
import { useSupplierScraper } from '~/composables/useSupplierScraper'
import {
  latestPriceChange,
  linkedInventorySummary,
  productNeedsDetailRefresh,
  type PriceRecord,
} from '~/composables/productDetail'
import { useProductAliases, type ProductDetailToast } from '~/composables/useProductAliases'
import { plural } from '~/lib/plural'
import { tx } from '@/lib/translate'

/** A backend-scored cross-supplier match (#36). */
export interface ProductComparisonMatch {
  id: number
  name: string
  supplier_id?: number
  manufacturer?: string | null
  category?: string | null
  price?: number | null
  currency?: string | null
  package_size?: string | null
  match_score: number
  match_reasons: string[]
}

const errorMessage = (e: unknown) => (e as { message?: string } | null)?.message

export function useProductDetail(productId: number) {
  const router = useRouter()
  const toast = (useNuxtApp() as unknown as { $toast?: ProductDetailToast }).$toast
  const { getProductComparisons, saveSupplierProduct, deleteSupplierProduct } = useSupplierProducts()

  const {
    suppliers,
    loading,
    error,
    fetchSuppliers,
    getProduct,
    refreshProductDetails,
    fetchProductPriceHistory,
  } = useSupplierScraper()

  const inventoryLedger = useInventoryLedger()

  // Data
  const product = ref<SupplierProduct | null>(null)
  const priceHistory = ref<PriceRecord[]>([])
  const addingToList = ref(false)
  const showAddDialog = ref(false)
  const shoppingListQuantity = ref(1)
  const shoppingListPriority = ref<WantedItemPriority>('normal')
  const shoppingListReason = ref('')

  const comparisonLoading = ref(false)
  const comparisonError = ref<string | null>(null)
  const backendMatches = ref<ProductComparisonMatch[]>([])

  // Inventory (ledger) info for this product
  const linkedStockItems = ref<StockItem[]>([])
  const inventoryLoading = ref(false)
  const inventoryError = ref<string | null>(null)
  const inventorySummary = computed(() => linkedInventorySummary(linkedStockItems.value))

  async function fetchLinkedInventory() {
    inventoryLoading.value = true
    inventoryError.value = null
    try {
      linkedStockItems.value = await inventoryLedger.fetchStockItems({ product_id: productId, limit: 50 })
    } catch (e: unknown) {
      inventoryError.value = errorMessage(e) || tx('Failed to load inventory')
      linkedStockItems.value = []
    } finally {
      inventoryLoading.value = false
    }
  }

  // Get supplier
  const supplier = computed(() => {
    if (!product.value) return null
    return suppliers.value.find((s) => s.id === product.value?.supplier_id)
  })

  // Saved without the page-wide `loading`/`error`, and a refusal rejects, so
  // the view stays put while an alias saves and a refused save puts the
  // aliases back (#591).
  const aliases = useProductAliases({
    product,
    updateProduct: (id, updates) => saveSupplierProduct<SupplierProduct>(id, updates),
    toast,
  })

  /** Add to List and Delete need the product: not before it has loaded (#591). */
  const canAct = computed(() => product.value?.id != null)
  const deleting = ref(false)

  // Refresh details (#681). Opening the page used to send it whenever a
  // detail was missing -- a write that fetches the supplier's page from
  // outside, on a plain view. Now the page only says details are missing
  // (the same rule as before: no image, description or package size, a
  // placeholder image, or a Czech description) and the brewer refreshes.
  const detailsNeedRefresh = computed(() =>
    product.value ? productNeedsDetailRefresh(product.value) : false)
  const refreshingDetails = ref(false)
  const refreshDetails = async () => {
    if (!canAct.value || refreshingDetails.value) return
    refreshingDetails.value = true
    try {
      product.value = await refreshProductDetails(productId)
      toast?.success(tx('Details refreshed from the supplier’s page'))
    } catch (e: unknown) {
      toast?.error(errorMessage(e) || tx('Failed to refresh the details'))
    } finally {
      refreshingDetails.value = false
    }
  }

  const similarProducts = computed(() =>
    // Already scored + filtered server-side; just shape for the template.
    backendMatches.value.map((m) => ({
      product: m,
      score: Math.round(m.match_score),
      reasons: m.match_reasons || [],
    }))
  )

  const getSupplierName = (supplierId?: number) => {
    if (!supplierId) return tx('Unknown')
    return suppliers.value.find((s) => s.id === supplierId)?.name || tx('Unknown')
  }

  async function fetchComparisonProducts() {
    if (!product.value?.id) return
    comparisonLoading.value = true
    comparisonError.value = null
    try {
      // Server-side matching (#36): no need to pull whole catalogs client-side.
      backendMatches.value = await getProductComparisons<ProductComparisonMatch>(product.value.id).catch(
        refusedAs(tx('Failed to load comparison products'))
      )
    } catch (e: unknown) {
      comparisonError.value = errorMessage(e) || tx('Failed to load comparison products')
      backendMatches.value = []
    } finally {
      comparisonLoading.value = false
    }
  }

  // Load data
  onMounted(async () => {
    await fetchSuppliers()
    const data = await getProduct(productId)
    if (data) {
      product.value = data
      // Fetch price history
      const history = await fetchProductPriceHistory(productId)
      if (history) {
        priceHistory.value = history
      }
      fetchComparisonProducts()
      fetchLinkedInventory()
    } else {
      router.push('/products')
    }
  })

  // Actions
  const handleEdit = () => {
    router.push(`/products/${productId}/edit`)
  }

  // Before the product has loaded there is nothing to name or delete: the
  // confirm asked about "undefined" and accepting sent the DELETE (#591). A
  // refused DELETE stays on the product and says why, instead of going back
  // to a catalog that still lists it.
  //
  // Price history goes with the product only when the confirm named it
  // (#681); the server refuses the delete otherwise.
  const handleDelete = async () => {
    if (!canAct.value || deleting.value) return
    const records = priceHistory.value.length
    const question = tx('Are you sure you want to delete "{0}"?', [product.value?.name])
    // The history list is the server's first 50 (its default page).
    const count = records >= 50 ? tx('50 or more records') : plural(records, 'record')
    if (!confirm(records > 0
      ? `${question} ${tx('Its price history ({0}) is deleted with it.', [count])}`
      : question)) return
    deleting.value = true
    try {
      await deleteSupplierProduct(productId, { deletePriceHistory: records > 0 })
      router.push('/products')
    } catch (e: unknown) {
      toast?.error(errorMessage(e) || tx('Failed to delete product'))
    } finally {
      deleting.value = false
    }
  }

  const handleBack = () => {
    router.push('/products')
  }

  // Add to shopping list
  const openAddToListDialog = () => {
    if (!canAct.value) return
    shoppingListQuantity.value = 1
    shoppingListPriority.value = 'normal'
    shoppingListReason.value = ''
    showAddDialog.value = true
  }

  const handleAddToShoppingList = async () => {
    if (!product.value) return
    addingToList.value = true
    try {
      await inventoryLedger.addProductToShoppingList(
        productId,
        shoppingListQuantity.value,
        shoppingListPriority.value,
        shoppingListReason.value || undefined
      )
      showAddDialog.value = false
      toast?.success(tx('Added {0} to shopping list', [product.value.name]))
    } catch (e: unknown) {
      toast?.error(errorMessage(e) || tx('Failed to add to shopping list'))
    } finally {
      addingToList.value = false
    }
  }

  // Calculate price change
  const priceChange = computed(() => latestPriceChange(priceHistory.value))

  return {
    loading,
    error,
    product,
    supplier,
    priceHistory,
    priceChange,
    linkedStockItems,
    inventoryLoading,
    inventoryError,
    inventorySummary,
    comparisonLoading,
    comparisonError,
    similarProducts,
    getSupplierName,
    ...aliases,
    showAddDialog,
    addingToList,
    shoppingListQuantity,
    shoppingListPriority,
    shoppingListReason,
    openAddToListDialog,
    handleAddToShoppingList,
    canAct,
    deleting,
    detailsNeedRefresh,
    refreshingDetails,
    refreshDetails,
    handleEdit,
    handleDelete,
    handleBack,
  }
}
