/**
 * What goes with a product (#712), for the product page: about six to eight
 * other products, each with one line saying why ("Taps the keg · fits Ball
 * lock"), from `GET /supplier-products/{id}/goes-with`.
 *
 * The list is a suggestion beside the product: when it cannot load, the
 * page says so in the card and the rest of the page is unaffected.
 */
import { ref } from 'vue'
import { useSupplierProducts } from '~/composables/useSupplierProducts'
import type { GoesWithProduct } from '~/composables/useSupplierProducts'
import { refusedAs } from '@/composables/useApi'
import { errorMessage } from '@/lib/errors'
import { tx } from '@/lib/translate'

export function useProductGoesWith() {
  const { getGoesWith } = useSupplierProducts()

  const items = ref<GoesWithProduct[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)

  let latest = 0
  async function load(productId: number): Promise<void> {
    const request = ++latest
    loading.value = true
    error.value = null
    try {
      const data = await getGoesWith(productId).catch(refusedAs(tx('Failed to load suggestions')))
      if (request === latest) items.value = data ?? []
    } catch (e) {
      if (request !== latest) return
      error.value = errorMessage(e, tx('Failed to load suggestions'))
      items.value = []
    } finally {
      if (request === latest) loading.value = false
    }
  }

  return { items, loading, error, load }
}
