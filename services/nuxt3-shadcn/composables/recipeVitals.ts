/**
 * The OG, FG and ABV a recipe is shown with, and whether each is an estimate.
 *
 * A recipe carries the brewer's own figures (`og`, `fg`, `abv`: typed in the
 * edit form or imported) and estimates (`est_og`, `est_fg`, `est_abv`). Since
 * 2.1.0 the server works the estimates out from the ingredients
 * (`modules/recipe_estimates.py`) whenever a malt, a yeast, the batch size or
 * the efficiency changes, so a recipe built in the app has them before it has
 * anything else. An imported recipe's estimates are the exporting program's
 * until one of those changes. The page shows the brewer's figure when there is
 * one and the estimate otherwise, labelled as one. Told apart by presence, not truthiness, as `recipeAbv` does.
 */
import { recipeDisplayAbv } from '@/composables/recipeAbv'
import type { Recipe } from '@/types/recipe'
import { tx } from '@/lib/translate'

export interface RecipeFigure {
  value: number | null
  /** True when `value` is an estimate rather than the recipe's own figure. */
  estimated: boolean
}

type VitalsRecipe = Pick<Recipe, 'og' | 'fg' | 'abv' | 'est_og' | 'est_fg' | 'est_abv'>

const present = (value: number | null | undefined): value is number =>
  typeof value === 'number' && Number.isFinite(value)

function figure(own: number | null | undefined, estimate: number | null | undefined): RecipeFigure {
  if (present(own)) return { value: own, estimated: false }
  if (present(estimate)) return { value: estimate, estimated: true }
  return { value: null, estimated: false }
}

export function recipeVitals(recipe: VitalsRecipe | null | undefined): {
  og: RecipeFigure
  fg: RecipeFigure
  abv: RecipeFigure
} {
  const og = figure(recipe?.og, recipe?.est_og)
  const fg = figure(recipe?.fg, recipe?.est_fg)
  const abv = figure(recipe?.abv, recipe?.est_abv)
  abv.value = recipeDisplayAbv(recipe) // the one ABV order, shared with the list
  // An ABV worked out from the recipe's own OG and FG is not an estimate.
  if (abv.estimated && !og.estimated && !fg.estimated && og.value !== null && fg.value !== null) {
    abv.estimated = false
  }
  return { og, fg, abv }
}

/** The tooltip of an "est." label. */
export const RECIPE_ESTIMATE_NOTE =
  tx('An estimate from the ingredients; the recipe states no figure of its own. Set one with Edit.')

/**
 * The text of an edit-form gravity box for the PATCH: `null` when empty (an
 * empty box unsets the figure; 0 would be refused), a number when it reads as
 * one, and otherwise the text as typed, so the server's 422 names the field
 * instead of a NaN quietly turning into `null`.
 */
export function gravityBoxValue(text: string | number | null | undefined): number | string | null {
  if (typeof text === 'number') return Number.isFinite(text) ? text : null
  const trimmed = (text ?? '').trim()
  if (trimmed === '') return null
  const n = Number(trimmed.replace(',', '.'))
  return Number.isFinite(n) ? n : trimmed
}
