/**
 * Add, edit and remove a recipe's ingredients on the recipe page, through
 * `POST/PUT/DELETE /recipes/{id}/ingredients/{hops|fermentables|yeasts|miscs}`.
 *
 * Until this, nothing in the app called those routes: a recipe that did not
 * come from a Brewfather or BeerXML import could not get an ingredient at all.
 *
 * One dialog serves the four kinds (`RecipeIngredientDialog.vue`); its form
 * and the rules that turn a form into a request body are in
 * `recipeIngredientEditor.ts`. After every change the page re-reads the
 * recipe (`reload`): the server recomputes the IBU and the colour when hops
 * or malts change (`recipe_service.refresh_ingredient_metrics`), so the page
 * shows its figures rather than working out a second set here.
 *
 * A refusal is shown in the dialog, which stays open with what was typed; a
 * refused removal is a toast. Successes are toasts.
 */
import { computed, ref, type Ref } from 'vue'
import { requestApiJson, useApi } from '@/composables/useApi'
import { useToast } from '@/composables/useToast'
import { useUserPreferences } from '@/composables/useUserPreferences'
import {
  INGREDIENT_NOUN,
  INGREDIENT_SEGMENT,
  emptyIngredientForm,
  ingredientFormError,
  ingredientFormFrom,
  ingredientPayload,
  libraryMatch,
  prefillFromLibrary,
  type IngredientForm,
  type IngredientKind,
  type IngredientRow,
  type LibraryEntry,
} from '@/composables/recipeIngredientEditor'

/** What `ConfirmDialog`'s `ask` takes (the fields this editor uses). */
export interface IngredientConfirmRequest {
  title: string
  description?: string
  confirmLabel?: string
}

/** A stored ingredient row as the blocks hand it over. */
type StoredRow = { id?: number; name?: string }

export interface RecipeIngredientEditorOptions {
  /** The recipe's id, read when a request is sent. */
  recipeId: () => string | number | undefined
  /** Re-read the recipe after a change. */
  reload: () => Promise<unknown>
  /** The page's in-app "Are you sure?" (`ConfirmDialog`'s `ask`). */
  confirm: (request: IngredientConfirmRequest) => Promise<boolean>
}

export function useRecipeIngredientEditor(options: RecipeIngredientEditorOptions) {
  const api = useApi()
  const toast = useToast()
  const { buildUrl } = useApiConfig()
  const { preferences } = useUserPreferences()
  const colourUnit = computed(() => preferences.value.colorUnit ?? 'ebc')

  const open = ref(false)
  const kind = ref<IngredientKind>('hop')
  /** The row being edited; null while adding. */
  const editing = ref<IngredientRow | null>(null)
  const form = ref<IngredientForm>(emptyIngredientForm('hop'))
  /** The form as it was opened, so an untouched box keeps the stored value. */
  let initialForm: IngredientForm | null = null
  const error = ref('')
  const saving = ref(false)

  // The ingredient library, per kind, read once when its dialog first opens.
  // A fresh install has an empty one, and a failed read is treated as empty:
  // the name box is free text either way and the library only suggests.
  const library: Record<IngredientKind, Ref<LibraryEntry[]>> = {
    fermentable: ref([]),
    hop: ref([]),
    yeast: ref([]),
    misc: ref([]),
  }
  const libraryLoaded = new Set<IngredientKind>()
  const libraryEntries = computed(() => library[kind.value].value)

  async function loadLibrary(of: IngredientKind) {
    if (libraryLoaded.has(of)) return
    try {
      const rows = await requestApiJson<LibraryEntry[]>(
        buildUrl(`/api/library/${INGREDIENT_SEGMENT[of]}?active_only=true&limit=500`)
      )
      library[of].value = Array.isArray(rows) ? rows.filter((r) => r && r.name) : []
      libraryLoaded.add(of)
    } catch {
      library[of].value = []
    }
  }

  function start(of: IngredientKind, row: IngredientRow | null) {
    kind.value = of
    editing.value = row
    form.value = row
      ? ingredientFormFrom(of, row, colourUnit.value)
      : emptyIngredientForm(of)
    initialForm = row ? { ...form.value } : null
    error.value = ''
    open.value = true
    loadLibrary(of)
  }

  const openAdd = (of: IngredientKind) => start(of, null)
  /** Any of the four row types (`RecipeHop`, ...); read as plain fields. */
  const openEdit = (of: IngredientKind, row: StoredRow) =>
    start(of, row as unknown as IngredientRow)

  /**
   * The name box changed. When it now names a library entry -- picked from
   * the suggestions or typed in full -- the entry's figures fill the form.
   */
  function onNameChange(name: string) {
    const entry = libraryMatch(libraryEntries.value, name)
    if (!entry) return
    form.value = prefillFromLibrary(kind.value, form.value, entry, colourUnit.value)
  }

  const base = () => `/recipes/${options.recipeId()}/ingredients/${INGREDIENT_SEGMENT[kind.value]}`

  async function save() {
    if (saving.value) return
    const problem = ingredientFormError(form.value)
    if (problem) {
      error.value = problem
      return
    }
    error.value = ''
    saving.value = true
    const body = ingredientPayload(
      kind.value,
      form.value,
      colourUnit.value,
      editing.value,
      initialForm
    )
    const row = editing.value
    const result = row?.id
      ? await api.put(`${base()}/${row.id}`, body, { toastOnError: false })
      : await api.post(base(), body, { toastOnError: false })
    saving.value = false
    if (result.error.value) {
      error.value = result.error.value
      return
    }
    open.value = false
    toast.success(row ? `Saved ${String(body.name)}` : `Added ${String(body.name)}`)
    await options.reload()
  }

  async function remove(of: IngredientKind, row: StoredRow) {
    if (!row.id) return
    const name = row.name || `this ${INGREDIENT_NOUN[of]}`
    const ok = await options.confirm({
      title: `Remove ${name}?`,
      description: 'It is taken out of this recipe. Batches already brewed from it keep it.',
      confirmLabel: 'Remove',
    })
    if (!ok) return
    const result = await api.delete(
      `/recipes/${options.recipeId()}/ingredients/${INGREDIENT_SEGMENT[of]}/${row.id}`,
      { toastOnError: false }
    )
    if (result.error.value) {
      toast.error(`${name} was not removed: ${result.error.value}`)
      return
    }
    toast.success(`Removed ${name}`)
    await options.reload()
  }

  return {
    ingredientDialogOpen: open,
    ingredientKind: kind,
    ingredientEditing: editing,
    ingredientForm: form,
    ingredientError: error,
    ingredientSaving: saving,
    ingredientLibrary: libraryEntries,
    colourUnit,
    openAddIngredient: openAdd,
    openEditIngredient: openEdit,
    onIngredientNameChange: onNameChange,
    saveIngredient: save,
    removeIngredient: remove,
  }
}
