/**
 * The shared recipes (docs/shared-recipes.md): the public collection's list
 * with its search and filters, one recipe, and copying one to your own.
 *
 * The browser talks to HoppyBrew's own server only, and that server asks the
 * collection when one of these is called. It searches and sorts too, so there
 * is one definition of both; this keeps what was chosen (`useState`, so going
 * back from a recipe finds the list as it was left) and the newest answer.
 */
import { computed, onScopeDispose, ref, watch } from 'vue'
import { requestApiJson } from '@/composables/useApi'
import { useLatestRequest } from '@/composables/useLatestRequest'
import { errorMessage } from '@/lib/errors'
import type { Recipe } from '@/types/recipe'
import type {
  SharedRecipeDetail,
  SharedRecipeList,
  SharedRecipesStatus,
  SharedRecipeSummary,
  SharePreview,
  ShareChoices,
} from '@/types/sharedRecipe'
import { tx } from '@/lib/translate'

/** The sorts the server offers (`SORTS` in `modules/shared_recipes.py`). */
export const SHARED_RECIPE_SORTS = [
  { value: 'newest', label: tx('Newest') },
  { value: 'best_rated', label: tx('Best rated') },
  { value: 'trending', label: tx('Trending') },
  { value: 'name', label: tx('Name') },
  { value: 'abv_high', label: tx('ABV, high first') },
  { value: 'abv_low', label: tx('ABV, low first') },
  { value: 'ibu_high', label: tx('IBU, high first') },
  { value: 'colour_low', label: tx('Colour, pale first') },
] as const
export type SharedRecipeSort = (typeof SHARED_RECIPE_SORTS)[number]['value']

/** The filter value that filters nothing. */
export const ALL = 'all'

export interface SharedRecipeFilters {
  search: string
  beverageType: string
  style: string
  sort: SharedRecipeSort
}

/** Every recipe, newest first. */
export const noFilters = (): SharedRecipeFilters => ({
  search: '',
  beverageType: ALL,
  style: ALL,
  sort: 'newest',
})

/** The query of `GET /shared-recipes` for these filters. */
export function sharedRecipesQuery(filters: SharedRecipeFilters): string {
  const query = new URLSearchParams({ sort: filters.sort })
  const search = filters.search.trim()
  if (search) query.set('search', search.slice(0, 100))
  if (filters.beverageType !== ALL) query.set('beverage_type', filters.beverageType)
  if (filters.style !== ALL) query.set('style', filters.style)
  return query.toString()
}

/** The requests alone, for a page that shows no list. */
export function useSharedRecipesApi() {
  const { buildUrl } = useApiConfig()

  const list = (filters: SharedRecipeFilters) =>
    requestApiJson<SharedRecipeList>(buildUrl(`/shared-recipes?${sharedRecipesQuery(filters)}`))

  const getOne = (slug: string) =>
    requestApiJson<SharedRecipeDetail>(buildUrl(`/shared-recipes/${encodeURIComponent(slug)}`))

  /** Copy one to my recipes. Resolves the new recipe. */
  const copy = (slug: string) =>
    requestApiJson<Recipe>(buildUrl(`/shared-recipes/${encodeURIComponent(slug)}/copy`), {
      method: 'POST',
    })

  /** What sharing one of my recipes would make public. Sends nothing out. */
  const previewShare = (recipeId: string | number, choices: ShareChoices) =>
    requestApiJson<SharePreview>(buildUrl(`/recipes/${recipeId}/share`), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(choices),
    })

  return { list, getOne, copy, previewShare }
}

export function useSharedRecipes() {
  const api = useSharedRecipesApi()
  const latest = useLatestRequest()

  const filters = useState<SharedRecipeFilters>('shared-recipes:filters', noFilters)
  const answer = ref<SharedRecipeList | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)

  const items = computed<SharedRecipeSummary[]>(() => answer.value?.items ?? [])
  const total = computed(() => answer.value?.total ?? 0)
  const status = computed<SharedRecipesStatus | null>(() => answer.value?.status ?? null)
  const beverageTypes = computed(() => answer.value?.beverage_types ?? [])
  const styles = computed(() => answer.value?.styles ?? [])
  /** "Trending" only once enough recipes were rated lately; the server says. */
  const sorts = computed(() =>
    SHARED_RECIPE_SORTS.filter((sort) => sort.value !== 'trending' || answer.value?.trending)
  )
  const filtered = computed(
    () =>
      !!filters.value.search.trim() ||
      filters.value.beverageType !== ALL ||
      filters.value.style !== ALL
  )

  async function load() {
    loading.value = true
    const { value, stale, latest: newest } = await latest.run(() =>
      api.list(filters.value).then(
        (list) => ({ list, failure: null }),
        (e: unknown) => ({ list: null, failure: errorMessage(e, tx('The list could not be loaded.')) })
      )
    )
    if (!stale) {
      error.value = value.failure
      if (value.list) {
        answer.value = value.list
        // Chosen while there was a trend, and there is none now: this list is
        // the newest first, so the box must say that.
        if (filters.value.sort === 'trending' && !value.list.trending) filters.value.sort = 'newest'
      }
    }
    if (newest) loading.value = false
  }

  function clearFilters() {
    filters.value = { ...noFilters(), sort: filters.value.sort }
  }

  // A style belongs to a type: choosing Cider with a beer style chosen would
  // leave an empty list.
  watch(
    () => filters.value.beverageType,
    () => {
      filters.value.style = ALL
    },
    { flush: 'sync' }
  )

  // The selects answer at once, the search box once the typing pauses.
  /** Only this style, with every other filter cleared (a link from the Styles page). */
  function showStyle(style: string) {
    clearFilters()
    filters.value.style = style
  }

  let timer: ReturnType<typeof setTimeout> | undefined
  watch(
    () => ({ ...filters.value }),
    (now, before) => {
      clearTimeout(timer)
      timer = setTimeout(load, now.search !== before.search ? 300 : 0)
    }
  )
  onScopeDispose(() => clearTimeout(timer))

  return {
    filters,
    items,
    total,
    status,
    message: computed(() => answer.value?.message ?? null),
    fetchedAt: computed(() => answer.value?.fetched_at ?? null),
    beverageTypes,
    styles,
    sorts,
    filtered,
    loading,
    /** Before the first answer: nothing to show yet. */
    starting: computed(() => loading.value && !answer.value),
    error,
    load,
    clearFilters,
    showStyle,
  }
}
