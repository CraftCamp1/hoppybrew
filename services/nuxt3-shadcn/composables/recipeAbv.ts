/**
 * Which ABV a recipe is shown with.
 *
 * A recipe carries two: `abv`, the figure the recipe itself states, and
 * `est_abv`, the one estimated from its gravities. The recipe page showed
 * `abv` and fell back to `est_abv`; the recipe list did it the other way
 * round, so a recipe whose two figures differ had one strength in the list
 * and another when opened. Both now ask here, in the recipe page's order.
 *
 * Told apart by presence, not truthiness (#422): a stored 0 is a value and is
 * returned; only a missing `abv` falls through to `est_abv`. Null when the
 * recipe has neither.
 */
export function recipeDisplayAbv(
  recipe:
    | { abv?: number | null; est_abv?: number | null }
    | null
    | undefined
): number | null {
  return recipe?.abv ?? recipe?.est_abv ?? null
}
