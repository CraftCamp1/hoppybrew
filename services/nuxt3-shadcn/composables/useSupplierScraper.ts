/**
 * Supplier Scraper composable
 * Manages supplier web scraping and product catalog integration
 * 
 * Features:
 * - Supplier CRUD operations
 * - Scraper configuration management
 * - Product import and matching
 * - Price tracking from suppliers
 */

// The requests live in `composables/supplierScraper/` (#66): suppliers and
// their scraper, products and matching, and the display helpers. This module
// holds the types and the shared state and puts the rest together, so callers
// and Nuxt's auto-imports are unchanged.

import type { Delivery } from '~/lib/makeItMine/types'
import { supplierRequests } from './supplierScraper/suppliers'
import { supplierProductRequests } from './supplierScraper/products'
import { supplierDisplayHelpers } from './supplierScraper/display'
import { tx } from '@/lib/translate'

// =============================================================================
// Types
// =============================================================================

export interface ScrapingSupplier {
  id?: number
  name: string
  website_url: string
  country_code: string
  currency: string
  contact_email?: string
  contact_phone?: string
  is_active: boolean
  last_scraped_at?: string
  notes?: string
  /** What a parcel costs, in the shop's currency; null when nobody entered it. */
  delivery?: Delivery | null
  /** Country codes; null when nobody has said (`lib/shops.ts`). */
  delivers_to?: string[] | null
  created_at?: string
  updated_at?: string
}

/**
 * What deleting a supplier would take with it (#681), for the confirmation
 * to name: GET /suppliers/{id}/delete-impact.
 */
export interface SupplierDeleteImpact {
  supplier_id: number
  name: string
  is_active: boolean
  products: number
  price_records: number
  scraper_logs: number
  /** Inventory items linked to one of the products: they keep their stock. */
  stock_items: number
}

export interface ScraperConfiguration {
  id?: number
  supplier_id: number
  scraper_type: string
  base_url: string
  selectors: Record<string, any>
  pagination_config?: Record<string, any>
  rate_limit_seconds: number
  request_headers?: Record<string, string>
  include_categories?: string[]
  exclude_categories?: string[]
  is_active: boolean
  last_validated_at?: string
  notes?: string
  created_at?: string
  updated_at?: string
}

export interface SupplierProduct {
  id?: number
  supplier_id: number
  external_product_id?: string
  product_url: string
  name: string
  manufacturer?: string
  category?: string
  price?: number
  currency: string
  package_size?: string
  package_unit?: string
  in_stock: boolean
  stock_quantity?: number
  product_data?: Record<string, any>
  image_url?: string
  image_local_path?: string
  // Product specification fields
  alpha_acid?: number
  harvest_year?: number
  ebc_color?: string
  description?: string
  package_size_value?: number
  price_per_unit?: number
  // Matching fields
  matched_item_type?: 'fermentable' | 'hop' | 'yeast' | 'misc'
  matched_item_id?: number
  match_confidence?: number
  matched_at?: string
  match_status: 'pending' | 'matched' | 'no_match' | 'low_confidence' | 'manually_linked'
  manually_reviewed: boolean
  // Library foreign keys
  library_fermentable_id?: number
  library_hop_id?: number
  library_yeast_id?: number
  first_seen_at?: string
  last_seen_at?: string
  created_at?: string
  updated_at?: string
  // Our own category tree (#711): `kegging` / `couplers`, and tags such as `tc-1.5`
  taxonomy_category?: string | null
  taxonomy_subcategory?: string | null
  tags?: string[]
}

export interface ScraperLog {
  id?: number
  supplier_id: number
  started_at: string
  completed_at?: string
  /**
   * The server's words (#690): `success` (the whole catalogue was read),
   * `partial` (some of it, or with errors), `failed`, `running`,
   * `interrupted` (a run the app restarted under) and `unavailable` (the
   * shop showed a maintenance page or listed no products; `log_message`
   * says which, and nothing was changed).
   */
  status: 'running' | 'success' | 'partial' | 'failed' | 'interrupted' | 'unavailable'
  products_found: number
  products_created: number
  products_updated: number
  products_unchanged?: number
  products_disappeared?: number
  errors?: Array<Record<string, unknown>>
  log_message?: string | null
  triggered_by?: string
  duration_seconds?: number | null
}

export interface MatchCandidate {
  item_type: 'fermentable' | 'hop' | 'yeast' | 'misc'
  item_id: number
  item_name: string
  confidence: number
  match_reasons: string[]
}

/** What `POST /suppliers/{id}/match-all` answers. */
export interface MatchAllResult {
  /** Products that had no match and were looked at. */
  total: number
  /** Those with a candidate good enough to keep. */
  matched: number
  /** Of those, linked outright (confident enough). */
  auto_linked: number
  /** Of those, left for the brewer to confirm. */
  needs_review: number
  /** Those with no candidate. */
  no_match: number
}

export interface MatchResult {
  product_id: number
  product_name: string
  candidates: MatchCandidate[]
  best_match?: MatchCandidate
  status: 'matched' | 'low_confidence' | 'no_match'
}

// =============================================================================
// Composable
// =============================================================================

export const useSupplierScraper = () => {
  const { buildUrl } = useApiConfig()
  
  // State
  const suppliers = ref<ScrapingSupplier[]>([])
  const selectedSupplier = ref<ScrapingSupplier | null>(null)
  const products = ref<SupplierProduct[]>([])
  const scraperLogs = ref<ScraperLog[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)

  // Product totals as the backend counts them, across all suppliers.
  //
  // `products` only ever holds the page of rows the UI is currently showing
  // (the list endpoint caps at limit=100, and the suppliers page does not load
  // rows at all until you open one), so counting that array gave 0 products
  // where there were 249 (#367). GET /supplier-products reports the real
  // totals alongside the rows; keep those instead.
  //
  // null = not loaded yet, which the UI must show as a placeholder rather than
  // as 0.
  const productTotals = ref<{
    total: number
    unmatched: number
    pendingReview: number
  } | null>(null)

  const rememberProductTotals = (data: any) => {
    if (typeof data?.total !== 'number') return
    productTotals.value = {
      total: data.total,
      unmatched: data.unmatched_count ?? 0,
      pendingReview: data.pending_review_count ?? 0,
    }
  }

  /**
   * Load the product totals without disturbing the `products` list.
   *
   * Asks for a single row because only the counts are wanted. Deliberately
   * does not touch the shared `loading`/`error` refs: it runs next to
   * fetchSuppliers(), and a stat that failed to load should leave a
   * placeholder in one tile, not blank the page with an error.
   */
  const fetchProductStats = async (): Promise<void> => {
    try {
      const response = await fetch(buildUrl('/api/supplier-products?limit=1'))
      if (!response.ok) throw new Error(tx('HTTP {0}', [response.status]))
      rememberProductTotals(await response.json())
    } catch (err: any) {
      console.error('Error fetching product stats:', err)
    }
  }

  // Stats
  const stats = computed(() => ({
    totalSuppliers: suppliers.value.length,
    activeSuppliers: suppliers.value.filter(s => s.is_active).length,
    totalProducts: productTotals.value?.total ?? null,
    unmatchedProducts: productTotals.value?.unmatched ?? null,
    pendingReview: productTotals.value?.pendingReview ?? null,
  }))

  const {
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
  } = supplierRequests({ buildUrl, suppliers, selectedSupplier, scraperLogs, loading, error })

  const {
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
  } = supplierProductRequests({ buildUrl, products, loading, error, rememberProductTotals })

  const { getMatchStatusColor, getMatchStatusLabel, formatPrice, getCountryFlag } =
    supplierDisplayHelpers()

  return {
    // State
    suppliers,
    selectedSupplier,
    products,
    scraperLogs,
    loading,
    error,
    stats,
    productTotals,
    fetchProductStats,

    // Supplier CRUD
    fetchSuppliers,
    getSupplier,
    createSupplier,
    updateSupplier,
    deleteSupplier,
    getSupplierDeleteImpact,
    
    // Scraper Config
    getScraperConfig,
    createScraperConfig,
    saveScraperConfig,
    
    // Scraping
    triggerScrape,
    fetchScraperLogs,
    importCsv,
    
    // Products
    fetchProducts,
    fetchUnmatchedProducts,
    getProduct,
    createProduct,
    updateProduct,
    refreshProductDetails,
    deleteProduct,
    fetchProductPriceHistory,
    
    // Matching
    findMatches,
    linkProduct,
    matchAllProducts,
    
    // Utilities
    getMatchStatusColor,
    getMatchStatusLabel,
    formatPrice,
    getCountryFlag,
  }
}
