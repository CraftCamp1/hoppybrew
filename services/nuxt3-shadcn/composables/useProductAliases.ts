/**
 * The product view's alias editor: the aliases as chips, an input that adds
 * comma-separated ones (Enter or leaving the field), and a save half a second
 * after the last change. A refused save puts the last saved list back.
 *
 * Extracted from pages/products/[id]/index.vue (#66).
 */
import { ref, watch } from 'vue'
import type { Ref } from 'vue'
import type { SupplierProduct } from '~/composables/useSupplierScraper'
import { editableProductAliases, mergeProductAliases } from '~/composables/productDetail'
import { tx } from '@/lib/translate'

export interface ProductDetailToast {
  success: (message: string) => void
  error: (message: string) => void
}

export function useProductAliases(options: {
  product: Ref<SupplierProduct | null>
  updateProduct: (
    productId: number,
    updates: Partial<SupplierProduct>
  ) => Promise<SupplierProduct | null>
  toast?: ProductDetailToast
}) {
  const { product, updateProduct, toast } = options

  const editableAliases = ref<string[]>([])
  const newAlias = ref('')
  const savingAliases = ref(false)
  let aliasSaveTimer: number | undefined
  const lastSavedAliases = ref<string[]>([])

  watch(
    () => product.value,
    (p) => {
      editableAliases.value = editableProductAliases(p)
      lastSavedAliases.value = [...editableAliases.value]
    },
    { immediate: true }
  )

  function scheduleSaveAliases() {
    if (aliasSaveTimer) window.clearTimeout(aliasSaveTimer)
    // saveAliases handles its own failure, so its promise is not awaited.
    aliasSaveTimer = window.setTimeout(saveAliases, 500)
  }

  function addAliasFromInput() {
    const raw = String(newAlias.value || '').trim()
    if (!raw) return

    editableAliases.value = mergeProductAliases(editableAliases.value, raw)
    newAlias.value = ''
    scheduleSaveAliases()
  }

  function removeAlias(alias: string) {
    editableAliases.value = editableAliases.value.filter((a) => a !== alias)
    scheduleSaveAliases()
  }

  async function saveAliases() {
    if (!product.value?.id) return
    if (savingAliases.value) return

    const nextAliases = [...editableAliases.value]
    const prevAliases = [...lastSavedAliases.value]
    if (JSON.stringify(nextAliases) === JSON.stringify(prevAliases)) return

    savingAliases.value = true
    try {
      const currentData = (product.value.product_data || {}) as Record<string, unknown>
      const updated = await updateProduct(product.value.id, {
        product_data: {
          ...currentData,
          aliases: editableAliases.value,
        },
      })
      // A save that answers nothing did not save: put the list back too.
      if (!updated) throw new Error(tx('Failed to save aliases'))
      product.value = updated
      lastSavedAliases.value = [...nextAliases]
    } catch (e: unknown) {
      editableAliases.value = [...prevAliases]
      toast?.error((e as { message?: string } | null)?.message || tx('Failed to save aliases'))
    } finally {
      savingAliases.value = false
    }
  }

  return { editableAliases, newAlias, savingAliases, addAliasFromInput, removeAlias, saveAliases }
}
