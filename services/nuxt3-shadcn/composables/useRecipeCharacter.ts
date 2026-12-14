/**
 * Detect distinctive "character" signals from a recipe's ingredients that the
 * numeric vitals (OG/FG/ABV/IBU/colour) cannot capture — sour, roast, smoke.
 *
 * These are exactly the traits that separate otherwise numerically-identical
 * styles (a sour Flanders Red vs a clean American Amber). The backend's
 * /beer-styles/match-detailed endpoint takes the detected signals via
 * `character_signals` and cross-checks them against each style's own character,
 * demoting contradictions.
 *
 * Detection is deliberately conservative / high-precision:
 * - sour is read only from CULTURES (yeast + misc), never fermentables, so a
 *   milk stout's "lactose" can't be mistaken for "lactobacillus".
 * - roast is read from fermentable NAMES only (unit-agnostic, avoids treating a
 *   dark crystal/caramel malt as roasted).
 */

/** The ingredient fields read for signals; values may be any type, as stored. */
type CharacterField = 'name' | 'laboratory' | 'product_id' | 'use_for'
type Ingredient = Partial<Record<CharacterField, unknown>>

interface RecipeLike {
  fermentables?: Ingredient[]
  hops?: Ingredient[]
  yeasts?: Ingredient[]
  miscs?: Ingredient[]
}

// Cultures that make a beer sour/funky. Bare "lacto" is intentionally excluded
// (it matches "lactose"); "lactobacillus" is the unambiguous token.
const SOUR_TERMS = [
  'brett', 'lactobacillus', 'pediococcus', 'roeselare', 'lambic', 'gueuze',
  'geuze', 'gose', 'sour', 'wild', 'flanders', 'berliner', 'funk',
]

// Roasted grains. Crystal/caramel malts are NOT roast and don't match these.
const ROAST_NAME_TERMS = [
  'roast', 'black malt', 'black patent', 'chocolate malt', 'carafa',
  'roasted barley',
]

const SMOKE_TERMS = ['smoke', 'smoked', 'rauch', 'peat', 'beechwood', 'cherrywood', 'mesquite']

function joinFields(items: Ingredient[], fields: CharacterField[]): string {
  return items
    .map((i) => fields.map((f) => String(i?.[f] ?? '')).join(' '))
    .join(' ')
    .toLowerCase()
}

/** Returns the sorted set of detected character signals, e.g. `['sour']`. */
export function detectRecipeCharacter(recipe: RecipeLike | null | undefined): string[] {
  const signals = new Set<string>()
  if (!recipe) return []

  const yeasts = recipe.yeasts ?? []
  const miscs = recipe.miscs ?? []
  const fermentables = recipe.fermentables ?? []

  // sour: cultures only (yeast + misc name/lab/product/use_for)
  const cultureText = joinFields(
    [...yeasts, ...miscs],
    ['name', 'laboratory', 'product_id', 'use_for'],
  )
  if (SOUR_TERMS.some((t) => cultureText.includes(t))) signals.add('sour')

  // roast: fermentable names only
  const grainText = joinFields(fermentables, ['name'])
  if (ROAST_NAME_TERMS.some((t) => grainText.includes(t))) signals.add('roast')

  // smoke: fermentable + misc names
  const smokeText = joinFields([...fermentables, ...miscs], ['name'])
  if (SMOKE_TERMS.some((t) => smokeText.includes(t))) signals.add('smoke')

  return [...signals].sort()
}

export default function useRecipeCharacter() {
  return { detectRecipeCharacter }
}
