/**
 * The style chart's pure parts: which guideline it shows, the bar for a range,
 * the scale of the two columns, which recipe belongs to which style, and the
 * rows by family.
 *
 * What is drawn is the guideline's own range and nothing else. HoppyBrew has
 * no measurements of beers in a style, so there is no median and no spread. A
 * range that cannot be right (some imported rows end below where they start)
 * is treated as missing.
 *
 * Nothing here touches Vue or the network.
 */
import { averageSrmColour, styleChartColour, styleSrmBounds } from '@/composables/beerStyleColour'
import { NO_COLOUR } from '@/lib/beerColor'
import { recipeDisplayAbv } from '@/composables/recipeAbv'
import { beverageHasFigure, beverageTypeOf, type BeverageType } from '@/lib/beverageTypes'
import { STYLE_FAMILIES, styleFamilyOf, styleKey, widerStyleKeys, type StyleFamily } from '@/lib/styleFamilies'
import type { BeerStyle } from '@/types/beer-style'
import type { Recipe } from '@/types/recipe'
import type { SharedRecipeSummary } from '@/types/sharedRecipe'
import { tx } from '@/lib/translate'

/** A style as the API lists it: it always has an id. */
export type ListedStyle = BeerStyle & { id: number }

type Bound = number | null | undefined

// ── Ranges ────────────────────────────────────────────────────────────────────

export interface StyleRange {
  from: number
  /** Null for a range with no upper end ("8 and up"). */
  to: number | null
  /** The range in words, without a unit. */
  text: string
}

/** The range to draw, or null when the style has none or its numbers are the wrong way round. */
export function styleRange(min: Bound, max: Bound): StyleRange | null {
  if (min == null && max == null) return null
  if (min == null) return { from: 0, to: max as number, text: tx('up to {0}', [max]) }
  if (max == null) return { from: min, to: null, text: tx('{0} and up', [min]) }
  if (min > max) return null
  return { from: min, to: max, text: min === max ? `${min}` : `${min}–${max}` }
}

export const styleAbvRange = (style: BeerStyle): StyleRange | null => styleRange(style.abv_min, style.abv_max)

/** Null for a drink that has no bitterness (a cider), whatever the row holds. */
export const styleIbuRange = (style: BeerStyle): StyleRange | null =>
  beverageHasFigure(style.beverage_type, 'ibu') ? styleRange(style.ibu_min, style.ibu_max) : null

// ── Which guideline ───────────────────────────────────────────────────────────

/**
 * The guideline to use for each drink while no source is chosen: the one with
 * the most styles that have numbers. One each, because most styles are in
 * every guideline and would be drawn three times.
 */
export function defaultSources(styles: readonly BeerStyle[]): Map<BeverageType, number | null> {
  const counts = new Map<BeverageType, Map<number | null, number>>()
  for (const style of styles) {
    const drink = beverageTypeOf(style.beverage_type)
    const ofDrink = counts.get(drink) ?? new Map<number | null, number>()
    const source = style.guideline_source_id ?? null
    const drawable = styleAbvRange(style) || styleIbuRange(style) ? 1 : 0
    ofDrink.set(source, (ofDrink.get(source) ?? 0) + drawable)
    counts.set(drink, ofDrink)
  }
  return new Map([...counts].map(([drink, ofDrink]) => [drink, [...ofDrink].reduce((best, next) => (next[1] > best[1] ? next : best))[0]]))
}

const fromSources = (styles: readonly BeerStyle[], sources: Map<BeverageType, number | null>): BeerStyle[] =>
  styles.filter((style) => sources.get(beverageTypeOf(style.beverage_type)) === (style.guideline_source_id ?? null))

/**
 * The styles to draw: all of `shown` when a source is chosen, else those of
 * the default guidelines. A search that only hits another guideline still
 * finds something: the default is then taken from the hits.
 */
export function chartStyles(shown: readonly BeerStyle[], all: readonly BeerStyle[], sourceChosen: boolean): BeerStyle[] {
  if (sourceChosen) return [...shown]
  const picked = fromSources(shown, defaultSources(all))
  return picked.length > 0 ? picked : fromSources(shown, defaultSources(shown))
}

/** Each style once, where several guidelines have it: the default guideline's row, else the first. */
export function uniqueStyles(styles: readonly BeerStyle[]): BeerStyle[] {
  const preferred = fromSources(styles, defaultSources(styles))
  const byKey = new Map<string, BeerStyle>()
  for (const style of [...preferred, ...styles]) {
    const key = `${beverageTypeOf(style.beverage_type)}:${styleKey(style.name)}`
    if (!byKey.has(key)) byKey.set(key, style)
  }
  return [...byKey.values()].sort((a, b) => a.name.localeCompare(b.name))
}

// ── Recipes ───────────────────────────────────────────────────────────────────

/** One recipe on the chart and in "Find by taste": the brewer's own or a shared one. */
export interface StyleRecipe {
  key: string
  name: string
  mine: boolean
  /** The recipe's own page. */
  to: string
  abv: number | null
  ibu: number | null
  beverageType: BeverageType
  styleId: number | null
  styleName: string
}

/** The brewer's recipes that name a style. A strength of 0 is a recipe with nothing in it yet. */
export function ownStyleRecipes(recipes: readonly Recipe[]): StyleRecipe[] {
  return recipes
    .map((recipe) => ({
      key: `mine-${recipe.id}`,
      name: recipe.name,
      mine: true,
      to: `/recipes/${recipe.id}`,
      abv: recipeDisplayAbv(recipe) || null,
      ibu: beverageHasFigure(recipe.beverage_type, 'ibu') ? (recipe.ibu ?? null) : null,
      beverageType: beverageTypeOf(recipe.beverage_type),
      styleId: recipe.style_id ?? null,
      styleName: (typeof recipe.style === 'object' ? recipe.style?.name : recipe.style) ?? '',
    }))
    .filter((recipe) => recipe.styleId !== null || recipe.styleName !== '')
}

/** The shared recipes that name a style. */
export function sharedStyleRecipes(recipes: readonly SharedRecipeSummary[]): StyleRecipe[] {
  return recipes
    .filter((recipe) => recipe.style?.name)
    .map((recipe) => ({
      key: `shared-${recipe.slug}`,
      name: recipe.name,
      mine: false,
      to: `/library/recipes/${recipe.slug}`,
      abv: recipe.abv_percent || null,
      ibu: beverageHasFigure(recipe.beverage_type, 'ibu') ? (recipe.ibu ?? null) : null,
      beverageType: beverageTypeOf(recipe.beverage_type),
      styleId: null,
      styleName: recipe.style?.name ?? '',
    }))
}

/**
 * The recipes of each style, by style id.
 *
 * A recipe goes to the style it is linked to; when that one is not among
 * `styles`, to the one with the same name in another guideline
 * (`styleKey`); and only when there is none, to the wider style it is one
 * kind of. With no sure match it goes nowhere.
 */
export function recipesByStyle(styles: readonly BeerStyle[], recipes: readonly StyleRecipe[]): Map<number, StyleRecipe[]> {
  const ids = new Set(styles.map((style) => style.id))
  const byKey = new Map<string, number[]>()
  for (const style of styles) {
    if (style.id === undefined) continue
    const key = `${beverageTypeOf(style.beverage_type)}:${styleKey(style.name)}`
    byKey.set(key, [...(byKey.get(key) ?? []), style.id])
  }
  const found = new Map<number, StyleRecipe[]>()
  for (const recipe of recipes) {
    const own = styleKey(recipe.styleName)
    const targets =
      recipe.styleId !== null && ids.has(recipe.styleId)
        ? [recipe.styleId]
        : [own, ...widerStyleKeys(own)].map((key) => byKey.get(`${recipe.beverageType}:${key}`)).find((hit) => hit)
    for (const id of targets ?? []) found.set(id, [...(found.get(id) ?? []), recipe])
  }
  return found
}

/** The shared recipes among these by the style name they carry, which is what Shared Recipes filters by. */
export function sharedStyleLinks(recipes: readonly StyleRecipe[]): { style: string; count: number; to: { path: string; query: { style: string } } }[] {
  const counts = new Map<string, number>()
  for (const recipe of recipes) if (!recipe.mine) counts.set(recipe.styleName, (counts.get(recipe.styleName) ?? 0) + 1)
  return [...counts].map(([style, count]) => ({ style, count, to: { path: '/library/recipes', query: { style } } }))
}

/** A recipe's own numbers in words: "6.4 %, 61 IBU". */
export const recipeFigures = (recipe: StyleRecipe): string =>
  [recipe.abv === null ? '' : `${Number(recipe.abv.toFixed(1))} %`, recipe.ibu === null ? '' : `${Math.round(recipe.ibu)} IBU`].filter(Boolean).join(', ')

// ── Scale ─────────────────────────────────────────────────────────────────────

export interface ChartScale {
  max: number
  ticks: number[]
}

/** A scale from 0 in steps of `step` that holds every range and at least `floor`. */
function scaleFor(ranges: (StyleRange | null)[], step: number, floor: number): ChartScale {
  const highest = Math.max(floor, ...ranges.map((range) => range?.to ?? range?.from ?? 0))
  const steps = Math.ceil(highest / step)
  return { max: steps * step, ticks: Array.from({ length: steps + 1 }, (_, i) => i * step) }
}

/**
 * The two scales. Made from every style there is, so they stay put while the
 * list is filtered, and from the styles alone: one odd recipe must not squeeze
 * every bar. A recipe past the end sits at the edge with an arrow.
 */
export function chartScales(styles: readonly BeerStyle[]): { abv: ChartScale; ibu: ChartScale } {
  return { abv: scaleFor(styles.map(styleAbvRange), 4, 12), ibu: scaleFor(styles.map(styleIbuRange), 25, 100) }
}

/** Where a value sits on a scale, in percent; a value past the end sits at the end. */
export const onScale = (value: number, scale: ChartScale): number => (Math.min(Math.max(value, 0), scale.max) / scale.max) * 100

// ── Markers ───────────────────────────────────────────────────────────────────

export interface ChartMarker {
  recipe: StyleRecipe
  value: number
  /** Percent of the scale. */
  at: number
  /** Past the end of the scale, so it is drawn at the edge. */
  beyond: boolean
  /** -1, 1 or 0: on the bar's upper edge, its lower edge or its middle. */
  lane: number
}

/** Markers closer together than this many percent go to different lanes. */
const LANE_GAP = 5
/** The middle comes last: a mark there can hide a narrow bar. */
const LANES = [-1, 1, 0]

/** One figure's markers of a row, from low to high, spread over three lanes. */
export function chartMarkers(recipes: readonly StyleRecipe[], figure: 'abv' | 'ibu', scale: ChartScale): ChartMarker[] {
  const lastInLane = new Map<number, number>()
  return recipes
    .flatMap((recipe) => (recipe[figure] === null ? [] : [{ recipe, value: recipe[figure] as number }]))
    .sort((a, b) => a.value - b.value)
    .map(({ recipe, value }) => {
      const at = onScale(value, scale)
      const gap = (lane: number) => at - (lastInLane.get(lane) ?? -Infinity)
      const lane = LANES.find((candidate) => gap(candidate) >= LANE_GAP) ?? LANES.reduce((widest, next) => (gap(next) > gap(widest) ? next : widest))
      lastInLane.set(lane, at)
      return { recipe, value, at, beyond: value > scale.max, lane }
    })
}

// ── Rows ──────────────────────────────────────────────────────────────────────

export interface StyleChartRowData {
  style: ListedStyle
  abv: StyleRange | null
  ibu: StyleRange | null
  /** The style's beer colour, or null for one with no single colour. */
  colour: string | null
  recipes: StyleRecipe[]
}

export interface StyleChartGroupData {
  family: StyleFamily
  /** The middle colour of the family's styles, for the glass in its heading. */
  glassColour: string
  rows: StyleChartRowData[]
  /** Styles the guideline gives no usable numbers for: named under the rows, not drawn. */
  withoutNumbers: ListedStyle[]
}

/** The colour halfway through the family's styles, pale to dark. */
function familyColour(styles: BeerStyle[]): string {
  const known = styles
    .filter((style) => styleChartColour(style) !== null)
    .sort((a, b) => (styleSrmBounds(a).minSrm ?? 0) - (styleSrmBounds(b).minSrm ?? 0))
  const middle = known[Math.floor(known.length / 2)]
  return middle ? averageSrmColour(middle) : NO_COLOUR
}

/** The chart: a group for each family that has a style, each in the order the styles came in. */
export function chartGroups(styles: readonly BeerStyle[], recipes: readonly StyleRecipe[]): StyleChartGroupData[] {
  const listed = styles.filter((style): style is ListedStyle => style.id !== undefined)
  const matched = recipesByStyle(listed, recipes)
  return STYLE_FAMILIES.map((family) => {
    const ofFamily = listed.filter((style) => styleFamilyOf(style) === family.key)
    const rows = ofFamily.map((style) => ({
      style,
      abv: styleAbvRange(style),
      ibu: styleIbuRange(style),
      colour: beverageHasFigure(style.beverage_type, 'colour') ? styleChartColour(style) : null,
      recipes: matched.get(style.id) ?? [],
    }))
    const hasNumbers = (row: StyleChartRowData) => row.abv !== null || row.ibu !== null
    return {
      family,
      glassColour: familyColour(ofFamily),
      rows: rows.filter((row) => hasNumbers(row) || row.recipes.length > 0),
      withoutNumbers: rows.filter((row) => !hasNumbers(row) && row.recipes.length === 0).map((row) => row.style),
    }
  }).filter((group) => group.rows.length + group.withoutNumbers.length > 0)
}
