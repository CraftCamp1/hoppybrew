/**
 * Supplier products: search, comparisons, the grouped catalogue view, image
 * backfill, and pairing a batch ingredient with a product.
 *
 * Moved out of the product pages, the inventory page and the ingredient
 * pairing dialog (#5) with the requests unchanged. `useSupplierScraper` owns
 * the product list and the scraping jobs; these are the calls the pages used
 * to make by hand.
 *
 * Every function rejects with an `ApiError` (see `useApi.ts`) on a non-2xx
 * answer and with fetch's own error when there is no answer.
 */
import { requestApiJson, sendApiRequest } from '@/composables/useApi'
import type { SupplierProduct } from '@/composables/useSupplierScraper'

/** One package size of a grouped product (`_variant` in product_variants.py). */
export interface GroupedProductVariant {
  product_id: number
  package_size: string | null
  package_unit: string | null
  package_size_value: number | null
  price: number | null
  price_per_unit: number | null
  in_stock: boolean
  product_url: string | null
  /** The size's own currency (#705): the page no longer has every product. */
  currency?: string | null
}

/** A product with its size variants, as the grouped view lists it (#134). */
export interface GroupedProduct {
  base_name: string
  name: string
  supplier_id: number | null
  category: string | null
  manufacturer: string | null
  image_url: string | null
  /** The variant whose stored picture the group shows (#690), if any. */
  image_product_id?: number | null
  image_local_path?: string | null
  variants: GroupedProductVariant[]
  variant_count: number
  price_min: number | null
  price_max: number | null
  /** Our own category and subcategory (#711): the grouped view's sections. */
  taxonomy_category?: string | null
  taxonomy_subcategory?: string | null
  /** The sizes' tags together (#711): `tc-1.5`, `ball-lock` ... */
  tags?: string[]
}

/** One page of the catalogue, as `GET /supplier-products` answers (#705). */
export interface ProductCatalogPage {
  products: SupplierProduct[]
  /** How many products the filters leave, on every page. */
  total: number
  unmatched_count?: number
  pending_review_count?: number
}

/** One page of the grouped view: `total` counts the groups (#705). */
export interface GroupedProductsPage {
  products?: GroupedProduct[]
  total?: number
  skip?: number
  limit?: number | null
}

/** A node of our category tree, or a tag, with its product count (#711). */
export interface ProductTaxonomyNode {
  key: string
  label: string
  count: number
}

/** A top category ("Kegging") and its subcategories ("Couplers" ...). */
export interface ProductTaxonomyCategory extends ProductTaxonomyNode {
  subcategories: ProductTaxonomyNode[]
}

/**
 * Our category tree with counts, and the tags with theirs (#711), as
 * `GET /supplier-products/stats` answers it under the filters: the tree is
 * counted without the category chosen (so its siblings stay offered), the
 * tags with it. Branches without products are left out.
 */
export interface ProductTaxonomy {
  version: number
  /**
   * Every product under the filters, classified or not (#787): what "All
   * products" says. The categories leave out products without one.
   */
  total?: number
  categories: ProductTaxonomyCategory[]
  tags: ProductTaxonomyNode[]
}

/**
 * The catalogue's counts (`GET /supplier-products/stats`, #705): the cards
 * and the category filter, without loading every product. `categories` is
 * by family ("malt" and "Malts" count as "fermentable").
 */
export interface ProductCatalogStats {
  total: number
  categories: Record<string, number>
  matched: number
  in_stock: number
  out_of_stock: number
  gone: number
  /** Our category tree and tags with counts (#711). */
  taxonomy?: ProductTaxonomy
}

/**
 * A product that goes with another (#712), as
 * `GET /supplier-products/{id}/goes-with` answers it: the product, and one
 * line saying why ("Taps the keg · fits Ball lock").
 */
export interface GoesWithProduct {
  id: number
  name: string
  supplier_id: number | null
  manufacturer: string | null
  /** A decimal, sent as a string. */
  price: string | number | null
  currency: string | null
  package_size: string | null
  package_unit: string | null
  in_stock: boolean | null
  image_url: string | null
  image_local_path: string | null
  taxonomy_subcategory: string | null
  reason: string
  /** `map` (what goes with what) or `order` (bought together before). */
  source: 'map' | 'order'
}

/** What the Load Images button did (#706). */
export interface MissingImagesResult {
  updated: number
  attempted?: number
  /** Pictures now stored in HoppyBrew. */
  stored?: number
  /** Products that still need one: click again. */
  remaining?: number
}

export const useSupplierProducts = () => {
  const { buildUrl } = useApiConfig()

  /**
   * Products matching a search, for the pairing dialog (`limit`, `search`,
   * `category`) and the inventory page's product picker (`limit`, `search`,
   * `supplier_id`). The backend answers a list, or an object with `products`.
   */
  const searchSupplierProducts = async (params: URLSearchParams) =>
    await requestApiJson<SupplierProduct[] | { products?: SupplierProduct[] }>(
      buildUrl(`/supplier-products?${params}`)
    )

  /** Products from other suppliers that match this one (#36). */
  const getProductComparisons = async <T = unknown>(productId: number | string) =>
    await requestApiJson<T[]>(
      buildUrl(`/supplier-products/${productId}/comparisons?limit=12`)
    )

  /**
   * One page of the product catalogue under the filters, sorted, with the
   * filtered `total` (#705): the products page pages through these rather
   * than loading the first thousand and filtering them itself.
   */
  const listCatalogProducts = async (params: URLSearchParams) =>
    await requestApiJson<ProductCatalogPage>(buildUrl(`/api/supplier-products?${params}`))

  /** The catalogue's counts, all of it or one supplier's (`supplier_id`). */
  const getProductStats = async (params: URLSearchParams) => {
    const qs = params.toString()
    return await requestApiJson<ProductCatalogStats>(
      buildUrl(`/api/supplier-products/stats${qs ? `?${qs}` : ''}`)
    )
  }

  /** About six to eight products that go with this one, each with a reason (#712). */
  const getGoesWith = async (productId: number | string) =>
    await requestApiJson<GoesWithProduct[]>(buildUrl(`/api/supplier-products/${productId}/goes-with`))

  /** The catalogue grouped by product, for the grouped list view; paged by group. */
  const getGroupedProducts = async (params: URLSearchParams) => {
    const qs = params.toString()
    return await requestApiJson<GroupedProductsPage>(
      buildUrl(`/api/supplier-products/grouped${qs ? `?${qs}` : ''}`)
    )
  }

  /**
   * Give products a stored picture, one batch at a time (#123, #706): the
   * server reads the product page when there is no picture URL, and stores
   * the picture like the scrape does. Resolves `MissingImagesResult`.
   */
  const refreshMissingImages = async (params: URLSearchParams) =>
    await requestApiJson<MissingImagesResult>(
      buildUrl(`/api/supplier-products/refresh-missing-images?${params}`),
      { method: 'POST' }
    )

  /**
   * Pair (or with `supplier_product_id: null`, unpair) one of a batch's
   * ingredients with a supplier product.
   *
   * Until #5 this resolved whatever the status, and the pairing dialog closed
   * and reported "linked" after a refused save. It now rejects a refusal with
   * an `ApiError`, so the dialog can stay open and say why.
   */
  const setIngredientSourcing = async (
    batchId: number | string,
    body: {
      ingredient_type: string
      ingredient_name: string
      supplier_product_id: number | null
    }
  ) => {
    await sendApiRequest(buildUrl(`/batches/${batchId}/ingredient-sourcing`), {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  }

  /**
   * Add an ingredient's name as an alias of a product, optionally as its
   * preferred label. Like `setIngredientSourcing`, rejects a refusal with an
   * `ApiError`.
   */
  const addProductAlias = async (
    productId: number | string,
    body: { alias: string; set_as_preferred_label: boolean }
  ) => {
    await sendApiRequest(buildUrl(`/supplier-products/${productId}/add-alias`), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  }

  /**
   * Change some of a product's fields; resolves the saved product.
   *
   * For the product view's alias editor (#591). `useSupplierScraper`'s
   * `updateProduct` sets the page-wide `loading` and `error` -- the view went
   * blank while an alias saved, and became an alert when the save was refused
   * -- and resolves null on a refusal, so the caller could not put the
   * aliases back. This rejects with an `ApiError` and touches no shared state.
   */
  const saveSupplierProduct = async <T = unknown>(
    productId: number | string,
    updates: Record<string, unknown>
  ) =>
    await requestApiJson<T>(buildUrl(`/api/supplier-products/${productId}`), {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(updates),
    })

  /**
   * Delete a product. Rejects a refusal with an `ApiError`, so the product
   * view can stay where it is and say why (#591).
   *
   * A product with price history is a 409 unless `deletePriceHistory` says
   * to take that too (#681): pass it only after a confirmation that said so.
   */
  const deleteSupplierProduct = async (
    productId: number | string,
    { deletePriceHistory = false }: { deletePriceHistory?: boolean } = {},
  ) => {
    const url = deletePriceHistory
      ? buildUrl(`/api/supplier-products/${productId}?delete_price_history=true`)
      : buildUrl(`/api/supplier-products/${productId}`)
    await sendApiRequest(url, { method: 'DELETE' })
  }

  /**
   * One supplier's products, for the supplier Products dialog (#591).
   * Rejects a refusal with an `ApiError`, which the dialog shows itself
   * rather than the page-wide alert that hid the supplier list.
   */
  const listProductsOfSupplier = async <T = unknown>(supplierId: number | string) =>
    await requestApiJson<T[]>(buildUrl(`/api/suppliers/${supplierId}/products`))

  return {
    searchSupplierProducts,
    getProductComparisons,
    listCatalogProducts,
    getProductStats,
    getGroupedProducts,
    getGoesWith,
    refreshMissingImages,
    setIngredientSourcing,
    addProductAlias,
    saveSupplierProduct,
    deleteSupplierProduct,
    listProductsOfSupplier,
  }
}
