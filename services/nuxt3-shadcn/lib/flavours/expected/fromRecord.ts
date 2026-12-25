/**
 * A batch or a recipe, as the API sends it, as `FlavourInput`.
 *
 * Amounts are stored as kilograms of malt (litres of juice), grams of hops
 * and grams of everything else; `display_amount` is read first when it has a
 * unit, because an imported addition can be in pieces or in kilograms.
 */
import { isBackSweetenRow, isLitres } from '@/lib/must'
import { localDate } from '@/composables/calendarDay'
import { isBottleConditioned } from '@/lib/conditioningPage'
import type { BatchAge, FermentableInput, FlavourInput } from './types'
import { firstMatch } from './match'
import { ADDITIONS } from './additions'

type Row = Record<string, unknown>
const rows = (value: unknown): Row[] => (Array.isArray(value) ? value.filter((row): row is Row => !!row && typeof row === 'object') : [])
const text = (value: unknown): string | null => (typeof value === 'string' && value.trim() ? value : null)
/** A number, or a number written as text; blank and 0 for "nothing entered" are the caller's to tell apart. */
const num = (value: unknown): number | null => {
  const parsed = typeof value === 'string' && value.trim() ? Number(value) : value
  return typeof parsed === 'number' && Number.isFinite(parsed) ? parsed : null
}
const first = (...values: unknown[]): number | null => values.map(num).find((value) => value !== null && value > 0) ?? null

const PER_UNIT: Readonly<Record<string, number>> = { kg: 1000, g: 1, gr: 1, gram: 1, grams: 1, mg: 0.001, ml: 1, l: 1000, oz: 28.35, lb: 453.6, lbs: 453.6, tsp: 4, tbsp: 12 }

/** The grams of an addition, or null when its record does not say. */
export function additionGrams(row: Row): number | null {
  const shown = /^\s*([\d.,]+)\s*([a-z]+)/i.exec(text(row.display_amount) ?? text(row.unit) ?? '')
  const amount = shown ? num(shown[1].replace(',', '.')) : num(row.amount)
  if (amount === null || amount <= 0) return null
  if (shown) {
    const factor = PER_UNIT[shown[2].toLowerCase()]
    if (factor) return amount * factor
    // "2 each", "3 sticks": only what we know the weight of a piece of.
    const piece = firstMatch(ADDITIONS, text(row.name) ?? '')?.piece
    return piece ? amount * piece : null
  }
  // BeerXML counts in kilograms, and an import keeps its figure: nobody adds a tenth of a gram.
  return amount < 0.2 ? amount * 1000 : amount
}

function fermentables(value: unknown): FermentableInput[] {
  return rows(value).map((row) => ({
    name: text(row.name) ?? '',
    type: text(row.type),
    amount: num(row.amount) ?? 0,
    litres: isLitres(row),
    colour: num(row.color),
    afterFermentation: isBackSweetenRow(row as { stage?: string | null }),
  }))
}

const hops = (value: unknown): FlavourInput['hops'] =>
  rows(value).map((row) => ({ name: text(row.name) ?? '', grams: num(row.amount) ?? 0, form: text(row.form) ?? text(row.type), use: text(row.use), minutes: num(row.time) }))

const yeasts = (value: unknown): FlavourInput['yeasts'] =>
  rows(value).map((row) => ({ name: text(row.name) ?? text(row.product_id) ?? '', laboratory: text(row.laboratory), productId: text(row.product_id) }))

const additions = (value: unknown): FlavourInput['additions'] =>
  rows(value).map((row) => ({ name: text(row.name) ?? '', type: text(row.type), use: text(row.use), grams: additionGrams(row), minutes: num(row.time) }))

export function recipeFlavourInput(recipe: object): FlavourInput {
  const from = recipe as Row
  return {
    beverageType: text(from.beverage_type),
    litres: num(from.batch_size),
    og: first(from.og, from.est_og),
    fg: first(from.fg, from.est_fg),
    abv: first(from.abv, from.est_abv),
    ibu: num(from.ibu),
    fermentationTemperature: first(from.primary_temp),
    fermentables: fermentables(from.fermentables),
    hops: hops(from.hops),
    yeasts: yeasts(from.yeasts),
    additions: additions(from.miscs),
  }
}

/**
 * A batch: its own copies of the ingredients, and what was measured before
 * what was planned. `temperature` is the fermentation plan's, which the batch
 * does not carry.
 */
export function batchFlavourInput(batch: object, temperature: number | null = null): FlavourInput {
  const from = batch as Row
  const recipe = (from.recipe ?? {}) as Row
  const finishing = (from.finishing ?? {}) as Row
  const figures = rows((from.as_brewed as Row | null)?.figures)
  const brewed = (key: string) => figures.find((figure) => figure.key === key)?.value
  return {
    beverageType: text(from.beverage_type) ?? text(recipe.beverage_type),
    litres: first(from.fermenter_volume_l, from.batch_size),
    og: first(from.measured_og, brewed('og'), from.og, recipe.og, recipe.est_og),
    fg: first(finishing.gravity_after, from.measured_fg, brewed('fg'), from.fg, recipe.fg, recipe.est_fg),
    fgBeforeSweetening: finishing.gravity_after == null && rows(from.inventory_fermentables).some((row) => isBackSweetenRow(row as { stage?: string | null })),
    abv: first(finishing.final_abv, from.measured_abv, brewed('abv'), from.abv, recipe.abv, recipe.est_abv),
    ibu: num(brewed('ibu')) ?? num(from.ibu) ?? num(recipe.ibu),
    fermentationTemperature: temperature,
    fermentables: fermentables(from.inventory_fermentables),
    hops: hops(from.inventory_hops),
    yeasts: yeasts(from.inventory_yeasts),
    additions: additions(from.inventory_miscs),
  }
}

/** A keg is normally in a fridge, a bottle in a room. */
const ASSUMED_CELSIUS = { keg: 4, bottles: 20 }

/** Days from packaging to `at`; null before the batch is packaged. */
export function daysPackaged(batch: object, at: string | Date): number | null {
  const from = batch as Row
  const packaged = localDate(text(from.packaging_date) ?? text(from.conditioning_start_date))
  const until = localDate(at)
  return packaged && until ? Math.round((until.getTime() - packaged.getTime()) / 86400000) : null
}

/**
 * Where a batch is since it was packaged, or null when it is not packaged yet
 * and there is nothing to count from. `reading` is the temperature the page
 * goes by when somebody read one, before the one in the batch's record.
 */
export function batchAge(batch: object, reading: number | null = null, now: Date = new Date()): BatchAge | null {
  const today = daysPackaged(batch, now)
  if (today === null) return null
  const bottles = isBottleConditioned(batch as Parameters<typeof isBottleConditioned>[0])
  const recorded = num((batch as Row).conditioning_temp_c)
  return {
    today: Math.max(0, today),
    celsius: reading ?? recorded ?? (bottles ? ASSUMED_CELSIUS.bottles : ASSUMED_CELSIUS.keg),
    source: reading !== null ? 'reading' : recorded !== null ? 'batch' : 'assumed',
    bottles,
  }
}
