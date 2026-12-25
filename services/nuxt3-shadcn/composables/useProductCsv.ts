/**
 * The Product Catalog's CSV export (all filtered products -- every page --
 * or the selected ones) and the CSV import dialog.
 *
 * Extracted from pages/products/index.vue (#66). The import goes through
 * useSupplierScraper's `importCsv`, passed in so the page's one instance of
 * that composable (and its product list) is the one refreshed.
 */
import { ref } from 'vue'
import { calendarDay } from '@/composables/calendarDay'
import { errorMessage } from '@/lib/errors'
import type { Ref } from 'vue'
import type { SupplierProduct } from '~/composables/useSupplierScraper'
import { downloadCsv, productsToCsv } from '@/composables/productCatalog'
import { useUploadLimits } from '@/composables/useUploadLimits'
import { tx } from '@/lib/translate'

// The brewer's day, not the UTC one: in the evening west of Greenwich the
// UTC day is already tomorrow (#628).
const today = () => calendarDay(new Date())

export function useProductCsvExport(options: {
  filteredProducts: Ref<SupplierProduct[]>
  selectedProducts: Ref<Set<number>>
  supplierName: (supplierId: number) => string
  /**
   * Every product under the filters, not only the page on screen (#705):
   * the catalogue is paged, so Export CSV fetches the rest first.
   */
  loadAll?: () => Promise<SupplierProduct[]>
  /** Says why the export failed (a refused request). */
  onError?: (message: string) => void
}) {
  const { filteredProducts, selectedProducts, supplierName, loadAll, onError } = options
  const exporting = ref(false)

  // CSV Export
  const exportToCsv = async () => {
    if (exporting.value) return
    exporting.value = true
    try {
      const products = loadAll ? await loadAll() : filteredProducts.value
      const csvContent = productsToCsv(products, supplierName)
      downloadCsv(csvContent, `product_catalog_${today()}.csv`)
    } catch (e) {
      onError?.(errorMessage(e, tx('Failed to export the products')))
    } finally {
      exporting.value = false
    }
  }

  // CSV Export Selected
  const exportSelectedToCsv = () => {
    if (selectedProducts.value.size === 0) return

    exporting.value = true
    try {
      const selectedProductsList = filteredProducts.value.filter(
        (p) => p.id && selectedProducts.value.has(p.id)
      )
      const csvContent = productsToCsv(selectedProductsList, supplierName)
      downloadCsv(csvContent, `product_catalog_selected_${today()}.csv`)
    } finally {
      exporting.value = false
    }
  }

  return { exporting, exportToCsv, exportSelectedToCsv }
}

export function useProductCsvImport(options: {
  importCsv: (supplierId: number, file: File) => Promise<unknown>
  reloadProducts: () => Promise<unknown>
}) {
  const { importCsv, reloadProducts } = options
  const { checkUploadSize } = useUploadLimits()

  const showImportDialog = ref(false)
  const importSupplierId = ref<number | null>(null)
  const importFile = ref<File | null>(null)
  const importing = ref(false)
  const importError = ref<string | null>(null)

  const handleImportClick = () => {
    // Show the import dialog
    showImportDialog.value = true
    importSupplierId.value = null
    importFile.value = null
    importError.value = null
  }

  const handleFileSelect = (event: Event) => {
    const target = event.target as HTMLInputElement
    const file = target.files?.[0]
    if (file) {
      importFile.value = file
    }
  }

  const handleImportConfirm = async () => {
    if (!importSupplierId.value) {
      importError.value = tx('Please select a supplier')
      return
    }
    if (!importFile.value) {
      importError.value = tx('Please select a CSV file')
      return
    }

    importing.value = true
    importError.value = null

    try {
      // Past the server's cap the upload would only come back as a 413 (#554).
      const refusal = await checkUploadSize(importFile.value, 'supplier_import')
      if (refusal) {
        importError.value = refusal
        return
      }
      await importCsv(importSupplierId.value, importFile.value)
      showImportDialog.value = false
      await reloadProducts()
    } catch (e) {
      importError.value = errorMessage(e, tx('Failed to import products'))
    } finally {
      importing.value = false
    }
  }

  const closeImportDialog = () => {
    showImportDialog.value = false
    importFile.value = null
    importSupplierId.value = null
    importError.value = null
  }

  return {
    showImportDialog,
    importSupplierId,
    importFile,
    importing,
    importError,
    handleImportClick,
    handleFileSelect,
    handleImportConfirm,
    closeImportDialog,
  }
}
