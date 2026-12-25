/**
 * The Supplier Management page's "Import Products from CSV" dialog: refuses a
 * file past the server's cap before sending it (#554), uploads it and keeps
 * the result or the server's sentence for the dialog.
 *
 * Extracted from pages/suppliers.vue (#66).
 */
import { ref } from 'vue'
import type { Ref } from 'vue'
import type {
  ScrapingSupplier,
  useSupplierScraper,
} from '~/composables/useSupplierScraper'
import { useUploadLimits } from '~/composables/useUploadLimits'
import { tx } from '@/lib/translate'

type SupplierScraper = ReturnType<typeof useSupplierScraper>

export interface SupplierImportResult {
  imported: number
  updated: number
  errors: string[]
}

export function useSupplierCsvImport(options: {
  scraper: SupplierScraper
  selectedSupplier: Ref<ScrapingSupplier | null>
  showProductsDialog: Ref<boolean>
  /**
   * Reload the open Products dialog. It says a refused reload in the dialog
   * itself; this import used to reload through `fetchSupplierProducts`, which
   * set the page-wide `error` and hid the supplier list (#600).
   */
  reloadProductsDialog: (supplierId: number) => Promise<void>
}) {
  const { scraper, selectedSupplier, showProductsDialog, reloadProductsDialog } = options
  const { importCsv, fetchProductStats } = scraper
  const { checkUploadSize } = useUploadLimits()

  const showImportDialog = ref(false)
  const importing = ref(false)
  const importResult = ref<SupplierImportResult | null>(null)
  const importError = ref<string | null>(null)

  const openImportDialog = (supplier: ScrapingSupplier) => {
    selectedSupplier.value = supplier
    importResult.value = null
    importError.value = null
    showImportDialog.value = true
  }

  const handleImportCsv = async (event: Event) => {
    const target = event.target as HTMLInputElement
    const file = target.files?.[0]
    if (!file || !selectedSupplier.value?.id) return

    importing.value = true
    importResult.value = null
    importError.value = null

    try {
      // Past the server's cap the upload would only come back as a 413 (#554).
      const refusal = await checkUploadSize(file, 'supplier_import')
      if (refusal) {
        importError.value = refusal
        return
      }
      const result = await importCsv(selectedSupplier.value.id, file)
      if (result) {
        importResult.value = result
        await fetchProductStats()
        if (showProductsDialog.value) {
          await reloadProductsDialog(selectedSupplier.value.id)
        }
      }
    } catch (err) {
      // Shown in the dialog: a refused file (413 too large / too many rows,
      // 400 not a CSV) is the server's own sentence.
      importError.value = err instanceof Error ? err.message : tx('Failed to import CSV')
    } finally {
      importing.value = false
      // Reset file input
      if (target) target.value = ''
    }
  }

  return {
    showImportDialog,
    importing,
    importResult,
    importError,
    openImportDialog,
    handleImportCsv,
  }
}
