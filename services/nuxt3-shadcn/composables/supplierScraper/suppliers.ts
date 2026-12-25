/**
 * Suppliers: their CRUD, their scraper configuration, scrapes and CSV imports.
 *
 * Internal to `composables/useSupplierScraper`, which is the public face of
 * these modules and holds their types. This folder is not auto-imported by
 * Nuxt (only the top level of `composables/` is).
 */

import { fromServer } from '@/lib/translateServer'
import type { Ref } from 'vue'
import { pickWriteFields } from '../writePayload'
import { readErrorBody, requestApiJson, sendApiRequest, uploadRefusalMessage } from '../useApi'
import type { ScraperConfiguration, ScraperLog, ScrapingSupplier, SupplierDeleteImpact } from '../useSupplierScraper'
import { tx } from '@/lib/translate'

export interface SupplierRequestsContext {
  buildUrl: (path: string) => string
  suppliers: Ref<ScrapingSupplier[]>
  selectedSupplier: Ref<ScrapingSupplier | null>
  scraperLogs: Ref<ScraperLog[]>
  loading: Ref<boolean>
  error: Ref<string | null>
}

export function supplierRequests({
  buildUrl,
  suppliers,
  selectedSupplier,
  scraperLogs,
  loading,
  error,
}: SupplierRequestsContext) {
  // =============================================================================
  // Supplier CRUD
  // =============================================================================
  
  const fetchSuppliers = async (activeOnly = false): Promise<ScrapingSupplier[]> => {
    loading.value = true
    error.value = null
    try {
      const url = activeOnly 
        ? buildUrl('/api/suppliers?is_active=true')
        : buildUrl('/api/suppliers')
      const response = await fetch(url)
      if (!response.ok) throw new Error(tx('Failed to fetch suppliers'))
      const data = await response.json()
      suppliers.value = data.suppliers || []
      return suppliers.value
    } catch (err) {
      error.value = (err as Error).message
      console.error('Error fetching suppliers:', err)
      return []
    } finally {
      loading.value = false
    }
  }
  
  const getSupplier = async (id: number): Promise<ScrapingSupplier | null> => {
    loading.value = true
    error.value = null
    try {
      const response = await fetch(buildUrl(`/api/suppliers/${id}`))
      if (!response.ok) throw new Error(tx('Failed to fetch supplier'))
      const supplier = await response.json()
      selectedSupplier.value = supplier
      return supplier
    } catch (err) {
      error.value = (err as Error).message
      console.error('Error fetching supplier:', err)
      return null
    } finally {
      loading.value = false
    }
  }
  
  // Supplier writes (#600). Each rejects with an `ApiError` carrying the
  // server's sentence, and none touches the shared `loading` / `error`: they
  // set the page-wide `error`, and Supplier Management swapped its whole
  // supplier list for that alert. The caller says a refusal where the brewer
  // is looking.

  /** Add a supplier; resolves the saved row, which joins `suppliers`. */
  const createSupplier = async (supplier: Omit<ScrapingSupplier, 'id' | 'created_at' | 'updated_at'>): Promise<ScrapingSupplier> => {
    const created = await requestApiJson<ScrapingSupplier>(buildUrl('/api/suppliers'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(supplier),
    })
    suppliers.value.push(created)
    return created
  }

  /** Change a supplier; resolves the saved row, which replaces it in `suppliers`. */
  const updateSupplier = async (id: number, updates: Partial<ScrapingSupplier>): Promise<ScrapingSupplier> => {
    const updated = await requestApiJson<ScrapingSupplier>(buildUrl(`/api/suppliers/${id}`), {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      // The edit dialog holds the fetched row (id, timestamps): send only
      // what the update takes, or it is a 422 (#430).
      body: JSON.stringify(pickWriteFields(updates, 'ScrapingSupplierUpdate')),
    })
    const index = suppliers.value.findIndex(s => s.id === id)
    if (index !== -1) suppliers.value[index] = updated
    if (selectedSupplier.value?.id === id) selectedSupplier.value = updated
    return updated
  }

  /**
   * Delete a supplier; it leaves `suppliers` once the server has deleted it.
   *
   * A supplier whose products have price history is a 409 unless
   * `deletePriceHistory` says to take that too (#681): pass it only after a
   * confirmation that named the counts (`getSupplierDeleteImpact`).
   */
  const deleteSupplier = async (
    id: number,
    { deletePriceHistory = false }: { deletePriceHistory?: boolean } = {},
  ): Promise<void> => {
    const url = deletePriceHistory
      ? buildUrl(`/api/suppliers/${id}?delete_price_history=true`)
      : buildUrl(`/api/suppliers/${id}`)
    await sendApiRequest(url, { method: 'DELETE' })
    suppliers.value = suppliers.value.filter(s => s.id !== id)
    if (selectedSupplier.value?.id === id) selectedSupplier.value = null
  }

  /** What deleting the supplier would take with it (#681). Reads only. */
  const getSupplierDeleteImpact = async (id: number): Promise<SupplierDeleteImpact> =>
    await requestApiJson<SupplierDeleteImpact>(buildUrl(`/api/suppliers/${id}/delete-impact`))
  
  // =============================================================================
  // Scraper Configuration
  // =============================================================================
  
  const getScraperConfig = async (supplierId: number): Promise<ScraperConfiguration | null> => {
    try {
      const response = await fetch(buildUrl(`/api/suppliers/${supplierId}/scraper-config`))
      if (response.status === 404) return null
      if (!response.ok) throw new Error(tx('Failed to fetch scraper config'))
      return await response.json()
    } catch (err) {
      console.error('Error fetching scraper config:', err)
      return null
    }
  }
  
  const createScraperConfig = async (supplierId: number, config: Omit<ScraperConfiguration, 'id' | 'supplier_id' | 'created_at' | 'updated_at'>): Promise<ScraperConfiguration | null> => {
    loading.value = true
    error.value = null
    try {
      const response = await fetch(buildUrl(`/api/suppliers/${supplierId}/scraper-config`), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        // ScraperConfigCreate requires supplier_id in the body as well as the
        // path; without it every create was a 422.
        body: JSON.stringify({ ...config, supplier_id: supplierId }),
      })
      if (!response.ok) {
        const errorData = await response.json()
        throw new Error(fromServer(errorData.detail || '') || tx('Failed to create scraper config'))
      }
      return await response.json()
    } catch (err) {
      error.value = (err as Error).message
      console.error('Error creating scraper config:', err)
      return null
    } finally {
      loading.value = false
    }
  }

  const saveScraperConfig = async (supplierId: number, config: Partial<ScraperConfiguration>): Promise<ScraperConfiguration | null> => {
    loading.value = true
    error.value = null
    try {
      const response = await fetch(buildUrl(`/api/suppliers/${supplierId}/scraper-config`), {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        // The dialog holds the fetched config (id, supplier_id, timestamps):
        // send only what the update takes, or it is a 422 (#430).
        body: JSON.stringify(pickWriteFields(config, 'ScraperConfigUpdate')),
      })
      if (!response.ok) throw new Error(tx('Failed to save scraper config'))
      return await response.json()
    } catch (err) {
      error.value = (err as Error).message
      console.error('Error saving scraper config:', err)
      return null
    } finally {
      loading.value = false
    }
  }
  
  // =============================================================================
  // Scraping Operations
  // =============================================================================
  
  /**
   * Start a scrape. Resolves the server's answer ("Scraping started for
   * Example Shop").
   *
   * Rejects with an `ApiError` carrying the server's sentence when the scrape
   * is refused ("No active scraper configuration found ..."), and touches no
   * shared state: it used to set the page-wide `error`, and the Supplier
   * Management page swapped its whole supplier list for that alert (#591).
   * The caller says it where the brewer is looking.
   */
  //
  // A full scrape reads the shop's whole catalogue (#690): no page cap, so
  // the server may also mark products the shop no longer lists. It used to
  // stop at 10 pages. A quick scrape reads one page and marks nothing.
  const triggerScrape = async (
    supplierId: number,
    options?: { fullScrape?: boolean; maxPages?: number | null; fetchDetails?: boolean; categories?: string[] }
  ): Promise<{ message: string; log_id?: number | null }> => {
    const fullScrape = options?.fullScrape ?? false
    const maxPages = options?.maxPages !== undefined ? options.maxPages : (fullScrape ? null : 1)
    const fetchDetails = options?.fetchDetails ?? false
    return await requestApiJson<{ message: string; log_id?: number | null }>(
      buildUrl(`/api/suppliers/${supplierId}/scrape`),
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          max_pages: maxPages,
          categories: options?.categories,
          fetch_details: fetchDetails,
        }),
      }
    )
  }
  
  const fetchScraperLogs = async (supplierId: number, limit = 10): Promise<ScraperLog[]> => {
    try {
      const response = await fetch(buildUrl(`/api/suppliers/${supplierId}/logs?limit=${limit}`))
      if (!response.ok) throw new Error(tx('Failed to fetch logs'))
      const logs = await response.json()
      scraperLogs.value = logs
      return logs
    } catch (err) {
      console.error('Error fetching scraper logs:', err)
      return []
    }
  }

  /**
   * Upload a product CSV for a supplier.
   *
   * Rejects with an `Error` carrying the server's sentence when the import is
   * refused -- a 413 says the file is too large or has too many rows -- so
   * each import dialog shows it where the brewer is looking. It does not set
   * the page-wide `error`, which would swap the whole page for an alert.
   */
  const importCsv = async (supplierId: number, file: File): Promise<{ imported: number; updated: number; errors: string[] }> => {
    loading.value = true
    try {
      const formData = new FormData()
      formData.append('file', file)

      const response = await fetch(buildUrl(`/api/suppliers/${supplierId}/import-csv`), {
        method: 'POST',
        body: formData,
      })
      if (!response.ok) {
        throw new Error(
          uploadRefusalMessage(
            response.status,
            await readErrorBody(response),
            tx('Failed to import CSV')
          )
        )
      }
      const result = await response.json()
      // Refresh suppliers list
      await fetchSuppliers()
      return result
    } catch (err) {
      console.error('Error importing CSV:', err)
      throw err
    } finally {
      loading.value = false
    }
  }

  return {
    fetchSuppliers,
    getSupplier,
    createSupplier,
    updateSupplier,
    deleteSupplier,
    getSupplierDeleteImpact,
    getScraperConfig,
    createScraperConfig,
    saveScraperConfig,
    triggerScrape,
    fetchScraperLogs,
    importCsv,
  }
}
