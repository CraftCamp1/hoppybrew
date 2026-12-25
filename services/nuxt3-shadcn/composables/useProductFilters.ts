/**
 * The Product Catalog's filters, sort and page, and the request they make.
 *
 * Extracted from pages/products/index.vue (#66). The page calls this before
 * anything that watches the filters: `watch` evaluates its source once
 * immediately, so a filter ref declared after a watcher that reads it is
 * still in its temporal dead zone and the whole page dies with "Cannot access
 * 'searchQuery' before initialization" (issue #364). Keep state above the
 * logic that reads it.
 *
 * The server filters, sorts and pages (#705). The page used to ask for the
 * first 1,000 products and filter and sort those in the browser; with the
 * whole catalogues scraped (#690, about 8,000 products) it showed
 * "1000 of 1000" while one shop alone has 1,139. This composable now only
 * holds the choices and turns them into the request (`productListQuery`)
 * and into the page's URL (`routeQuery` / `applyRouteQuery`), so a link or
 * the Back button lands on the same filtered page.
 *
 * Our own category tree (#711) is three more filters: a top category
 * (`group`, "kegging"), one of its subcategories ("couplers") and any number
 * of tags ("tc-1.5"), all of which a product must have. In the URL they are
 * `group`, `sub` and `tags` (comma-separated).
 */
import { ref } from 'vue'
import { tx } from '@/lib/translate'

export type ProductSortField = 'name' | 'price' | 'supplier' | 'category'
export type ProductSortOrder = 'asc' | 'desc'

/** The availability filter's values, as `GET /supplier-products` takes them. */
export const PRODUCT_AVAILABILITIES = ['in_stock', 'out_of_stock', 'listed', 'gone'] as const
export type ProductAvailability = (typeof PRODUCT_AVAILABILITIES)[number]

export const PRODUCT_AVAILABILITY_LABELS: Record<ProductAvailability, string> = {
  in_stock: tx('In stock'),
  out_of_stock: tx('Out of stock'),
  listed: tx('Still listed'),
  gone: tx('No longer listed'),
}

/** Products per page in the table and grid. Small enough for a phone. */
export const PRODUCT_PAGE_SIZE = 50
/** Product groups per page in the grouped view (fills 2, 3 or 4 columns). */
export const PRODUCT_GROUP_PAGE_SIZE = 48

const SORT_FIELDS: readonly ProductSortField[] = ['name', 'price', 'supplier', 'category']

/** The filters and sort, without the page: what both views and the CSV export ask for. */
export interface ProductFilterQuery {
  supplier_id?: number
  category?: string
  search?: string
  match_status?: string
  availability?: ProductAvailability
  price_min?: number
  price_max?: number
  /** Our top category (#711): `kegging`. */
  group?: string
  /** One of its subcategories (#711): `couplers`. */
  subcategory?: string
  /** Tags the product must all have (#711), sent as one `tag` each. */
  tag?: string[]
  sort_by: ProductSortField
  sort_order: ProductSortOrder
}

/**
 * What the counts are asked under (#711): the filters without the sort and
 * the price range, so the category tree and the tag chips count what the
 * list could show.
 */
export type ProductStatsQuery = Omit<ProductFilterQuery, 'sort_by' | 'sort_order' | 'price_min' | 'price_max'>

/** One page of products under the filters: what the page asks the API for. */
export interface ProductListQuery extends ProductFilterQuery {
  limit: number
  skip: number
}

/**
 * A query as the API's search parameters, leaving out what is not set. A
 * list (the tags) is the key once per value: `tag=a&tag=b`.
 */
export function productQueryParams(query: Partial<ProductListQuery>): URLSearchParams {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === '') continue
    if (Array.isArray(value)) {
      for (const item of value) if (item !== '') params.append(key, String(item))
      continue
    }
    params.set(key, String(value))
  }
  return params
}

/** Tags as the URL keeps them: `tc-1.5,ball-lock`. */
const tagList = (value: string | undefined): string[] =>
  value ? [...new Set(value.split(',').map((t) => t.trim()).filter(Boolean))] : []

const firstString = (value: unknown): string | undefined => {
  const v = Array.isArray(value) ? value[0] : value
  return typeof v === 'string' && v !== '' ? v : undefined
}

export function useProductFilters() {
  const searchQuery = ref('')
  const selectedSupplier = ref<string>('all')
  const selectedCategory = ref<string | 'all'>('all')
  const selectedMatchStatus = ref<string | 'all'>('all')
  const selectedAvailability = ref<ProductAvailability | 'all'>('all')
  const priceMin = ref<number | null>(null)
  const priceMax = ref<number | null>(null)
  /** Our category tree (#711): 'all', or a top category's key. */
  const selectedGroup = ref<string>('all')
  /** 'all', or a subcategory's key (of the selected group). */
  const selectedSubcategory = ref<string>('all')
  /** Tags a product must all have. */
  const selectedTags = ref<string[]>([])
  const sortBy = ref<ProductSortField>('name')
  const sortOrder = ref<ProductSortOrder>('asc')
  /** The page, counted from 0. */
  const page = ref(0)
  const pageSize = ref(PRODUCT_PAGE_SIZE)

  /**
   * The filters and sort as the API takes them. Every load goes through
   * this -- the first one, a filter change, and the reload after a delete,
   * a bulk delete or an import -- so none of them drops the filters (#528).
   * The category is sent as chosen: the API takes the whole family, so
   * "fermentable" also finds a product saved as "malt" or "Malts".
   */
  const productFilterQuery = (): ProductFilterQuery => {
    const supplierId = selectedSupplier.value !== 'all' ? Number(selectedSupplier.value) : NaN
    const search = searchQuery.value.trim()
    return {
      supplier_id: Number.isFinite(supplierId) ? supplierId : undefined,
      category: selectedCategory.value !== 'all' ? String(selectedCategory.value) : undefined,
      search: search || undefined,
      match_status:
        selectedMatchStatus.value !== 'all' ? String(selectedMatchStatus.value) : undefined,
      availability: selectedAvailability.value !== 'all' ? selectedAvailability.value : undefined,
      price_min: priceMin.value ?? undefined,
      price_max: priceMax.value ?? undefined,
      group: selectedGroup.value !== 'all' ? selectedGroup.value : undefined,
      subcategory: selectedSubcategory.value !== 'all' ? selectedSubcategory.value : undefined,
      tag: selectedTags.value.length ? [...selectedTags.value] : undefined,
      sort_by: sortBy.value,
      sort_order: sortOrder.value,
    }
  }

  /** What the counts (the cards, the category tree, the tags) are asked under. */
  const productStatsQuery = (): ProductStatsQuery => {
    const {
      sort_by: _sortBy,
      sort_order: _sortOrder,
      price_min: _min,
      price_max: _max,
      ...filters
    } = productFilterQuery()
    return filters
  }

  /** The current page's request. */
  const productListQuery = (): ProductListQuery => ({
    limit: pageSize.value,
    skip: page.value * pageSize.value,
    ...productFilterQuery(),
  })

  /**
   * The page's URL query for the current choices: `supplier`, `category`
   * and `q` as the links into this page have always used them, and the
   * rest only when they differ from the defaults.
   */
  const routeQuery = (): Record<string, string> => {
    const query: Record<string, string> = {}
    if (selectedSupplier.value !== 'all') query.supplier = String(selectedSupplier.value)
    if (selectedCategory.value !== 'all') query.category = String(selectedCategory.value)
    if (searchQuery.value.trim()) query.q = searchQuery.value.trim()
    if (selectedMatchStatus.value !== 'all') query.status = String(selectedMatchStatus.value)
    if (selectedAvailability.value !== 'all') query.availability = selectedAvailability.value
    if (selectedGroup.value !== 'all') query.group = selectedGroup.value
    if (selectedSubcategory.value !== 'all') query.sub = selectedSubcategory.value
    if (selectedTags.value.length) query.tags = selectedTags.value.join(',')
    if (sortBy.value !== 'name' || sortOrder.value !== 'asc') {
      query.sort = sortBy.value
      query.order = sortOrder.value
    }
    if (page.value > 0) query.page = String(page.value + 1)
    return query
  }

  /**
   * Take the choices from the page's URL: `supplier`, `category`, `q` (or
   * `search`, from the batch planning links), and what `routeQuery` writes.
   * Anything unreadable is ignored.
   */
  const applyRouteQuery = (query: Record<string, unknown>) => {
    const supplier = firstString(query.supplier)
    if (supplier && Number.isFinite(parseInt(supplier))) {
      selectedSupplier.value = String(parseInt(supplier))
    }
    const category = firstString(query.category)
    if (category) selectedCategory.value = category
    const search = firstString(query.q) ?? firstString(query.search)
    if (search) searchQuery.value = search
    const status = firstString(query.status)
    if (status) selectedMatchStatus.value = status
    const availability = firstString(query.availability)
    if (availability && (PRODUCT_AVAILABILITIES as readonly string[]).includes(availability)) {
      selectedAvailability.value = availability as ProductAvailability
    }
    const group = firstString(query.group)
    if (group) selectedGroup.value = group
    const subcategory = firstString(query.sub)
    if (subcategory) selectedSubcategory.value = subcategory
    const tags = tagList(firstString(query.tags))
    if (tags.length) selectedTags.value = tags
    const sort = firstString(query.sort)
    if (sort && (SORT_FIELDS as readonly string[]).includes(sort)) {
      sortBy.value = sort as ProductSortField
      sortOrder.value = firstString(query.order) === 'desc' ? 'desc' : 'asc'
    }
    const pageNumber = parseInt(firstString(query.page) ?? '')
    if (Number.isFinite(pageNumber) && pageNumber > 1) page.value = pageNumber - 1
  }

  // Reset filters
  const clearFilters = () => {
    searchQuery.value = ''
    selectedSupplier.value = 'all'
    selectedCategory.value = 'all'
    selectedMatchStatus.value = 'all'
    selectedAvailability.value = 'all'
    selectedGroup.value = 'all'
    selectedSubcategory.value = 'all'
    selectedTags.value = []
    priceMin.value = null
    priceMax.value = null
    sortBy.value = 'name'
    sortOrder.value = 'asc'
    page.value = 0
  }

  // Toggle sort order
  const toggleSort = (field: ProductSortField) => {
    if (sortBy.value === field) {
      sortOrder.value = sortOrder.value === 'asc' ? 'desc' : 'asc'
    } else {
      sortBy.value = field
      sortOrder.value = 'asc'
    }
  }

  /**
   * Choose a place in the category tree (#711): a top category, or one of
   * its subcategories, or neither ('all'). The tags chosen stay.
   */
  const selectCategory = (group: string, subcategory: string = 'all') => {
    selectedGroup.value = group
    selectedSubcategory.value = group === 'all' ? 'all' : subcategory
  }

  /** Add a tag to the filter, or take it off. */
  const toggleTag = (tag: string) => {
    selectedTags.value = selectedTags.value.includes(tag)
      ? selectedTags.value.filter((t) => t !== tag)
      : [...selectedTags.value, tag]
  }

  return {
    searchQuery,
    selectedSupplier,
    selectedCategory,
    selectedMatchStatus,
    selectedAvailability,
    priceMin,
    priceMax,
    selectedGroup,
    selectedSubcategory,
    selectedTags,
    sortBy,
    sortOrder,
    page,
    pageSize,
    productFilterQuery,
    productStatsQuery,
    productListQuery,
    routeQuery,
    applyRouteQuery,
    clearFilters,
    toggleSort,
    selectCategory,
    toggleTag,
  }
}
