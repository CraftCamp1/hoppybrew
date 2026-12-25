/**
 * The planning card's target batch size (#604).
 *
 * The box used to keep its own idea of the "original" size, and leaving it
 * saved `batch_size` alone: the scaled amounts were on the page only, so a
 * reload showed the recipe's amounts beside the new size, and brew day
 * weighed out the unscaled ones.
 *
 * Now the saved size is the batch's, and nothing else:
 *
 * - while a new size is typed, `scaleFactor` is `typed / saved` and the
 *   ingredient cards preview the amounts at that factor;
 * - leaving the box asks the server to scale the batch -- amounts and size in
 *   one transaction -- and the answer is the batch at its new size, so the
 *   factor is 1 again and the amounts on the page are the saved ones. A reload
 *   shows the same thing;
 * - a refused scale says so and puts the saved size back.
 *
 * The requests themselves come in through `saves`, so this file holds the
 * rules and can be tested without a page.
 */
import { computed, ref, watch, type Ref } from 'vue'
import { tx } from '@/lib/translate'

export interface BatchScalingSaves {
  /** Scale the batch to `size` litres. Resolves the refusal, or null. */
  scale: (size: number) => Promise<string | null>
  /**
   * Save `size` on a batch that has none (0, or never set). There is no
   * factor to scale by from nothing, so the size is saved on its own.
   */
  setSize: (size: number) => void
  /** False for a viewer: the API refuses a viewer's write. */
  canEdit: () => boolean
  toast: {
    success: (message: string) => unknown
    error: (message: string) => unknown
  }
}

type SizedBatch = { id?: unknown; batch_size?: number | null }

export function useBatchScaling(
  batch: Ref<SizedBatch | null | undefined>,
  saves: BatchScalingSaves
) {
  /** The size the batch is saved at; 0 when it has none. */
  const savedSize = computed(() => {
    const size = Number(batch.value?.batch_size)
    return Number.isFinite(size) && size > 0 ? size : 0
  })

  /** What the size box holds. */
  const targetBatchSize = ref<number>(savedSize.value)

  /** True while a scale is on its way. */
  const scaling = ref(false)

  /** The typed size, or null while the box holds nothing usable. */
  const typedSize = () => {
    const raw: unknown = targetBatchSize.value
    if (raw === '' || raw == null) return null
    const size = Number(raw)
    return Number.isFinite(size) && size > 0 ? size : null
  }

  /**
   * What the amounts are previewed at. 1 while the box is empty or holds
   * something that is not a size: an emptied box is not "scale to nothing".
   */
  const scaleFactor = computed(() => {
    const typed = typedSize()
    if (typed === null || savedSize.value === 0) return 1
    return typed / savedSize.value
  })

  // The size changed under the box: this scale's answer, the edit dialog's
  // size field, or another batch.
  watch([() => batch.value?.id, savedSize], () => {
    targetBatchSize.value = savedSize.value
  })

  /** Forget the typed size. Saves nothing. */
  function resetScaling() {
    targetBatchSize.value = savedSize.value
  }

  /** The size box was left. */
  async function applyScaling() {
    if (scaling.value) return

    const typed = typedSize()
    if (typed === null || !saves.canEdit()) {
      resetScaling()
      return
    }
    if (typed === savedSize.value) return

    if (savedSize.value === 0) {
      saves.setSize(typed)
      return
    }

    scaling.value = true
    try {
      const refusal = await saves.scale(typed)
      if (refusal) {
        saves.toast.error(refusal)
        resetScaling()
      } else {
        saves.toast.success(
          tx('Scaled to {0} L. The malt, hop and misc amounts are saved.', [typed])
        )
      }
    } finally {
      scaling.value = false
    }
  }

  return { targetBatchSize, scaleFactor, scaling, applyScaling, resetScaling }
}
