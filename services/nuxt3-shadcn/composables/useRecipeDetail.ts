/**
 * State and actions of the recipe page (pages/recipes/[id]/index.vue): the
 * recipe, view or edit mode with the edit form, the read-only brewed snapshot,
 * Start Batch, Clone, Delete, the owner, the scaling sheet, the image dialog
 * (useRecipeImageDialog) and the stock links (useRecipeStockLinks).
 *
 * Everything lives on the page, so nothing is lost when a card or a dialog
 * unmounts. Extracted from pages/recipes/[id]/index.vue (#66); the pure parts
 * are in recipeDetail.ts.
 */
import { fromServer } from '@/lib/translateServer'
import { computed, onMounted, ref } from 'vue'
import { calendarDay } from '~/composables/calendarDay'
import {
  brewedSnapshotBatchLabel,
  emptyRecipeEditForm,
  recipeEditFormFrom,
  recipeEditPatch,
  recipeEditStyleId,
  recipeStartBatchBody,
  recipeStartBatchPrefill,
  type RecipeEditForm,
} from '~/composables/recipeDetail'
import { useBatches } from '~/composables/useBatches'
import { detectRecipeCharacter } from '~/composables/useRecipeCharacter'
import { useRecipeImageDialog } from '~/composables/useRecipeImageDialog'
import { normalizeRecipePayload } from '~/composables/useRecipes'
import { useRecipeStockLinks, type RecipeDetailToast } from '~/composables/useRecipeStockLinks'
import type { Recipe } from '~/types/recipe'
import { tx } from '@/lib/translate'

export function useRecipeDetail() {
  const route = useRoute()
  const router = useRouter()
  const toast = (useNuxtApp() as unknown as { $toast?: RecipeDetailToast }).$toast
  const {
    fetchOne,
    update,
    loading: recipeLoading,
    error: recipeError,
    deleteRecipe: requestDelete,
    cloneRecipe: requestClone,
    linkIngredient,
    unlinkIngredient,
  } = useRecipes()
  const { startBatch } = useBatches()

  const recipeId = route.params.id as string
  const recipe = ref<Recipe | null>(null)
  const isLoading = computed(() => recipeLoading.value)

  const stockLinks = useRecipeStockLinks({
    recipeId,
    recipe,
    linkIngredient,
    unlinkIngredient,
    toast,
  })
  const image = useRecipeImageDialog({ recipe, update, toast })

  // Mode: 'view' or 'edit'.
  //
  // `?edit=1` starts in edit mode (#419). This card is the app's only recipe
  // editor now -- the stub at `/recipes/{id}/edit` is gone, and both of the
  // recipe list's "Edit" controls come here with that query instead. A query
  // parameter rather than a second route so there is one page, one editor, and
  // the URL still says which mode it is in (shareable, and survives a reload).
  const mode = ref<'view' | 'edit'>(route.query.edit ? 'edit' : 'view')

  // A brewed snapshot (#552): the frozen copy a batch was brewed from, reached
  // from the batch page's "View Recipe". The API refuses every write to it with
  // a 409 since #545, so the page shows it read-only -- no Edit, no stock links,
  // no image or owner change, no Delete -- under a banner that links back to the
  // batch and to the recipe it came from. Clone and Scale stay: Clone makes an
  // ordinary recipe of it, and the scaling sheet already explains why it will
  // not apply to a snapshot.
  const isSnapshot = computed(() => !!recipe.value?.is_batch)

  // Who may change it (#638). A viewer reads a recipe and changes nothing:
  // the API refuses every write with a 403 (`require_writer_unless_read`), so
  // the page does not offer them -- no actions menu (Start Batch, Edit, Clone,
  // Scale, Delete), no image change, no edit mode even from `?edit=1`.
  // `canWrite` waits for `/auth/me`, so a viewer is never shown the menu for a
  // moment; with auth off nobody is read-only (`isReadOnlyUser`).
  const {
    isAdmin,
    readOnly,
    loaded: userLoaded,
    load: loadCurrentUser,
  } = useCurrentUser()
  const canWrite = computed(() => userLoaded.value && !readOnly.value)

  const isEditMode = computed(
    () => mode.value === 'edit' && !isSnapshot.value && !readOnly.value
  )
  const snapshotBatchLabel = computed(() => brewedSnapshotBatchLabel(recipe.value?.brewed_batch))
  // Brew day takes the snapshot again from the batch's ingredients, once
  // (#586), so while its batch is in planning the page is the plan, not the brew.
  const snapshotIsPlan = computed(() => recipe.value?.brewed_batch?.status === 'planning')

  // Delete confirmation dialog
  const deleteDialogOpen = ref(false)

  // Form for edit mode.
  //
  // `description` and `source` are gone (#416). They were two more boxes that
  // accepted what you typed and threw it away, one step worse than #413's
  // `style`: that one was at least sent and dropped by pydantic, while these two
  // were never sent at all -- `saveRecipeChanges` has never listed them -- and
  // there is nowhere for them to go. `recipes` has no `description` and no
  // `source` column (checked against the live dump), `RecipeBase`/`RecipePatch`
  // declare neither, and with `extra="forbid"` on `RecipePatch` since T9 sending
  // them would now be a 422. Removing the boxes rather than adding the columns is
  // what the issue settled on; `notes` already exists and is saved, and was most
  // of what the Description box was for.
  const form = ref<RecipeEditForm>(emptyRecipeEditForm())

  // The Style box used to be free text bound to `form.style`, and
  // `saveRecipeChanges` sent it as a key called `style`. `RecipePatch` has no
  // such key -- a recipe is linked to a style by `style_id`, and `style` is the
  // relationship the backend resolves from it -- so pydantic dropped the key, the
  // `setattr` loop never saw it, the request answered 200 and the box was back to
  // the old style on the next load (GitHub #413).
  //
  // Now the same picker the new-recipe form got in #371, writing `style_id`. A
  // string because that is what `<select>` binds; converted on the way out.
  // Empty means "no style", which is sent as null here rather than left out:
  // unlike creating a recipe, clearing the style of one that has one is
  // something a brewer can mean, and `recipes.style_id` is nullable.
  const styleId = ref<string>('')

  // Distinctive character (sour/roast/smoke) detected from the recipe's
  // ingredients — feeds the style-match cross-check so numeric twins separate.
  const recipeCharacter = computed(() => detectRecipeCharacter(recipe.value))

  /**
   * Read the recipe from the API and put it on the page.
   *
   * Extracted from `onMounted` so the scaling sheet can ask for the same reload
   * after it has rewritten every amount (#452). Re-reading rather than patching
   * locally is deliberate: the server also recomputes IBU and colour as part of
   * the scale, so inventing the new state here would be a second definition of
   * what a scaled recipe is.
   */
  async function loadRecipe() {
    const result = await fetchOne(recipeId)
    if (result.data.value) {
      const normalized = normalizeRecipePayload(result.data.value)
      recipe.value = normalized
      image.imageUrlInput.value = normalized.image_url || ''
      syncFormFromRecipe(normalized)
      // `?edit=1` on a snapshot (an old link, or typed) opens it read-only.
      if (normalized.is_batch && mode.value === 'edit') {
        mode.value = 'view'
        syncEditQuery(false)
      }
      await stockLinks.refreshLinkedInventoryItems()
    } else if (result.error.value) {
      console.error('Failed to load recipe:', result.error.value)
    }
  }

  // Load recipe on mount. The identity is usually cached already (the
  // sidebar asked); this only makes sure the menu is not waiting on it.
  onMounted(() => {
    loadCurrentUser()
    return loadRecipe()
  })

  // The scaling sheet (#452), opened from the recipe actions menu.
  const scaleSheetOpen = ref(false)

  // Who the recipe belongs to (#444). The control that calls this is only
  // rendered for an admin (`isAdmin`, above), and `require_admin` refuses it
  // again on the server.
  const { setRecipeOwner } = useOwner()

  async function assignOwner(ownerId: number | null) {
    const updated = await setRecipeOwner(recipeId, ownerId)
    // Re-read from the response rather than patching `owner_id` locally: the
    // server also sends back the resolved `owner`, which is the thing the badge
    // prints, and inventing it here would be a second definition of the name.
    if (updated) recipe.value = normalizeRecipePayload(updated)
  }

  function syncFormFromRecipe(r: Recipe) {
    styleId.value = recipeEditStyleId(r)
    form.value = recipeEditFormFrom(r)
  }

  /** Keep `?edit=1` in step with the mode, so a reload stays where it was. */
  function syncEditQuery(editing: boolean) {
    const wanted = editing ? '1' : undefined
    if ((route.query.edit ?? undefined) === wanted) return
    const query = { ...route.query }
    if (editing) query.edit = '1'
    else delete query.edit
    // `replace` so leaving edit mode does not add a history entry the Back
    // button has to be pressed through twice.
    router.replace({ path: route.path, query })
  }

  // Toggle mode
  function toggleMode() {
    if (isEditMode.value) {
      // Cancel edit - restore form from recipe
      if (recipe.value) {
        syncFormFromRecipe(recipe.value)
      }
    }
    mode.value = isEditMode.value ? 'view' : 'edit'
    syncEditQuery(isEditMode.value)
  }

  // Create batch directly and navigate to planning phase
  async function startBatchFromRecipe() {
    if (!recipe.value) return

    try {
      // Create batch directly via API
      const createdBatch = await startBatch(
        recipeStartBatchBody(recipe.value, recipeId, calendarDay(new Date())!)
      )

      // Navigate directly to batch detail (planning phase)
      router.push(`/batches/${createdBatch.id}`)
    } catch (error) {
      console.error('Failed to create batch:', error)
      // Refused for who is asking (a viewer's 403, an expired sign-in's 401):
      // say so and stay. The new-batch form would only be refused again on
      // its Save (#638: it used to open anyway).
      const refused = error as { status?: number; statusCode?: number; data?: { detail?: unknown } }
      const status = refused?.status ?? refused?.statusCode
      if (status === 401 || status === 403) {
        const detail = typeof refused.data?.detail === 'string' ? fromServer(refused.data.detail) : ''
        toast?.error(detail ? tx('Could not start a batch: {0}', [detail]) : tx('Could not start a batch.'))
        return
      }
      // Anything else (e.g. a size the API will not take): the form, filled
      // in from the recipe, so it can be put right there.
      router.push({
        path: '/batches/newBatch',
        query: { prefill: JSON.stringify(recipeStartBatchPrefill(recipe.value, recipeId)) },
      })
    }
  }

  async function saveRecipeChanges() {
    if (!recipe.value) return
    const result = await update(
      String(recipe.value.id),
      recipeEditPatch(form.value, styleId.value)
    )
    if (!result.error.value && result.data?.value) {
      recipe.value = result.data.value
      mode.value = 'view'
      syncEditQuery(false)
    }
  }

  async function deleteRecipe() {
    if (!recipe.value) return

    try {
      await requestDelete(recipeId)
      deleteDialogOpen.value = false
      await router.push('/recipes')
    } catch (error) {
      console.error('Failed to delete recipe:', error)
      deleteDialogOpen.value = false
    }
  }

  /**
   * Copy this recipe and open the copy (#375).
   *
   * `buildUrl` (in `useRecipes().cloneRecipe`) is not decoration. Without it the POST goes to the Nuxt
   * app's own origin, and `asgi.py` routes everything outside `/api/**` to the
   * SPA -- so this used to get `index.html` back with a 200, read an `id` off an
   * HTML string, and navigate to `/recipes/undefined`. The backend now has the
   * route (`POST /recipes/{id}/clone`); it has to be asked on the API's origin.
   */
  async function cloneRecipe() {
    try {
      const cloned = await requestClone(recipeId)
      const normalized = normalizeRecipePayload(cloned)
      if (!normalized?.id) throw new Error(tx('The copy came back without an id'))
      toast?.success(tx('Copied to "{0}"', [normalized.name]))
      await router.push(`/recipes/${normalized.id}`)
    } catch (e: unknown) {
      const refused = e as { data?: { detail?: string }; message?: string } | null
      console.error('Failed to clone recipe:', e)
      toast?.error(fromServer(refused?.data?.detail || refused?.message || '') || tx('Failed to copy recipe'))
    }
  }

  return {
    recipe,
    recipeError,
    isLoading,
    isSnapshot,
    isEditMode,
    snapshotBatchLabel,
    snapshotIsPlan,
    deleteDialogOpen,
    form,
    styleId,
    recipeCharacter,
    loadRecipe,
    scaleSheetOpen,
    isAdmin,
    canWrite,
    assignOwner,
    toggleMode,
    startBatchFromRecipe,
    saveRecipeChanges,
    deleteRecipe,
    cloneRecipe,
    ...image,
    ...stockLinks,
  }
}
