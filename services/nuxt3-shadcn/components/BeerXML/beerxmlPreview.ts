/**
 * The recipe list on the BeerXML import page (pages/ImportXML.vue), read from
 * the file in the browser before anything is sent (#499).
 *
 * This used to be inline in the page, as `getElementsByTagName(TAG)[0]
 * .textContent` for every field. Any element a file left out threw inside the
 * FileReader callback, so the list stayed on "No recipe found." with no error
 * and nothing could be ticked. BeerXML 1.0 makes many elements optional --
 * a FERMENTABLE without NOTES is ordinary -- and the style's ABV_MIN, ABV_MAX,
 * NOTES and PROFILE were read the same way.
 *
 * Two rules here, both so a well-formed file is always listed:
 *
 * - every field is read through `text()`, which answers '' for a missing or
 *   empty element, required by the standard or not;
 * - fields are read from the record's own children, never from any
 *   descendant. `recipe.getElementsByTagName('NAME')[0]` is the first NAME
 *   anywhere inside the recipe, which is only the recipe's own if the file
 *   happens to put it before the first hop. BeerXML does not fix that order.
 *
 * The preview only needs to show what is in the file. What is imported is the
 * file itself, parsed again by the backend (`modules/beerxml_parser.py`).
 */

export interface PreviewHop {
  name: string
  alpha: string
  amount: string
  use: string
  time: string
  form: string
}

export interface PreviewFermentable {
  name: string
  type: string
  amount: string
  color: string
  notes: string
}

export interface PreviewMisc {
  name: string
  type: string
  use: string
  amount: string
  time: string
}

export interface PreviewYeast {
  name: string
  type: string
  form: string
  laboratory: string
  productId: string
}

export interface PreviewWater {
  name: string
  amount: string
  ph: string
  notes: string
}

export interface PreviewMashStep {
  name: string
  type: string
  stepTemp: string
  stepTime: string
  rampTime: string
  endTemp: string
}

export interface PreviewStyle {
  name: string
  OG: string
  FG: string
  IBU: string
  color: string
  ABV: string
  notes: string
  profile: string
}

export interface PreviewRecipe {
  /** Position of this RECIPE among the file's RECIPE elements. */
  xmlIndex: number
  name: string
  type: string
  brewer: string
  batchSize: string
  hop: PreviewHop[]
  fermentable: PreviewFermentable[]
  misc: PreviewMisc[]
  yeasts: PreviewYeast[]
  waters: PreviewWater[]
  mashSteps: PreviewMashStep[]
  styles: PreviewStyle[]
}

/** The element's own child elements called `tag`. */
const children = (parent: Element | null | undefined, tag: string): Element[] =>
  parent ? Array.from(parent.children).filter((child) => child.tagName === tag) : []

const child = (parent: Element | null | undefined, tag: string): Element | null =>
  children(parent, tag)[0] ?? null

/** Trimmed text of the element's own child `tag`, or '' when it is absent. */
export const text = (parent: Element | null | undefined, tag: string): string =>
  child(parent, tag)?.textContent?.trim() ?? ''

/**
 * The records of a BeerXML list: `<HOPS><HOP/>...</HOPS>` gives the HOPs.
 * A recipe without the wrapper, or with an empty one, has none.
 */
const records = (parent: Element | null | undefined, wrapper: string, tag: string): Element[] =>
  children(parent, wrapper).flatMap((list) => children(list, tag))

/** "min - max", just the one that is there, or '' when neither is. */
const range = (parent: Element, min: string, max: string): string => {
  const low = text(parent, min)
  const high = text(parent, max)
  if (low && high) return `${low} - ${high}`
  return low || high
}

const readHop = (hop: Element): PreviewHop => ({
  name: text(hop, 'NAME'),
  alpha: text(hop, 'ALPHA'),
  amount: text(hop, 'AMOUNT'),
  use: text(hop, 'USE'),
  time: text(hop, 'TIME'),
  form: text(hop, 'FORM'),
})

const readFermentable = (fermentable: Element): PreviewFermentable => ({
  name: text(fermentable, 'NAME'),
  type: text(fermentable, 'TYPE'),
  amount: text(fermentable, 'AMOUNT'),
  color: text(fermentable, 'COLOR'),
  notes: text(fermentable, 'NOTES'),
})

const readMisc = (misc: Element): PreviewMisc => ({
  name: text(misc, 'NAME'),
  type: text(misc, 'TYPE'),
  use: text(misc, 'USE'),
  amount: text(misc, 'AMOUNT'),
  time: text(misc, 'TIME'),
})

const readYeast = (yeast: Element): PreviewYeast => ({
  name: text(yeast, 'NAME'),
  type: text(yeast, 'TYPE'),
  form: text(yeast, 'FORM'),
  laboratory: text(yeast, 'LABORATORY'),
  productId: text(yeast, 'PRODUCT_ID'),
})

const readWater = (water: Element): PreviewWater => ({
  name: text(water, 'NAME'),
  amount: text(water, 'AMOUNT'),
  ph: text(water, 'PH'),
  notes: text(water, 'NOTES'),
})

const readMashStep = (step: Element): PreviewMashStep => ({
  name: text(step, 'NAME'),
  type: text(step, 'TYPE'),
  stepTemp: text(step, 'STEP_TEMP'),
  stepTime: text(step, 'STEP_TIME'),
  rampTime: text(step, 'RAMP_TIME'),
  endTemp: text(step, 'END_TEMP'),
})

const readStyle = (style: Element): PreviewStyle => ({
  name: text(style, 'NAME'),
  OG: range(style, 'OG_MIN', 'OG_MAX'),
  FG: range(style, 'FG_MIN', 'FG_MAX'),
  IBU: range(style, 'IBU_MIN', 'IBU_MAX'),
  color: range(style, 'COLOR_MIN', 'COLOR_MAX'),
  ABV: range(style, 'ABV_MIN', 'ABV_MAX'),
  notes: text(style, 'NOTES'),
  profile: text(style, 'PROFILE'),
})

/**
 * The file's RECIPE elements, in document order -- the same list, and so the
 * same indexes, that `parseBeerXmlPreview` numbers `xmlIndex` from.
 */
export const recipeElements = (doc: Document): Element[] =>
  Array.from(doc.getElementsByTagName('RECIPE'))

const readRecipe = (recipe: Element, xmlIndex: number): PreviewRecipe => ({
  xmlIndex,
  name: text(recipe, 'NAME'),
  type: text(recipe, 'TYPE'),
  brewer: text(recipe, 'BREWER'),
  batchSize: text(recipe, 'BATCH_SIZE'),
  hop: records(recipe, 'HOPS', 'HOP').map(readHop),
  fermentable: records(recipe, 'FERMENTABLES', 'FERMENTABLE').map(readFermentable),
  misc: records(recipe, 'MISCS', 'MISC').map(readMisc),
  yeasts: records(recipe, 'YEASTS', 'YEAST').map(readYeast),
  waters: records(recipe, 'WATERS', 'WATER').map(readWater),
  mashSteps: children(recipe, 'MASH')
    .flatMap((mash) => records(mash, 'MASH_STEPS', 'MASH_STEP'))
    .map(readMashStep),
  styles: children(recipe, 'STYLE').map(readStyle),
})

/**
 * Every RECIPE in a BeerXML document, for the preview list.
 *
 * Never throws for a missing element. A file that is not XML at all, or has
 * no RECIPE, gives an empty list -- the page's "No recipe found.".
 */
export function parseBeerXmlPreview(xml: string): PreviewRecipe[] {
  const doc = new DOMParser().parseFromString(xml, 'text/xml')
  return recipeElements(doc).map(readRecipe)
}
