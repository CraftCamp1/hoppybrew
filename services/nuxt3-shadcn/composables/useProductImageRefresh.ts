/**
 * The Product Catalog's "Load Images" button: backfill product images for the
 * list, a batch at a time (#123 fix #2), then reload the list. Since #706 the
 * server fetches them politely, like the scrape, and stores each picture in
 * HoppyBrew; the toast says how many were stored.
 *
 * Extracted from pages/products/index.vue (#66).
 */
import { ref } from 'vue'
import { errorMessage } from '@/lib/errors'
import type { Ref } from 'vue'
import { useSupplierProducts } from '~/composables/useSupplierProducts'
import { refusedAsStatus } from '@/composables/productCatalog'
import { tx } from '@/lib/translate'
import { plural } from '@/lib/plural'

export interface CatalogToast {
  success: (message: string) => void
  error: (message: string) => void
}

export function useProductImageRefresh(options: {
  selectedSupplier: Ref<string>
  refreshProducts: () => Promise<void>
  toast?: CatalogToast
}) {
  const { selectedSupplier, refreshProducts, toast } = options
  const { refreshMissingImages } = useSupplierProducts()

  const refreshingImages = ref(false)
  async function handleRefreshImages() {
    if (refreshingImages.value) return
    refreshingImages.value = true
    try {
      const params = new URLSearchParams({ limit: '15' })
      if (selectedSupplier.value !== 'all')
        params.set('supplier_id', String(selectedSupplier.value))
      const data = await refreshMissingImages(params).catch(refusedAsStatus)
      await refreshProducts()
      const remaining = data.remaining ?? 0
      const stored = data.stored ?? 0
      const msg = tx('Loaded {0}', [plural(data.updated, 'image')])
        + (stored > 0 ? ` ${tx('({0} stored in HoppyBrew)', [stored])}` : '')
        + (remaining > 0 ? ` — ${tx('{0} still missing, click again to continue.', [remaining])}` : '.')
      toast?.success(msg)
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to load images')))
    } finally {
      refreshingImages.value = false
    }
  }

  return { refreshingImages, handleRefreshImages }
}
