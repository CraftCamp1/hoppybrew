/**
 * Supplier products: the catalogue rows, their price history, and matching
 * them to the library.
 *
 * Internal to `composables/useSupplierScraper`, which is the public face of
 * these modules and holds their types. This folder is not auto-imported by
 * Nuxt (only the top level of `composables/` is).
 */

import { fromServer } from '@/lib/translateServer'
import type { Ref } from 'vue'
import { requestApiJson, sendApiRequest } from '../useApi'
import type { MatchAllResult, MatchResult, SupplierProduct } from '../useSupplierScraper'
import { tx } from '@/lib/translate'

export interface SupplierProductRequestsContext {
  buildUrl: (path: string) => string
  products: Ref<SupplierProduct[]>
  loading: Ref<boolean>
  error: Ref<string | null>
  /** Keeps the backend's product totals from an unfiltered list answer. */
  rememberProductTotals: (data: unknown) => void
}

export function supplierProductRequests({
  buildUrl,
  products,
  loading,
  error,
  rememberProductTotals,
}: SupplierProductRequestsContext) {
  // =============================================================================
  // Product Management
  // =============================================================================
  
  const fetchProducts = async (filters?: {
    supplier_id?: number
    category?: string
    match_status?: string
    in_stock?: boolean
    needs_review?: boolean
    limit?: number
  }): Promise<SupplierProduct[]> => {
    loading.value = true
    error.value = null
    try {
      const params = new URLSearchParams()
      if (filters?.supplier_id) params.set('supplier_id', filters.supplier_id.toString())
      if (filters?.category) params.set('category', filters.category)
      if (filters?.match_status) params.set('match_status', filters.match_status)
      if (filters?.in_stock !== undefined) params.set('in_stock', filters.in_stock.toString())
      if (filters?.needs_review !== undefined) params.set('needs_review', filters.needs_review.toString())
      if (filters?.limit) params.set('limit', filters.limit.toString())
      
      const url = buildUrl(`/api/supplier-products?${params.toString()}`)
      const response = await fetch(url)
      if (!response.ok) throw new Error(tx('Failed to fetch products'))
      const data = await response.json()
      products.value = data.products || []
      // Unfiltered list: its `total` is the real catalogue size, so keep the
      // tiles in step. A filtered one counts only the filtered set.
      if (!filters || !Object.keys(filters).length) rememberProductTotals(data)
      return products.value
    } catch (err) {
      error.value = (err as Error).message
      console.error('Error fetching products:', err)
      return []
    } finally {
      loading.value = false
    }
  }
  
  const fetchUnmatchedProducts = async (supplierId: number): Promise<SupplierProduct[]> => {
    try {
      const response = await fetch(buildUrl(`/api/suppliers/${supplierId}/products/unmatched`))
      if (!response.ok) throw new Error(tx('Failed to fetch unmatched products'))
      return await response.json()
    } catch (err) {
      console.error('Error fetching unmatched products:', err)
      return []
    }
  }

  const getProduct = async (productId: number): Promise<SupplierProduct | null> => {
    loading.value = true
    error.value = null
    try {
      const response = await fetch(buildUrl(`/api/supplier-products/${productId}`))
      if (!response.ok) {
        if (response.status === 404) return null
        throw new Error(tx('Failed to fetch product'))
      }
      return await response.json()
    } catch (err) {
      error.value = (err as Error).message
      console.error('Error fetching product:', err)
      return null
    } finally {
      loading.value = false
    }
  }

  const createProduct = async (product: Omit<SupplierProduct, 'id' | 'created_at' | 'updated_at' | 'manually_reviewed'>): Promise<SupplierProduct | null> => {
    loading.value = true
    error.value = null
    try {
      const response = await fetch(buildUrl('/api/supplier-products'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(product),
      })
      if (!response.ok) {
        const errorData = await response.json()
        throw new Error(fromServer(errorData.detail || '') || tx('Failed to create product'))
      }
      const created = await response.json()
      products.value.push(created)
      return created
    } catch (err) {
      error.value = (err as Error).message
      console.error('Error creating product:', err)
      return null
    } finally {
      loading.value = false
    }
  }

  /**
   * Change some of a product's fields; resolves the saved product, which
   * replaces it in `products`.
   *
   * Rejects a refusal with an `ApiError` carrying the server's sentence and
   * touches no shared state (#600). It set the shared `loading` -- the edit
   * page swapped its form for a spinner while it saved -- and on a refusal
   * the shared `error`, and resolved null.
   */
  const updateProduct = async (productId: number, updates: Partial<SupplierProduct>): Promise<SupplierProduct> => {
    const updated = await requestApiJson<SupplierProduct>(buildUrl(`/api/supplier-products/${productId}`), {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(updates),
    })
    const index = products.value.findIndex(p => p.id === productId)
    if (index !== -1) products.value[index] = updated
    return updated
  }

  /**
   * Re-read the product's page at the supplier (an outside fetch) and fill in
   * what is missing; resolves the saved product, which replaces it in
   * `products`. Only on the brewer's request -- the product page's Refresh
   * details button -- never on a plain view (#681).
   *
   * Rejects a refusal with an `ApiError` carrying the server's sentence (no
   * network, a page that answers with an error), so the page can say why.
   */
  const refreshProductDetails = async (productId: number): Promise<SupplierProduct> => {
    const updated = await requestApiJson<SupplierProduct>(
      buildUrl(`/api/supplier-products/${productId}/refresh-details`),
      { method: 'POST', headers: { Accept: 'application/json' } },
    )
    const index = products.value.findIndex(p => p.id === productId)
    if (index !== -1) products.value[index] = updated
    return updated
  }

  /**
   * Delete a product; it leaves `products` once the server has deleted it.
   * Rejects a refusal with an `ApiError` and touches no shared state (#600):
   * it blanked the catalog while it ran, swapped it for an alert when it was
   * refused, and resolved false.
   */
  const deleteProduct = async (productId: number): Promise<void> => {
    await sendApiRequest(buildUrl(`/api/supplier-products/${productId}`), { method: 'DELETE' })
    products.value = products.value.filter(p => p.id !== productId)
  }

  const fetchProductPriceHistory = async (productId: number): Promise<Array<{ price: number; currency: string; recorded_at: string }> | null> => {
    try {
      const response = await fetch(buildUrl(`/api/supplier-products/${productId}/price-history`))
      if (!response.ok) {
        if (response.status === 404) return []
        throw new Error(tx('Failed to fetch price history'))
      }
      return await response.json()
    } catch (err) {
      console.error('Error fetching price history:', err)
      return []
    }
  }
  
  // =============================================================================
  // Product Matching
  // =============================================================================
  
  const findMatches = async (supplierId: number, productId: number): Promise<MatchResult | null> => {
    try {
      const response = await fetch(buildUrl(`/api/suppliers/${supplierId}/products/${productId}/match`), {
        method: 'POST',
      })
      if (!response.ok) throw new Error(tx('Failed to find matches'))
      return await response.json()
    } catch (err) {
      console.error('Error finding matches:', err)
      return null
    }
  }
  
  const linkProduct = async (
    supplierId: number, 
    productId: number, 
    itemType: 'fermentable' | 'hop' | 'yeast' | 'misc',
    itemId: number,
    manuallyReviewed = true
  ): Promise<SupplierProduct | null> => {
    loading.value = true
    error.value = null
    try {
      const response = await fetch(buildUrl(`/api/suppliers/${supplierId}/products/${productId}/link`), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          item_type: itemType,
          item_id: itemId,
          manually_reviewed: manuallyReviewed,
        }),
      })
      if (!response.ok) throw new Error(tx('Failed to link product'))
      const updated = await response.json()
      // Update local state
      const index = products.value.findIndex(p => p.id === productId)
      if (index !== -1) products.value[index] = updated
      return updated
    } catch (err) {
      error.value = (err as Error).message
      console.error('Error linking product:', err)
      return null
    } finally {
      loading.value = false
    }
  }
  
  /**
   * Match a supplier's unmatched products against the library. Resolves what
   * it did (`MatchAllResult`). `autoLinkThreshold` (0-100) is the confidence
   * from which a match is linked without review, sent as the route's
   * `auto_link_threshold` query parameter (#607); left out, the route's 90.
   *
   * Rejects a refusal with an `ApiError` and touches no shared state (#600):
   * it set the page-wide `error`, which hid the supplier list behind an alert,
   * and resolved a made-up `{ errors: 1 }` that nothing read.
   */
  const matchAllProducts = async (supplierId: number, autoLinkThreshold?: number): Promise<MatchAllResult> =>
    await requestApiJson<MatchAllResult>(
      buildUrl(
        `/api/suppliers/${supplierId}/match-all` +
          (autoLinkThreshold === undefined ? '' : `?auto_link_threshold=${autoLinkThreshold}`),
      ),
      { method: 'POST' },
    )

  return {
    fetchProducts,
    fetchUnmatchedProducts,
    getProduct,
    createProduct,
    updateProduct,
    refreshProductDetails,
    deleteProduct,
    fetchProductPriceHistory,
    findMatches,
    linkProduct,
    matchAllProducts,
  }
}
