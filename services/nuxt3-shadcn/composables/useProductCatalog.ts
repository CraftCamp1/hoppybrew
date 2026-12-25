/**
 * The Product Catalog's data (#705): one page of products under the filters,
 * the filtered total, and the catalogue's counts for the cards.
 *
 * The server filters, sorts and pages. The page used to load the first 1,000
 * products through `useSupplierScraper().fetchProducts` and do the rest in the
 * browser; with ~8,000 products that left most of the catalogue out. A page
 * is now 50 products, so a phone gets a small answer and renders few rows.
 *
 * Answers that arrive out of order (typing in the search box) are dropped:
 * only the latest request's page is shown.
 */
import { ref } from 'vue'
import type { SupplierProduct } from '~/composables/useSupplierScraper'
import { useSupplierProducts } from '~/composables/useSupplierProducts'
import type { ProductCatalogStats } from '~/composables/useSupplierProducts'
import {
  productQueryParams,
  type ProductFilterQuery,
  type ProductListQuery,
  type ProductStatsQuery,
} from '~/composables/useProductFilters'
import { errorMessage } from '@/lib/errors'
import { tx } from '@/lib/translate'

/** Products per request when the CSV export gathers every page. */
export const PRODUCT_EXPORT_PAGE_SIZE = 1000

export function useProductCatalog() {
  const { listCatalogProducts, getProductStats } = useSupplierProducts()

  const products = ref<SupplierProduct[]>([])
  /** How many products the filters leave (all pages). */
  const total = ref(0)
  const loading = ref(false)
  /** True once a page has arrived: later loads keep the list on screen. */
  const loaded = ref(false)
  const error = ref<string | null>(null)
  const stats = ref<ProductCatalogStats | null>(null)

  let latest = 0
  async function load(query: ProductListQuery): Promise<void> {
    const request = ++latest
    loading.value = true
    error.value = null
    try {
      const data = await listCatalogProducts(productQueryParams(query))
      if (request !== latest) return
      products.value = data.products ?? []
      total.value = typeof data.total === 'number' ? data.total : products.value.length
      loaded.value = true
    } catch (e) {
      if (request !== latest) return
      error.value = errorMessage(e, tx('Failed to load products'))
    } finally {
      if (request === latest) loading.value = false
    }
  }

  let latestStats = 0
  /**
   * The counts: the cards' (the whole catalogue, or one supplier's), and our
   * category tree and tags (#711) under the other filters too.
   */
  async function loadStats(filters: ProductStatsQuery = {}): Promise<void> {
    const request = ++latestStats
    try {
      const data = await getProductStats(productQueryParams(filters))
      if (request === latestStats) stats.value = data
    } catch (e) {
      // The cards are a summary: the list still works without them.
      console.error('Error loading product counts:', e)
    }
  }

  /**
   * Every product under the filters, a thousand per request, for the CSV
   * export. Rejects when a request is refused.
   */
  async function loadAll(query: ProductFilterQuery): Promise<SupplierProduct[]> {
    const all: SupplierProduct[] = []
    for (let skip = 0; ; skip += PRODUCT_EXPORT_PAGE_SIZE) {
      const data = await listCatalogProducts(
        productQueryParams({ ...query, limit: PRODUCT_EXPORT_PAGE_SIZE, skip })
      )
      const page = data.products ?? []
      all.push(...page)
      if (page.length < PRODUCT_EXPORT_PAGE_SIZE || all.length >= (data.total ?? 0)) return all
    }
  }

  return { products, total, loading, loaded, error, stats, load, loadStats, loadAll }
}
