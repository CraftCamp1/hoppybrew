/**
 * The beer-style CSV import dialog (#66): the chosen file, parsing it, the
 * bulk-import request and the error the dialog shows.
 *
 * Extracted from pages/beer-styles/index.vue.
 */
import { ref } from 'vue'
import { errorMessage } from '@/lib/errors'
import { onRefused, uploadRefusalMessage } from '@/composables/useApi'
import { useBeerStyles } from '@/composables/useBeerStyles'
import { useToast } from '@/composables/useToast'
import { requestSizeRefusal, useUploadLimits } from '@/composables/useUploadLimits'
import { beerStyleImportRequests, parseBeerStylesCsv } from '@/composables/beerStyleList'
import { tx } from '@/lib/translate'
import { plural } from '@/lib/plural'

/** `onImported` runs after a successful import (the page reloads its styles). */
export function useBeerStyleImport(onImported: () => Promise<void>) {
  const { bulkImportStyles } = useBeerStyles()
  const toast = useToast()
  const { checkUploadSize, fetchUploadLimits } = useUploadLimits()

  const showImportDialog = ref(false)
  const importFile = ref<File | null>(null)
  const importing = ref(false)
  const importError = ref<string | null>(null)

  const handleImportClick = () => {
    showImportDialog.value = true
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
    if (!importFile.value) {
      importError.value = tx('Please select a CSV file')
      return
    }

    importing.value = true
    importError.value = null

    try {
      // Past the server's cap the import would only come back as a 413
      // (#554). The file is checked before it is read; the JSON sent for it
      // is larger still (every row repeats the column names), so each
      // request is checked too, all of them before the first is sent.
      const refusal = await checkUploadSize(importFile.value, 'bulk_import_json')
      if (refusal) throw new Error(refusal)
      const text = await importFile.value.text()
      const styles = parseBeerStylesCsv(text)

      // One bulk import per guideline source in the file (#550), so a
      // re-imported export updates the styles it came from instead of adding
      // copies under "CSV Import". A 422's `detail` is a list of field
      // errors, which `new Error(detail)` printed as "[object Object]";
      // errorMessageFrom reads both shapes (#528, as #521 did for Brewfather).
      // uploadRefusalMessage reads it through that, and words a 413 with no
      // sentence of its own (a reverse proxy's page) as the file being too
      // large instead of "Import failed" (#554).
      const requests = beerStyleImportRequests(styles)
      const limit = (await fetchUploadLimits())?.bulk_import_json
      for (const request of requests) {
        const tooLarge = requestSizeRefusal(request, limit)
        if (tooLarge) throw new Error(tooLarge)
      }
      let done = 0
      for (const request of requests) {
        await bulkImportStyles(request).catch(
          onRefused(async (refused) => {
            const reason = uploadRefusalMessage(refused.status, refused.body, tx('Import failed'))
            if (done === 0) throw new Error(reason)
            // The sources before this one are saved: show them, and say so.
            await onImported()
            const names = (list: typeof requests) => list.map((r) => r.source_name).join(', ')
            throw new Error(
              tx('{0}. Imported: {1}. Not imported: {2}.', [
                reason.replace(/\.$/, ''), names(requests.slice(0, done)), names(requests.slice(done)),
              ])
            )
          })
        )
        done++
      }

      showImportDialog.value = false
      await onImported()
      toast.success(tx('Imported {0}.', [plural(styles.length, 'style')]))
    } catch (e) {
      importError.value = errorMessage(e, tx('Failed to import styles'))
    } finally {
      importing.value = false
    }
  }

  const closeImportDialog = () => {
    showImportDialog.value = false
    importFile.value = null
    importError.value = null
  }

  return {
    showImportDialog,
    importFile,
    importing,
    importError,
    handleImportClick,
    handleFileSelect,
    handleImportConfirm,
    closeImportDialog,
  }
}
