/**
 * Recipe management composable
 * Handles all recipe CRUD operations with backend API
 */

import type {
  Recipe,
  RecipeCreate,
  StyleProfile,
  StyleGuideline,
  EquipmentProfile,
  WaterProfile,
  MashProfile,
} from '~/types/recipe'
import { requestApiJson } from '@/composables/useApi'

// Domain types live in types/recipe.ts (single source of truth). Re-exported
// here so existing `import type { Recipe } from '@/composables/useRecipes'`
// call sites keep working.
export type {
  Recipe,
  RecipeCreate,
  StyleProfile,
  StyleGuideline,
  EquipmentProfile,
  WaterProfile,
  MashProfile,
}

/**
 * The camelCase spellings some mocks use, each read below as a fallback for
 * its snake_case field.
 */
interface CamelCaseRecipeFields {
  batchSize?: Recipe['batch_size']
  boilSize?: Recipe['boil_size']
  boilTime?: Recipe['boil_time']
  estAbv?: Recipe['est_abv']
  estColor?: Recipe['est_color']
  estOg?: Recipe['est_og']
  estFg?: Recipe['est_fg']
  createdAt?: Recipe['created_at']
  updatedAt?: Recipe['updated_at']
  styleProfile?: Recipe['style_profile']
  styleGuideline?: Recipe['style_guideline']
  waterProfiles?: Recipe['water_profiles']
  mashProfile?: Recipe['mash_profile']
  carbonationTemp?: Recipe['carbonation_temp']
  forcedCarbonation?: Recipe['forced_carbonation']
  primingSugarName?: Recipe['priming_sugar_name']
}

/**
 * Normalize payloads coming from various API shapes (camelCase vs snake_case)
 * so the UI can consistently consume recipe data during tests and runtime.
 */
export function normalizeRecipePayload(payload: Recipe & CamelCaseRecipeFields): Recipe {
  if (!payload) return payload

  return {
    ...payload,
    // Field fallbacks for Playwright mocks that use camelCase
    batch_size: payload.batch_size ?? payload.batchSize ?? payload.batch_size,
    boil_size: payload.boil_size ?? payload.boilSize ?? payload.boil_size,
    boil_time: payload.boil_time ?? payload.boilTime ?? payload.boil_time,
    est_abv: payload.est_abv ?? payload.estAbv,
    est_color: payload.est_color ?? payload.estColor,
    est_og: payload.est_og ?? payload.estOg,
    est_fg: payload.est_fg ?? payload.estFg,
    created_at: payload.created_at ?? payload.createdAt,
    updated_at: payload.updated_at ?? payload.updatedAt,
    fermentables: payload.fermentables ?? [],
    hops: payload.hops ?? [],
    yeasts: payload.yeasts ?? [],
    miscs: payload.miscs ?? [],
    // Profile data
    style_profile: payload.style_profile ?? payload.styleProfile,
    style_guideline: payload.style_guideline ?? payload.styleGuideline,
    // One brewhouse, resolved by the API (#451). This was
    // `equipment_profiles: ... ?? []`, a *list* defaulted to empty -- and the
    // Recipe schema never declared the field at all, so it was empty on every
    // recipe and `EquipmentBlock` rendered an empty card on every page.
    // Defaulting to `null` rather than `{}` keeps "no gear picked" apart from
    // "a gear with no values".
    equipment_id: payload.equipment_id ?? null,
    equipment: payload.equipment ?? null,
    water_profiles: payload.water_profiles ?? payload.waterProfiles ?? [],
    mash_profile: payload.mash_profile ?? payload.mashProfile,
    // Carbonation fields
    carbonation: payload.carbonation,
    carbonation_temp: payload.carbonation_temp ?? payload.carbonationTemp,
    forced_carbonation: payload.forced_carbonation ?? payload.forcedCarbonation,
    priming_sugar_name: payload.priming_sugar_name ?? payload.primingSugarName,
  }
}

/** The ingredient kinds a recipe links to stock items. */
export type RecipeIngredientKind = 'fermentable' | 'hop' | 'yeast' | 'misc'

export const useRecipes = () => {
  const api = useApi()
  const { buildUrl } = useApiConfig()

  // Shared, SSR-safe state: every useRecipes() call returns the SAME reactive
  // instances (keyed via Nuxt's useState), so list/detail views share one cache
  // instead of each call minting fresh empty refs. See FRONTEND_ARCHITECTURE.md.
  const recipes = useState<Recipe[]>('recipes', () => [])
  const currentRecipe = useState<Recipe | null>('recipes:current', () => null)
  const loading = useState('recipes:loading', () => false)
  const error = useState<string | null>('recipes:error', () => null)

  /**
   * Fetch all recipes from backend
   */
  async function fetchAll() {
    loading.value = true
    error.value = null

    const response = await api.get<Recipe[]>('/recipes')

    if (response.error.value) {
      error.value = response.error.value
    } else {
      recipes.value = (response.data.value || []).map(normalizeRecipePayload)
    }

    loading.value = false
    return { data: recipes, loading, error }
  }

  /**
   * Fetch single recipe by ID
   */
  async function fetchOne(id: string) {
    loading.value = true
    error.value = null

    const response = await api.get<Recipe>(`/recipes/${id}`)

    if (response.error.value) {
      error.value = response.error.value
    } else {
      currentRecipe.value = normalizeRecipePayload(response.data.value)
    }

    loading.value = false
    return { data: currentRecipe, loading, error }
  }

  /**
   * Create new recipe
   */
  async function create(recipeData: RecipeCreate) {
    loading.value = true
    error.value = null

    const response = await api.post<Recipe>('/recipes', recipeData)

    if (response.error.value) {
      error.value = response.error.value
      loading.value = false
      return { data: null, error }
    }

    // Add to local list
    if (response.data.value) {
      recipes.value.push(normalizeRecipePayload(response.data.value))
    }

    loading.value = false
    return { data: response.data, error }
  }

  /**
   * Partial update existing recipe (preserves ingredients)
   * Use this for updating metadata like name, notes, etc.
   *
   * A box's text may ride along where a number belongs (the recipe page's OG
   * and FG, `gravityBoxValue`): the server's 422 then names the field, rather
   * than a NaN becoming `null` in the JSON and quietly unsetting it.
   */
  async function update(
    id: string,
    recipeData: Partial<Recipe> | Partial<Record<keyof Recipe, unknown>>
  ) {
    loading.value = true
    error.value = null

    // Use PATCH for partial updates to preserve ingredients
    const response = await api.patch<Recipe>(`/recipes/${id}`, recipeData)

    if (response.error.value) {
      error.value = response.error.value
      loading.value = false
      return { data: null, error }
    }

    // Update local list
    if (response.data.value) {
      const normalized = normalizeRecipePayload(response.data.value)
      const index = recipes.value.findIndex((r) => r.id === id)
      if (index !== -1) {
        recipes.value[index] = normalized
      }
      currentRecipe.value = normalized
    }

    loading.value = false
    return { data: response.data, error }
  }

  /**
   * Full update existing recipe (replaces all data including ingredients)
   * Use this when you want to completely replace recipe data
   */
  async function replace(id: string, recipeData: Recipe) {
    loading.value = true
    error.value = null

    const response = await api.put<Recipe>(`/recipes/${id}`, recipeData)

    if (response.error.value) {
      error.value = response.error.value
      loading.value = false
      return { data: null, error }
    }

    // Update local list
    if (response.data.value) {
      const normalized = normalizeRecipePayload(response.data.value)
      const index = recipes.value.findIndex((r) => r.id === id)
      if (index !== -1) {
        recipes.value[index] = normalized
      }
      currentRecipe.value = normalized
    }

    loading.value = false
    return { data: response.data, error }
  }

  /**
   * Delete recipe
   */
  async function remove(id: string) {
    loading.value = true
    error.value = null

    const response = await api.delete(`/recipes/${id}`)

    if (response.error.value) {
      error.value = response.error.value
      loading.value = false
      return { success: false, error }
    }

    // Remove from local list
    recipes.value = recipes.value.filter((r) => r.id !== id)
    if (currentRecipe.value?.id === id) {
      currentRecipe.value = null
    }

    loading.value = false
    return { success: true, error: null }
  }

  // Force a refetch of the shared list (e.g. after a mutation elsewhere).
  const refresh = () => fetchAll()

  // -- The recipe page's own requests (#5) ------------------------------------
  //
  // Moved out of `pages/recipes/[id]/index.vue` with the requests unchanged.
  // They go through `$fetch` as they did there, so a failure still rejects
  // with ofetch's error, whose `data.detail` the page's toasts read; none of
  // them touches the shared state above.

  /** Delete a recipe. */
  const deleteRecipe = (id: string) =>
    $fetch(buildUrl(`/recipes/${id}`), { method: 'DELETE' })

  /** Copy a recipe (#375). Resolves the copy. */
  const cloneRecipe = (id: string) =>
    $fetch<Recipe>(buildUrl(`/recipes/${id}/clone`), {
      method: 'POST',
    })

  /** Link one of a recipe's ingredients to a stock item. */
  const linkIngredient = (
    recipeId: string,
    kind: RecipeIngredientKind,
    ingredientId: number,
    stockItemId: number
  ) =>
    $fetch(
      buildUrl(`/recipes/${recipeId}/ingredients/${kind}/${ingredientId}/link`),
      {
        method: 'PUT',
        body: { stock_item_id: stockItemId },
      }
    )

  /**
   * Every recipe as the backend sends it, for the new-batch form's recipe
   * picker. Leaves the shared `recipes` cache alone and does not normalise
   * the rows; rejects with an `ApiError` on a non-2xx answer and with fetch's
   * own error when there is no answer (#5).
   */
  const listRecipes = <T = Recipe>() =>
    requestApiJson<T[]>(buildUrl('/recipes'), {
      method: 'GET',
      headers: {
        Accept: 'application/json',
      },
    })

  /** Remove the stock item link of one of a recipe's ingredients. */
  const unlinkIngredient = (
    recipeId: string,
    kind: RecipeIngredientKind,
    ingredientId: number
  ) =>
    $fetch(
      buildUrl(`/recipes/${recipeId}/ingredients/${kind}/${ingredientId}/link`),
      { method: 'DELETE' }
    )

  return {
    recipes,
    currentRecipe,
    loading,
    error,
    fetchAll,
    fetchOne,
    create,
    update,
    replace,
    remove,
    refresh,

    // The recipe pages' own requests (#5)
    listRecipes,
    deleteRecipe,
    cloneRecipe,
    linkIngredient,
    unlinkIngredient,
  }
}
