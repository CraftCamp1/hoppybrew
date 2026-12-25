/**
 * The Product Catalog's grouped-by-product (size variants) view (#134): one
 * page of groups, their total, loading and error.
 *
 * Extracted from pages/products/index.vue (#66). The server groups the whole
 * filtered catalogue and pages the groups (#705); it used to stop at 5,000
 * rows. The page decides when to load (see pages/products/index.vue), with
 * the same filters and sort as the table, so switching views keeps them.
 *
 * The groups come in our category tree's order (`sections=true`, #711),
 * then in the sort chosen, so the view can show them under section headings.
 *
 * Answers that arrive out of order are dropped: only the latest is shown.
 */
import { ref } from 'vue'
import { useSupplierProducts } from '~/composables/useSupplierProducts'
import type { GroupedProduct } from '~/composables/useSupplierProducts'
import { refusedAsStatus } from '@/composables/productCatalog'
import { productQueryParams, type ProductListQuery } from '~/composables/useProductFilters'
import { errorMessage } from '@/lib/errors'
import { tx } from '@/lib/translate'

export function useGroupedProducts() {
  const { getGroupedProducts } = useSupplierProducts()

  const groupedProducts = ref<GroupedProduct[]>([])
  /** How many groups the filters leave (all pages). */
  const groupedTotal = ref(0)
  const groupedLoading = ref(false)
  const groupedError = ref<string | null>(null)

  let latest = 0
  async function fetchGrouped(query: ProductListQuery) {
    const request = ++latest
    groupedLoading.value = true
    groupedError.value = null
    try {
      // The grouped view has no price range: the groups' sizes span prices.
      const { price_min: _min, price_max: _max, ...grouped } = query
      const params = productQueryParams(grouped)
      // In our category tree's order first (#711): the view is cut into its sections.
      params.set('sections', 'true')
      const data = await getGroupedProducts(params).catch(refusedAsStatus)
      if (request !== latest) return
      groupedProducts.value = data.products || []
      groupedTotal.value = typeof data.total === 'number' ? data.total : groupedProducts.value.length
    } catch (e) {
      if (request !== latest) return
      groupedError.value = errorMessage(e, tx('Failed to load grouped products'))
      groupedProducts.value = []
      groupedTotal.value = 0
    } finally {
      if (request === latest) groupedLoading.value = false
    }
  }

  return { groupedProducts, groupedTotal, groupedLoading, groupedError, fetchGrouped }
}
