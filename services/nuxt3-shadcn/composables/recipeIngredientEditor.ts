/**
 * The recipe page's ingredient editor, the pure part: what the dialog's form
 * holds for each kind of ingredient, how a stored row fills it, how it becomes
 * the body of `POST/PUT /recipes/{id}/ingredients/{segment}`, and how an entry
 * of the ingredient library prefills it.
 *
 * The state and the requests are in `useRecipeIngredientEditor.ts`.
 *
 * **A PUT replaces the whole row.** `recipe_service.update_ingredient` writes
 * every field of the schema, so a field the body leaves out is stored as NULL.
 * An edit therefore starts from the stored row (`WRITE_SCHEMA`: the fields the
 * write schema declares, nothing else, because it refuses an undeclared key with
 * a 422) and lays the form over it -- an imported hop keeps its origin, notes and
 * stock link when its amount is changed here.
 */
import { ebcToSrm, lovibondToSrm, storedColourIn, STORED_MALT_COLOUR_UNIT } from '@/lib/colour'
import type { ColorUnit } from '@/composables/userPreferences/options'
import type { RecipeIngredientKind } from '@/composables/useRecipes'
import { pickWriteFields, type WriteSchemaName } from '@/composables/writePayload'
import { JUICE_TYPE, brixToSg, isNonFermentableSweetener } from '@/lib/must'
import { FERMENTABLE_TYPES, MISC_TYPES, MISC_USES, YEAST_TYPES } from '@/lib/beverageTypes'
import { tx } from '@/lib/translate'

export type IngredientKind = RecipeIngredientKind

/** The URL segment of each kind: `/recipes/{id}/ingredients/{segment}`. */
export const INGREDIENT_SEGMENT: Record<IngredientKind, 'fermentables' | 'hops' | 'yeasts' | 'miscs'> = {
  fermentable: 'fermentables',
  hop: 'hops',
  yeast: 'yeasts',
  misc: 'miscs',
}

/** How a kind is named in a sentence ("Add hop"). */
export const INGREDIENT_NOUN: Record<IngredientKind, string> = {
  fermentable: tx('fermentable##noun'),
  hop: tx('hop'),
  yeast: tx('yeast'),
  misc: tx('misc'),
}

/**
 * The write schema of each kind, whose fields an edit keeps from the stored
 * row (`pickWriteFields`). `id`, `recipe_id` and whatever else the read schema
 * adds are not among them and are never sent. The lists are in
 * `writePayload.ts`, where a backend test holds them to the schemas.
 */
export const WRITE_SCHEMA: Record<IngredientKind, WriteSchemaName> = {
  fermentable: 'RecipeFermentableBase',
  hop: 'RecipeHopBase',
  yeast: 'RecipeYeastBase',
  misc: 'RecipeMiscBase',
}

/**
 * The choices the selects offer: the BeerXML words, which are what the
 * importers store and what the IBU code reads (`hop_use_kind`: "Boil",
 * "First Wort", "Whirlpool"; "Dry Hop" adds none). A stored value outside the
 * list is offered too (`withCurrent`), so opening an imported row never
 * changes it behind the brewer's back.
 *
 * The four lists that differ by drink (fermentable, yeast and misc types,
 * misc uses) are defined once, in `lib/beverageTypes.ts`, and passed on from
 * here under the names this file has always exported.
 */
export { FERMENTABLE_TYPES, MISC_TYPES, MISC_USES, YEAST_TYPES }
export const HOP_USES = ['Boil', 'First Wort', 'Whirlpool', 'Dry Hop']
export const HOP_FORMS = ['Pellet', 'Leaf', 'Plug', 'Cryo']
export const YEAST_FORMS = ['Dry', 'Liquid', 'Slant', 'Culture']
export const YEAST_UNITS = ['pkg', 'g']
export const MISC_UNITS = ['g', 'ml', 'items']
/** How a juice's gravity is typed: as specific gravity or in degrees Brix. */
export const GRAVITY_UNITS = ['SG', 'Brix'] as const

/**
 * What the recipe's beverage type changes in the editor
 * (`ingredients` in `lib/beverageTypes.ts`). Left out, the editor is the
 * beer editor it always was.
 */
export interface IngredientEditorOptions {
  /**
   * The fermentables are a must (`lib/must.ts`): a juice in litres with its
   * gravity and its two flags, anything else by weight with its sugar
   * content and "yeast does not ferment it".
   */
  must?: boolean
  /** The types the selects offer, where they differ from the lists above. */
  fermentableTypes?: readonly string[]
  miscTypes?: readonly string[]
  miscUses?: readonly string[]
  yeastTypes?: readonly string[]
}

/** `options`, plus `current` when it is set and not one of them. */
export function withCurrent(options: readonly string[], current: string): string[] {
  return current && !options.includes(current) ? [...options, current] : [...options]
}

/**
 * A box's value. Text as typed, or a number: Vue's `v-model` on an
 * `<input type="number">` hands back a number once something is typed in it.
 */
export type Box = string | number

/**
 * The dialog's form. Empty means "not given". Only the fields of the kind
 * being edited are shown and read.
 */
export interface IngredientForm {
  name: Box
  amount: Box
  /** Yeast and misc: what the amount counts (`YEAST_UNITS`, `MISC_UNITS`). */
  unit: string
  type: string
  /** Fermentable colour, in the brewer's colour unit (EBC or SRM). */
  colour: Box
  yield: Box
  potential: Box
  alpha: Box
  use: string
  form: string
  time: Box
  attenuation: Box
  /**
   * A fermentable of a must (`IngredientEditorOptions.must`). False on every
   * other form, which then writes none of the fields below.
   */
  must: boolean
  /** Juice: what `potential` was typed in (`GRAVITY_UNITS`). */
  gravityUnit: string
  /** Juice: heat treated. */
  pasteurised: boolean
  /** Juice: the label lists a preservative. */
  hasPreservatives: boolean
  /** A sweetener the yeast leaves alone. */
  notFermentable: boolean
}

/** A stored ingredient row as the recipe endpoint returns it. */
export type IngredientRow = Record<string, unknown> & { id?: number; name?: string }

export function emptyIngredientForm(
  kind: IngredientKind,
  options: IngredientEditorOptions = {}
): IngredientForm {
  const form: IngredientForm = {
    name: '',
    amount: '',
    unit: '',
    type: '',
    colour: '',
    yield: '',
    potential: '',
    alpha: '',
    use: '',
    form: '',
    time: '',
    attenuation: '',
    must: false,
    gravityUnit: 'SG',
    pasteurised: false,
    hasPreservatives: false,
    notFermentable: false,
  }
  if (kind === 'fermentable') form.type = 'Grain'
  if (kind === 'hop') Object.assign(form, { use: 'Boil', form: 'Pellet' })
  if (kind === 'yeast') Object.assign(form, { type: 'Ale', form: 'Dry', unit: 'pkg', amount: '1' })
  if (kind === 'misc') Object.assign(form, { type: 'Other', use: 'Boil', unit: 'g' })
  // The first of the beverage's own choices, where it has its own.
  if (kind === 'fermentable' && options.must) {
    Object.assign(form, { must: true, type: options.fermentableTypes?.[0] ?? JUICE_TYPE })
  }
  if (kind === 'yeast' && options.yeastTypes?.length) form.type = options.yeastTypes[0]
  if (kind === 'misc' && options.miscUses?.length) form.use = options.miscUses[0]
  return form
}

/** Whether a must fermentable of this type is measured in litres. */
export const isJuiceType = (type: string): boolean => type === JUICE_TYPE

const text = (value: unknown): string =>
  value === null || value === undefined ? '' : String(value)

/** A number for a box: rounded to `places`, without trailing zeros. */
const numberText = (value: unknown, places: number): string => {
  if (value === null || value === undefined || value === '') return ''
  const n = Number(value)
  if (!Number.isFinite(n)) return String(value)
  return String(Number(n.toFixed(places)))
}

/** The colour scale a brewer reads, from the stored value (SRM). */
export function colourForForm(stored: unknown, unit: ColorUnit): string {
  if (stored === null || stored === undefined || stored === '') return ''
  const srm = Number(stored)
  if (!Number.isFinite(srm)) return String(stored)
  return numberText(storedColourIn(srm, unit), 1)
}

/**
 * The unit a stored yeast or misc amount is in. The row has no unit column:
 * a misc's `display_amount` ("5 g", what Brewfather writes and what this
 * editor writes) says it when it can, `amount_is_weight` otherwise (a yeast's
 * `display_amount` is not returned by the API).
 */
export function amountUnitOf(kind: 'yeast' | 'misc', row: IngredientRow): string {
  const units = kind === 'yeast' ? YEAST_UNITS : MISC_UNITS
  const shown = /^\s*[\d.,]+\s*([a-zA-Z]+)\s*$/.exec(text(row.display_amount))
  if (shown) {
    const word = shown[1].toLowerCase()
    const unit = units.find((u) => u === word || `${u}s` === word || u === `${word}s`)
    if (unit) return unit
  }
  if (row.amount_is_weight === true) return 'g'
  return kind === 'yeast' ? 'pkg' : 'g'
}

/** The form filled from a stored row, colour in the brewer's unit. */
export function ingredientFormFrom(
  kind: IngredientKind,
  row: IngredientRow,
  colourUnit: ColorUnit,
  options: IngredientEditorOptions = {}
): IngredientForm {
  const form = emptyIngredientForm(kind, options)
  form.name = text(row.name)
  form.amount = numberText(row.amount, 3)
  form.type = text(row.type)
  if (kind === 'fermentable') {
    form.colour = colourForForm(row.color, colourUnit)
    form.yield = numberText(row.yield_, 1)
    form.potential = text(row.potential)
    form.pasteurised = row.pasteurised === true
    form.hasPreservatives = row.has_preservatives === true
    form.notFermentable = row.not_fermentable === true
  }
  if (kind === 'hop') {
    form.alpha = numberText(row.alpha, 2)
    form.use = text(row.use)
    form.form = text(row.form)
    form.time = numberText(row.time, 2)
  }
  if (kind === 'yeast') {
    form.form = text(row.form)
    form.attenuation = numberText(row.attenuation, 1)
    form.unit = amountUnitOf('yeast', row)
  }
  if (kind === 'misc') {
    form.use = text(row.use)
    form.time = numberText(row.time, 2)
    form.unit = amountUnitOf('misc', row)
  }
  return form
}

/**
 * A box's value for the body: `null` when empty, a number when it reads as
 * one. Anything else goes as typed, so the server's refusal names the field --
 * one definition of "valid", the backend's (the rule the new-recipe form and
 * the recipe editor settled on).
 */
function numberOrNull(value: Box): number | string | null {
  if (typeof value === 'number') return Number.isFinite(value) ? value : null
  const trimmed = text(value).trim()
  if (trimmed === '') return null
  const n = Number(trimmed.replace(',', '.'))
  return Number.isFinite(n) ? n : trimmed
}

const textOrNull = (value: Box): string | null => text(value).trim() || null

/** "5 g", "1 item": what MiscsBlock shows for a misc amount. */
function displayAmount(amount: number | string | null, unit: string): string | null {
  if (amount === null || typeof amount !== 'number') return null
  const word = unit === 'items' && amount === 1 ? 'item' : unit
  return `${Number(amount.toFixed(3))} ${word}`
}

/**
 * The body of the POST (add) or PUT (edit).
 *
 * `existing` is the stored row when editing: its declared fields are kept and
 * the form's laid over them. `initial` is the form as it was opened, so a box
 * the brewer did not touch keeps the stored value exactly -- the colour in
 * particular, which went through EBC and back and would otherwise come back a
 * rounding away from what was stored, and be saved as a changed colour.
 *
 * `display_amount` and `display_time` are what the blocks print in place of the
 * number (Brewfather's "28 g", "3 days"). An edit that changes the number
 * clears them (hop) or rewrites them from the unit (misc),
 * so the page never shows the old figure beside a new one.
 */
export function ingredientPayload(
  kind: IngredientKind,
  form: IngredientForm,
  colourUnit: ColorUnit,
  existing: IngredientRow | null = null,
  initial: IngredientForm | null = null
): Record<string, unknown> {
  const body: Record<string, unknown> = existing ? pickWriteFields(existing, WRITE_SCHEMA[kind]) : {}
  const touched = (field: keyof IngredientForm) => !initial || text(initial[field]) !== text(form[field])

  body.name = text(form.name).trim()
  const amount = numberOrNull(form.amount)
  if (touched('amount')) body.amount = amount
  if (touched('type')) body.type = textOrNull(form.type)

  if (kind === 'fermentable') {
    if (touched('colour')) {
      const colour = numberOrNull(form.colour)
      // Stored as `STORED_MALT_COLOUR_UNIT` (SRM); the box is in the
      // brewer's unit. Only an EBC number needs converting.
      body.color =
        typeof colour === 'number' && colourUnit === 'ebc' && STORED_MALT_COLOUR_UNIT === 'srm'
          ? ebcToSrm(colour)
          : colour
    }
    if (touched('yield')) body.yield_ = numberOrNull(form.yield)
    if (touched('potential')) body.potential = numberOrNull(form.potential)
    // No `display_amount` here: the fermentable write schema does not declare
    // one (a 422), and the recipe endpoint does not return the column either,
    // so the block always prints the number.
    if (form.must) Object.assign(body, mustFields(form))
  }

  if (kind === 'hop') {
    if (touched('alpha')) body.alpha = numberOrNull(form.alpha)
    if (touched('use')) body.use = textOrNull(form.use)
    if (touched('form')) body.form = textOrNull(form.form)
    if (touched('time')) {
      body.time = numberOrNull(form.time)
      body.display_time = null
    }
    if (touched('amount')) body.display_amount = null
  }

  if (kind === 'yeast') {
    if (touched('form')) body.form = textOrNull(form.form)
    if (touched('attenuation')) body.attenuation = numberOrNull(form.attenuation)
    // The unit rides on `amount_is_weight` alone: the yeast schema has no
    // `display_amount` (a 422), and YeastBlock prints packs or grams from it.
    if (touched('amount') || touched('unit')) {
      body.amount = amount
      body.amount_is_weight = form.unit === 'g'
    }
  }

  if (kind === 'misc') {
    if (touched('use')) body.use = textOrNull(form.use)
    if (touched('time')) {
      body.time = numberOrNull(form.time)
      body.display_time = null
    }
    if (touched('amount') || touched('unit')) {
      body.amount = amount
      body.amount_is_weight = form.unit === 'g' ? true : form.unit === 'ml' ? false : null
      body.display_amount = displayAmount(amount, form.unit)
    }
  }

  return body
}

/**
 * What a must fermentable writes besides its name, amount and type
 * (`lib/must.ts`, `modules/must.py`).
 *
 * A juice is litres and its gravity, typed as SG or as Brix, with its two
 * flags. Anything else is kilograms and its sugar content (`yield_`); the
 * `potential` is cleared with it, because the server reads a potential
 * before a yield and a library entry brings both. What does not apply to the
 * row's type is written as null, so a row changed from sugar to juice does
 * not keep "not fermentable".
 *
 * A sugar content left blank is plain sugar, 100, as the box's placeholder
 * says: without a strength the server has no estimate for the whole recipe.
 * Not for a sweetener the yeast leaves alone, whose strength may be unknown
 * (a few grams of stevia), nor for a row that already has a potential.
 */
export const PLAIN_SUGAR_PERCENT = 100

function mustFields(form: IngredientForm): Record<string, unknown> {
  if (isJuiceType(form.type)) {
    const gravity = numberOrNull(form.potential)
    return {
      amount_is_weight: false,
      potential: typeof gravity === 'number' && form.gravityUnit === 'Brix' ? brixToSg(gravity) : gravity,
      yield_: null,
      color: null,
      pasteurised: form.pasteurised,
      has_preservatives: form.hasPreservatives,
      not_fermentable: null,
    }
  }
  const potential = numberOrNull(form.potential)
  let sugar = numberOrNull(form.yield)
  if (sugar === null && potential === null && !form.notFermentable) sugar = PLAIN_SUGAR_PERCENT
  return {
    amount_is_weight: true,
    yield_: sugar,
    potential: sugar === null ? potential : null,
    color: null,
    pasteurised: null,
    has_preservatives: null,
    not_fermentable: form.notFermentable,
  }
}

/** What the form must have before anything is sent. */
export function ingredientFormError(form: IngredientForm): string {
  return text(form.name).trim() ? '' : tx('Give the ingredient a name.')
}

// ---------------------------------------------------------------------------
// The ingredient library (`GET /api/library/{segment}`)
// ---------------------------------------------------------------------------

/** The fields the prefill reads from a library entry, any kind. */
export interface LibraryEntry {
  id: number
  name: string
  type?: string | null
  form?: string | null
  use?: string | null
  origin?: string | null
  color_ebc_min?: number | null
  color_ebc_max?: number | null
  color_srm_min?: number | null
  color_srm_max?: number | null
  color_lovibond?: number | null
  yield_percent?: number | null
  potential?: number | null
  alpha_acid_typical?: number | null
  alpha_acid_min?: number | null
  alpha_acid_max?: number | null
  attenuation_typical?: number | null
  attenuation_min?: number | null
  attenuation_max?: number | null
  amount_typical?: number | null
  amount_unit?: string | null
}

const present = (value: unknown): value is number =>
  typeof value === 'number' && Number.isFinite(value)

/** The typical figure, else the middle of the range, else either end. */
function typical(t?: number | null, min?: number | null, max?: number | null): number | null {
  if (present(t)) return t
  if (present(min) && present(max)) return (min + max) / 2
  if (present(min)) return min
  if (present(max)) return max
  return null
}

/** The library's lower-case word ("pellet") as the option it means ("Pellet"). */
function optionFor(options: readonly string[], value?: string | null): string {
  const word = (value || '').trim().toLowerCase()
  if (!word) return ''
  const hit = options.find((o) => o.toLowerCase() === word)
  if (hit) return hit
  if (options === MISC_TYPES && word === 'water treatment') return 'Water Agent'
  return word.charAt(0).toUpperCase() + word.slice(1)
}

/** A library malt's colour, as SRM (the stored scale), or null. */
function libraryColourSrm(entry: LibraryEntry): number | null {
  const ebc = typical(null, entry.color_ebc_min, entry.color_ebc_max)
  if (ebc !== null) return ebcToSrm(ebc)
  const srm = typical(null, entry.color_srm_min, entry.color_srm_max)
  if (srm !== null) return srm
  if (present(entry.color_lovibond)) return lovibondToSrm(entry.color_lovibond)
  return null
}

/** The library entry with this name, ignoring case and outer spaces. */
export function libraryMatch(entries: readonly LibraryEntry[], name: string): LibraryEntry | null {
  const key = name.trim().toLowerCase()
  if (!key) return null
  return entries.find((e) => (e.name || '').trim().toLowerCase() === key) ?? null
}

/**
 * The form after picking `entry`: the library's figures fill the boxes it
 * has an answer for and leave the rest as they were. The amount is left alone
 * except for a misc (the library has a typical dose); everything stays
 * editable.
 */
export function prefillFromLibrary(
  kind: IngredientKind,
  form: IngredientForm,
  entry: LibraryEntry,
  colourUnit: ColorUnit
): IngredientForm {
  const next = { ...form, name: entry.name }
  if (kind === 'fermentable') {
    const type = optionFor(FERMENTABLE_TYPES, entry.type)
    if (type) next.type = type
    const srm = libraryColourSrm(entry)
    if (srm !== null) next.colour = colourForForm(srm, colourUnit)
    if (present(entry.yield_percent)) next.yield = numberText(entry.yield_percent, 1)
    if (present(entry.potential)) next.potential = String(entry.potential)
    if (form.must) {
      // The library's potential is a specific gravity; a sweetener the yeast
      // leaves alone is known by its name (the library has no column for it).
      next.gravityUnit = 'SG'
      next.notFermentable = !isJuiceType(next.type) && isNonFermentableSweetener(entry.name)
    }
  }
  if (kind === 'hop') {
    const alpha = typical(entry.alpha_acid_typical, entry.alpha_acid_min, entry.alpha_acid_max)
    if (alpha !== null) next.alpha = numberText(alpha, 2)
    const hopForm = optionFor(HOP_FORMS, entry.form)
    if (hopForm) next.form = hopForm
  }
  if (kind === 'yeast') {
    const type = optionFor(YEAST_TYPES, entry.type)
    if (type) next.type = type
    const yeastForm = optionFor(YEAST_FORMS, entry.form)
    if (yeastForm) next.form = yeastForm
    const attenuation = typical(entry.attenuation_typical, entry.attenuation_min, entry.attenuation_max)
    if (attenuation !== null) next.attenuation = numberText(attenuation, 1)
  }
  if (kind === 'misc') {
    const type = optionFor(MISC_TYPES, entry.type)
    if (type) next.type = type
    const use = optionFor(MISC_USES, entry.use)
    if (use) next.use = use
    if (present(entry.amount_typical)) next.amount = numberText(entry.amount_typical, 3)
    const unit = (entry.amount_unit || '').trim().toLowerCase()
    if (MISC_UNITS.includes(unit)) next.unit = unit
  }
  return next
}
