/**
 * The Share dialog of a recipe (docs/shared-recipes.md).
 *
 * The server words the file and names what is missing; this holds the boxes,
 * asks again after every change and keeps the two apart. Asking sends nothing
 * out: HoppyBrew's own server answers, and publishing is a form on GitHub that
 * the person submits there.
 *
 * `current` is false from the moment a box changes until its answer is in.
 * The buttons that hand the text over are off meanwhile, so what goes out is
 * always what is on screen.
 */
import { computed, nextTick, onScopeDispose, reactive, ref, watch } from 'vue'
import { useLatestRequest } from '@/composables/useLatestRequest'
import { useSharedRecipesApi } from '@/composables/useSharedRecipes'
import { errorMessage } from '@/lib/errors'
import type { SharePreview } from '@/types/sharedRecipe'
import { tx } from '@/lib/translate'

export function useShareRecipe(recipeId: () => string | number | undefined) {
  const { previewShare } = useSharedRecipesApi()
  const latest = useLatestRequest()

  const form = reactive({
    author: '',
    description: '',
    include_notes: false,
    brewed: false,
    confirmed: false,
  })
  const preview = ref<SharePreview | null>(null)
  const current = ref(false)
  const error = ref<string | null>(null)
  // Whether the boxes have their starting values, which the first answer brings.
  let started = false
  let timer: ReturnType<typeof setTimeout> | undefined

  async function ask() {
    const id = recipeId()
    if (id === undefined) return
    const { value, stale, latest: newest } = await latest.run(() =>
      previewShare(id, started ? { ...form } : {}).then(
        (answer) => ({ answer, failure: null }),
        (e: unknown) => ({
          answer: null,
          failure: errorMessage(e, tx('The recipe could not be prepared.')),
        })
      )
    )
    if (stale) return
    error.value = value.failure
    preview.value = value.answer
    if (value.answer && !started) {
      const { author, description, include_notes, brewed } = value.answer
      Object.assign(form, { author, description, include_notes, brewed, confirmed: false })
      // Filling the boxes in is not a change of theirs: the watcher below has
      // run by the next tick.
      await nextTick()
      started = true
    }
    if (newest && value.answer) current.value = true
  }

  /** Open the dialog: starting values, and the first answer. */
  function start() {
    clearTimeout(timer)
    latest.discardInFlight()
    started = false
    preview.value = null
    error.value = null
    current.value = false
    return ask()
  }

  watch(
    () => ({ ...form }),
    (now, before) => {
      if (!started) return
      current.value = false
      clearTimeout(timer)
      const typed = now.author !== before.author || now.description !== before.description
      timer = setTimeout(ask, typed ? 400 : 0)
    }
  )
  onScopeDispose(() => clearTimeout(timer))

  return {
    form,
    preview,
    current,
    error,
    /** Everything is there and what is on screen is what would go out. */
    ready: computed(() => current.value && !!preview.value?.ready),
    start,
  }
}
