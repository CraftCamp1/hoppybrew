/**
 * State and actions of the Supplier Management page (pages/suppliers.vue):
 * the supplier list and its totals, the table/cards view, the add, edit,
 * delete and products dialogs, scraping and matching. The scraper
 * configuration and the CSV import have composables of their own
 * (useSupplierConfigDialog, useSupplierCsvImport) that share this page's
 * supplier list and selected supplier.
 *
 * Every dialog's state lives here, on the page, so nothing is lost when a
 * dialog unmounts. Extracted from pages/suppliers.vue (#66).
 */
import { computed, onMounted, ref } from 'vue'
import type { ScrapingSupplier, SupplierDeleteImpact, SupplierProduct } from '~/composables/useSupplierScraper'
import { useSupplierScraper } from '~/composables/useSupplierScraper'
import { useSupplierProducts } from '~/composables/useSupplierProducts'
import { useSupplierConfigDialog } from '~/composables/useSupplierConfigDialog'
import { useSupplierCsvImport } from '~/composables/useSupplierCsvImport'
import { emptySupplierForm, matchAllSummary, supplierCurrencyOptions } from '~/composables/supplierPage'
import { useHomeCountry } from '~/composables/useHomeCountry'
import { useCurrency } from '~/composables/useCurrency'
import { useViewMode } from '~/composables/useViewMode'
import { tx } from '@/lib/translate'

interface SuppliersPageToast {
  success: (message: string) => void
  error: (message: string) => void
}

const errorMessage = (e: unknown) => (e as { message?: string } | null)?.message

export function useSuppliersPage() {
  const scraper = useSupplierScraper()
  const {
    suppliers,
    fetchSuppliers,
    createSupplier,
    updateSupplier,
    deleteSupplier,
    getSupplierDeleteImpact,
    fetchProductStats,
    fetchScraperLogs,
    triggerScrape,
    matchAllProducts,
  } = scraper
  const { listProductsOfSupplier } = useSupplierProducts()
  const { home, loadHome } = useHomeCountry()
  const toast = (useNuxtApp() as unknown as { $toast?: SuppliersPageToast }).$toast

  // UI State
  const showAddDialog = ref(false)
  const showEditDialog = ref(false)
  const showDeleteDialog = ref(false)
  // What the open Delete dialog's supplier would take with it (#681); null
  // while it is counted or when the count could not be read.
  const deleteImpact = ref<SupplierDeleteImpact | null>(null)
  const deleteImpactLoading = ref(false)
  const deactivating = ref(false)
  const showProductsDialog = ref(false)
  const productsError = ref<string | null>(null)
  const selectedSupplier = ref<ScrapingSupplier | null>(null)
  // Table ⇄ cards view (recipes-page pattern).
  const viewMode = useViewMode<'table' | 'cards'>('suppliers', 'table', ['table', 'cards'])
  const scraping = ref(false)
  const matching = ref(false)

  const config = useSupplierConfigDialog({ scraper, selectedSupplier })

  // New supplier form
  const newSupplier = ref(emptySupplierForm())

  // Load data on mount. The product totals come from the backend rather than
  // from the rows on screen (#367), so they need their own fetch.
  onMounted(async () => {
    await Promise.all([fetchSuppliers(), fetchProductStats(), loadHome()])
  })

  // Actions
  const openAddDialog = () => {
    newSupplier.value = emptySupplierForm(home.value ?? undefined)
    showAddDialog.value = true
  }

  const openEditDialog = (supplier: ScrapingSupplier) => {
    selectedSupplier.value = { ...supplier }
    showEditDialog.value = true
  }

  /**
   * Open Delete and count what the delete would take (#681), so the dialog
   * can name the price history before anything is lost. A count that cannot
   * be read leaves the plain dialog; the server still refuses a delete that
   * would lose price history unasked.
   */
  const openDeleteDialog = async (supplier: ScrapingSupplier) => {
    selectedSupplier.value = supplier
    deleteImpact.value = null
    showDeleteDialog.value = true
    if (supplier.id == null) return
    deleteImpactLoading.value = true
    try {
      const impact = await getSupplierDeleteImpact(supplier.id)
      if (selectedSupplier.value?.id === supplier.id) deleteImpact.value = impact
    } catch (e: unknown) {
      console.error('Error counting what a supplier delete takes:', e)
    } finally {
      deleteImpactLoading.value = false
    }
  }

  /**
   * The Products dialog's rows and recent scrapes. A refused product list is
   * said in the dialog (`productsError`), not through the page-wide `error`
   * that replaces the supplier list (#591).
   */
  const loadDialogProducts = async (supplierId: number) => {
    productsError.value = null
    try {
      scraper.products.value = await listProductsOfSupplier<SupplierProduct>(supplierId)
    } catch (e: unknown) {
      scraper.products.value = []
      productsError.value = errorMessage(e) || tx('Failed to load the products')
    }
    await fetchScraperLogs(supplierId)
  }

  // A CSV import reloads the open Products dialog the same way, so a refused
  // reload is said in the dialog too (#600: it hid the supplier list).
  const csvImport = useSupplierCsvImport({
    scraper,
    selectedSupplier,
    showProductsDialog,
    reloadProductsDialog: loadDialogProducts,
  })

  // Opened from a supplier's row or card menu (#591: nothing opened it).
  const openProductsDialog = async (supplier: ScrapingSupplier) => {
    if (supplier.id == null) return
    selectedSupplier.value = supplier
    scraper.products.value = []
    scraper.scraperLogs.value = []
    showProductsDialog.value = true
    await loadDialogProducts(supplier.id)
  }

  // A refused add, edit or delete is a toast with the server's sentence; Add
  // and Edit stay open with what was typed, and the supplier list stays
  // (#600: it was replaced by the page-wide alert).
  const handleAddSupplier = async () => {
    try {
      await createSupplier(newSupplier.value)
      showAddDialog.value = false
    } catch (e: unknown) {
      toast?.error(errorMessage(e) || tx('Failed to add the supplier'))
    }
  }

  const handleUpdateSupplier = async () => {
    if (!selectedSupplier.value?.id) return
    try {
      await updateSupplier(selectedSupplier.value.id, selectedSupplier.value)
      showEditDialog.value = false
    } catch (e: unknown) {
      toast?.error(errorMessage(e) || tx('Failed to save the supplier'))
    }
  }

  // The price history goes too only when the dialog named it (#681).
  const handleDeleteSupplier = async () => {
    if (!selectedSupplier.value?.id) return
    const impact = deleteImpact.value
    const deletePriceHistory =
      impact?.supplier_id === selectedSupplier.value.id && impact.price_records > 0
    try {
      await deleteSupplier(selectedSupplier.value.id, { deletePriceHistory })
    } catch (e: unknown) {
      toast?.error(errorMessage(e) || tx('Failed to delete the supplier'))
      return
    }
    showDeleteDialog.value = false
    // Deleting a supplier takes its products with it.
    await fetchProductStats()
  }

  /**
   * Deactivate instead of deleting (#681): the supplier is no longer scraped,
   * and its products and price history are kept. A refusal is a toast and the
   * dialog stays.
   */
  const handleDeactivateSupplier = async () => {
    const supplier = selectedSupplier.value
    if (!supplier?.id) return
    deactivating.value = true
    try {
      await updateSupplier(supplier.id, { is_active: false })
    } catch (e: unknown) {
      toast?.error(errorMessage(e) || tx('Failed to deactivate the supplier'))
      return
    } finally {
      deactivating.value = false
    }
    showDeleteDialog.value = false
    toast?.success(
      tx('{0} is deactivated: it is no longer scraped, and its products and price history are kept.', [supplier.name]))
  }

  // A refused scrape is a toast with the server's sentence; the supplier list
  // stays (#591: it was replaced by the page-wide alert).
  const handleScrape = async (supplier: ScrapingSupplier, full = false) => {
    scraping.value = true
    try {
      const started = await triggerScrape(supplier.id!, { fullScrape: full })
      toast?.success(started?.message || tx('Scraping started for {0}', [supplier.name]))
      await fetchProductStats()
      // Refresh products
      if (showProductsDialog.value) {
        await loadDialogProducts(supplier.id!)
      }
    } catch (e: unknown) {
      toast?.error(errorMessage(e) || tx('Failed to start scraping'))
    } finally {
      scraping.value = false
    }
  }

  // Match All asks for its threshold first (#607): the button opens the
  // dialog, and the dialog's confirm runs it.
  const showMatchAllDialog = ref(false)
  const matchAllSupplier = ref<ScrapingSupplier | null>(null)
  const handleMatchAll = (supplier: ScrapingSupplier) => {
    if (supplier.id == null) return
    matchAllSupplier.value = supplier
    showMatchAllDialog.value = true
  }

  // Match All says what it did, or why it was refused, in a toast; the
  // supplier list stays (#600: a refusal replaced it with the page-wide alert).
  const runMatchAll = async (threshold: number) => {
    const supplier = matchAllSupplier.value
    if (supplier?.id == null) return
    matching.value = true
    try {
      toast?.success(matchAllSummary(await matchAllProducts(supplier.id, threshold)))
    } catch (e: unknown) {
      toast?.error(errorMessage(e) || tx('Failed to match the products'))
      return
    } finally {
      matching.value = false
    }
    await fetchProductStats()
    if (showProductsDialog.value) await loadDialogProducts(supplier.id)
  }

  // Currency options come from the single source of truth (useCurrency).
  const { supportedCurrencies } = useCurrency()
  const currencyOptions = computed(() => supplierCurrencyOptions(supportedCurrencies))

  return {
    suppliers,
    home,
    createSupplier,
    products: scraper.products,
    scraperLogs: scraper.scraperLogs,
    loading: scraper.loading,
    error: scraper.error,
    stats: scraper.stats,
    showAddDialog,
    showEditDialog,
    showDeleteDialog,
    deleteImpact,
    deleteImpactLoading,
    deactivating,
    showProductsDialog,
    productsError,
    selectedSupplier,
    viewMode,
    scraping,
    matching,
    showMatchAllDialog,
    matchAllSupplier,
    newSupplier,
    currencyOptions,
    ...config,
    ...csvImport,
    openAddDialog,
    openEditDialog,
    openDeleteDialog,
    openProductsDialog,
    handleAddSupplier,
    handleUpdateSupplier,
    handleDeleteSupplier,
    handleDeactivateSupplier,
    handleScrape,
    handleMatchAll,
    runMatchAll,
  }
}
