/**
 * The stock items a recipe's ingredients are linked to (recipe page): the
 * linked item of every line, and link / unlink / "create new" for fermentables,
 * hops, yeasts and miscs.
 *
 * The four kinds were four copies of the same three handlers in
 * pages/recipes/[id]/index.vue; they are one implementation here, with the
 * requests, their order, the local updates and the toasts unchanged (#66).
 */
import { fromServer } from '@/lib/translateServer'
import { ref, type Ref } from 'vue'
import { useInventory } from '~/composables/useInventory'
import { recipeStockLinkPairs, type RecipeStockLinkRow } from '~/composables/recipeDetail'
import type { RecipeIngredientKind } from '~/composables/useRecipes'
import type { LinkedStockItem } from '~/types/inventory'
import type { Recipe } from '~/types/recipe'
import { tx } from '@/lib/translate'

/** The toast the recipe page reaches through `useNuxtApp().$toast`. */
export interface RecipeDetailToast {
  success: (message: string) => void
  error: (message: string) => void
}

/** What a refused request carries: ofetch's error, or a plain one. */
type RefusedRequest = { data?: { detail?: string }; message?: string } | null | undefined

type LinkedItems = Map<number, LinkedStockItem>

/** Where each kind's lines are on the recipe. */
const LINES: Record<RecipeIngredientKind, 'fermentables' | 'hops' | 'yeasts' | 'miscs'> = {
  fermentable: 'fermentables',
  hop: 'hops',
  yeast: 'yeasts',
  misc: 'miscs',
}

export interface RecipeStockLinksOptions {
  recipeId: string
  recipe: Ref<Recipe | null>
  linkIngredient: (
    recipeId: string,
    kind: RecipeIngredientKind,
    ingredientId: number,
    stockItemId: number
  ) => Promise<unknown>
  unlinkIngredient: (
    recipeId: string,
    kind: RecipeIngredientKind,
    ingredientId: number
  ) => Promise<unknown>
  toast?: RecipeDetailToast
}

export function useRecipeStockLinks(options: RecipeStockLinksOptions) {
  const { recipeId, recipe, linkIngredient, unlinkIngredient, toast } = options
  const { getStockItem, hasAnyStockItem } = useInventory()

  // Is there any stock to link an ingredient to? The blocks count their
  // "unlinked" lines only when there is: on an install without stock items
  // every ingredient picked from the library carried an orange "N unlinked"
  // badge that pointed at nothing (found in a fresh-install test). False until
  // known, so the badge does not flash; asked once per page, and true as soon
  // as a line is linked.
  const hasStock = ref(false)
  let stockChecked = false

  async function checkForStock() {
    if (stockChecked) return
    try {
      hasStock.value = await hasAnyStockItem()
      stockChecked = true
    } catch {
      // Unknown: leave the badge hidden and ask again on the next load.
      hasStock.value = false
    }
  }

  // Linked inventory item lookups (keyed by recipe-ingredient id)
  const linkedFermentables = ref<LinkedItems>(new Map())
  const linkedHops = ref<LinkedItems>(new Map())
  const linkedYeasts = ref<LinkedItems>(new Map())
  const linkedMiscs = ref<LinkedItems>(new Map())

  const linked: Record<RecipeIngredientKind, Ref<LinkedItems>> = {
    fermentable: linkedFermentables,
    hop: linkedHops,
    yeast: linkedYeasts,
    misc: linkedMiscs,
  }
  const kinds: RecipeIngredientKind[] = ['fermentable', 'hop', 'yeast', 'misc']

  const linesOf = (kind: RecipeIngredientKind) =>
    recipe.value?.[LINES[kind]] as RecipeStockLinkRow[] | undefined

  async function fetchStockItem(id: number) {
    return (await getStockItem(id)) as LinkedStockItem
  }

  /** Read the stock item of every linked line; a failed read leaves the line out. */
  async function refreshLinkedInventoryItems() {
    if (!recipe.value) return

    const maps = new Map<RecipeIngredientKind, LinkedItems>()
    const tasks: Promise<void>[] = []

    for (const kind of kinds) {
      const map: LinkedItems = new Map()
      maps.set(kind, map)
      for (const [ingredientId, linkId] of recipeStockLinkPairs(linesOf(kind))) {
        tasks.push(
          fetchStockItem(linkId)
            .then((item) => { map.set(ingredientId, item) })
            .catch((): undefined => undefined)
        )
      }
    }

    if (tasks.length) {
      hasStock.value = true
      stockChecked = true
    } else if (kinds.some((kind) => linesOf(kind)?.length)) {
      tasks.push(checkForStock())
    }

    await Promise.all(tasks)
    for (const kind of kinds) linked[kind].value = maps.get(kind)!
  }

  // Ingredient linking handlers (persisted)
  const linkHandler = (kind: RecipeIngredientKind) =>
    async (ingredientId: number, stockItemId: number) => {
      if (!linesOf(kind)) return
      try {
        await linkIngredient(recipeId, kind, ingredientId, stockItemId)

        const line = linesOf(kind)!.find(l => l.id === ingredientId)
        if (line) {
          line.stock_item_id = stockItemId
          hasStock.value = true
          stockChecked = true
          const item = await fetchStockItem(stockItemId)
          linked[kind].value.set(ingredientId, item)
          linked[kind].value = new Map(linked[kind].value)
        }
      } catch (e: unknown) {
        const refused = e as RefusedRequest
        console.error(`Failed to link ${kind}:`, e)
        toast?.error(fromServer(refused?.data?.detail || refused?.message || '') || tx('Failed to link {0}', [kind]))
      }
    }

  const unlinkHandler = (kind: RecipeIngredientKind) =>
    async (ingredientId: number) => {
      if (!linesOf(kind)) return
      try {
        await unlinkIngredient(recipeId, kind, ingredientId)

        const line = linesOf(kind)!.find(l => l.id === ingredientId)
        if (line) {
          line.stock_item_id = null
          linked[kind].value.delete(ingredientId)
          linked[kind].value = new Map(linked[kind].value)
        }
      } catch (e: unknown) {
        const refused = e as RefusedRequest
        console.error(`Failed to unlink ${kind}:`, e)
        toast?.error(fromServer(refused?.data?.detail || refused?.message || '') || tx('Failed to unlink {0}', [kind]))
      }
    }

  /** "Create new": the inventory page, filtered to the kind and the line's name. */
  const createNewHandler = (kind: RecipeIngredientKind) =>
    (line: { name?: string }) => {
      navigateTo({
        path: '/inventory/manage',
        query: { category: kind, search: line.name || '' },
      })
    }

  return {
    hasStock,
    linkedFermentables,
    linkedHops,
    linkedYeasts,
    linkedMiscs,
    refreshLinkedInventoryItems,
    handleFermentableLink: linkHandler('fermentable'),
    handleFermentableUnlink: unlinkHandler('fermentable'),
    handleCreateNewFermentable: createNewHandler('fermentable'),
    handleHopLink: linkHandler('hop'),
    handleHopUnlink: unlinkHandler('hop'),
    handleCreateNewHop: createNewHandler('hop'),
    handleYeastLink: linkHandler('yeast'),
    handleYeastUnlink: unlinkHandler('yeast'),
    handleCreateNewYeast: createNewHandler('yeast'),
    handleMiscLink: linkHandler('misc'),
    handleMiscUnlink: unlinkHandler('misc'),
    handleCreateNewMisc: createNewHandler('misc'),
  }
}
