/**
 * The recipes the style chart and "Find by taste" show with the styles: the
 * brewer's own and the shared ones (docs/shared-recipes.md).
 *
 * Both are extras. They are asked for once, when one of those views is first
 * opened and not by the cards or the table, because asking for the shared
 * ones makes the server contact the collection. Neither answer is waited for,
 * and a failed one leaves the view without those recipes, not without the
 * view.
 */
import { computed, ref, shallowRef } from 'vue'
import { ownStyleRecipes, sharedStyleRecipes, type StyleRecipe } from '@/composables/styleChart'
import { useRecipes } from '@/composables/useRecipes'
import { noFilters, useSharedRecipesApi } from '@/composables/useSharedRecipes'

/** `off`: this server does not use shared recipes. */
export type RecipesState = 'loading' | 'ready' | 'failed' | 'off'

export function useStyleRecipes() {
  const { listRecipes } = useRecipes()
  const shared = useSharedRecipesApi()

  const own = shallowRef<StyleRecipe[]>([])
  const others = shallowRef<StyleRecipe[]>([])
  const ownState = ref<RecipesState>('loading')
  const sharedState = ref<RecipesState>('loading')
  let asked = false

  async function loadOwn() {
    try {
      own.value = ownStyleRecipes(await listRecipes())
      ownState.value = 'ready'
    } catch {
      ownState.value = 'failed'
    }
  }

  async function loadShared() {
    try {
      const answer = await shared.list(noFilters())
      others.value = sharedStyleRecipes(answer.items)
      sharedState.value = answer.status === 'off' ? 'off' : answer.status === 'unavailable' ? 'failed' : 'ready'
    } catch {
      sharedState.value = 'failed'
    }
  }

  /** Ask for both, the first time only. */
  function load() {
    if (asked) return
    asked = true
    loadOwn()
    loadShared()
  }

  return { recipes: computed(() => [...own.value, ...others.value]), ownState, sharedState, load }
}
