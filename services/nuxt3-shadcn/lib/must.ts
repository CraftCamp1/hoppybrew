/**
 * What the pages need to know about a must: the juice, sugar and sweetener
 * rows of a cider recipe (docs/beverage-types.md).
 *
 * The gravity of the must is worked out on the server
 * (`modules/must.py`), which stores it as the recipe's estimated OG, FG and
 * ABV; nothing here repeats that. This is how a row is read and written:
 *
 * - a **juice** row is measured in litres (`amount_is_weight` is false) and
 *   its `potential` is the juice's own specific gravity;
 * - anything else is weighed in kilograms, its strength is `yield_` (the
 *   share of it that is sugar: 100 for sugar, the Brix for a syrup), and
 *   `not_fermentable` marks a sweetener the yeast leaves alone.
 *
 * No Vue, no network.
 */
import { tx } from '@/lib/translate'

/** The fermentable `type` of a juice row, as `modules/must.py` names it. */
export const JUICE_TYPE = 'Juice'

/** The row fields read here; a recipe's or a batch's fermentable has them. */
export interface MustRowLike {
  name?: string | null
  type?: string | null
  amount?: number | null
  amount_is_weight?: boolean | null
  potential?: number | null
  not_fermentable?: boolean | null
  pasteurised?: boolean | null
  has_preservatives?: boolean | null
}

/**
 * One of a batch's own fermentable rows (`inventory_fermentables`), as a must
 * reads it. `stage` says at which step of the batch a row was added, for one
 * added after the recipe was copied.
 */
export interface BatchMustRow extends MustRowLike {
  id?: number | string | null
  yield_?: number | null
  stage?: string | null
}

/** The `stage` of a batch fermentable row that went in at back-sweetening (`modules/must.py`). */
export const BACK_SWEETEN_STAGE = 'Back-sweeten'

/** Whether a batch fermentable row went in at back-sweetening; the server's own match. */
export function isBackSweetenRow(row: { stage?: string | null } | null | undefined): boolean {
  const stage = row?.stage
  return typeof stage === 'string' && stage.trim().toLowerCase() === BACK_SWEETEN_STAGE.toLowerCase()
}

/**
 * The batch's own fermentable rows of the starting must, or none. What went
 * in at back-sweetening is a row of the batch too, but not of its must: it is
 * left out here, as the server leaves it out (`starting_rows`), and read with
 * `backSweetenRows` (lib/finishing.ts).
 */
export function batchMustRows(
  batch: { inventory_fermentables?: unknown } | null | undefined
): BatchMustRow[] {
  const rows = batch?.inventory_fermentables
  return Array.isArray(rows) ? (rows as BatchMustRow[]).filter((row) => !isBackSweetenRow(row)) : []
}

/** Whether the row's amount is litres. */
export function isLitres(row: MustRowLike): boolean {
  return row.amount_is_weight === false
}

/**
 * Degrees Brix to specific gravity: `1 + B / (258.6 - (B / 258.2) x 227.1)`.
 *
 * The same relation as the server's `unit_conversions.plato_to_sg`, which
 * treats Brix as Plato: 10 is 1.0400 and 20 is 1.0830. Rounded to four
 * decimals, which is what a gravity is stored and shown with.
 */
export function brixToSg(brix: number): number {
  const sg = 1 + brix / (258.6 - (brix / 258.2) * 227.1)
  return Math.round(sg * 10000) / 10000
}

/**
 * Names of sweeteners yeast does not ferment, lower case. Picking or typing
 * one ticks "Yeast does not ferment it" in the editor; the box stays the
 * brewer's to untick.
 */
export const NON_FERMENTABLE_SWEETENERS = [
  'lactose',
  'erythritol',
  'xylitol',
  'stevia',
  'sucralose',
  'sorbitol',
  'maltodextrin',
] as const

/** Whether a name reads as one of `NON_FERMENTABLE_SWEETENERS`. */
export function isNonFermentableSweetener(name: string | null | undefined): boolean {
  const text = (name ?? '').toLowerCase()
  return NON_FERMENTABLE_SWEETENERS.some((word) => text.includes(word))
}

/** The juices whose label lists a preservative. */
export function juicesWithPreservatives<T extends MustRowLike>(rows: readonly T[] | null | undefined): T[] {
  return (rows ?? []).filter((row) => row.has_preservatives === true)
}

/** The sentence shown wherever such a juice is: the editor, the row, the recipe. */
export const PRESERVATIVE_WARNING =
  tx('Contains preservatives: fermentation may not start. Sorbate (E202) and benzoate (E211) hold yeast back; choose a juice without them, or expect a slow or stuck start.')

/** The amount of a row with its unit: "20 L", "1.5 kg". */
export function mustAmount(row: MustRowLike): string {
  const amount = typeof row.amount === 'number' && Number.isFinite(row.amount) ? row.amount : 0
  const text = String(Number(amount.toFixed(2)))
  return isLitres(row) ? `${text} L` : `${text} kg`
}

/** Litres of liquid and kilograms weighed, for the block's summary line. */
export function mustTotals(rows: readonly MustRowLike[] | null | undefined): { litres: number; kg: number } {
  let litres = 0
  let kg = 0
  for (const row of rows ?? []) {
    const amount = typeof row.amount === 'number' && Number.isFinite(row.amount) ? row.amount : 0
    if (isLitres(row)) litres += amount
    else kg += amount
  }
  return { litres, kg }
}

/**
 * What a must is treated with before the yeast goes in, as the Treat must
 * step offers it. The names, types and doses are the starter library's
 * (`seeds/starter_library_data.py`), so an addition made here is the same
 * ingredient as one picked from the library, and stock finds it by name.
 */
export interface MustTreatment {
  key: string
  name: string
  type: string
  /** Grams per litre of must, for the suggested amount. */
  gramsPerLitre: number
  /** Names that mean this treatment is already on the batch. */
  match: RegExp
  hint: string
}

export const MUST_TREATMENTS: readonly MustTreatment[] = [
  {
    key: 'campden',
    name: 'Campden (potassium metabisulphite, E224)',
    type: 'Stabiliser',
    gramsPerLitre: 0.1,
    match: /campden|metabisul/i,
    hint:
      tx('Sulphite holds wild yeast and bacteria back. About 1 g of powder per 10 L, or 1 tablet (0.44 g) per 4.5 L.'),
  },
  {
    key: 'pectic',
    name: 'Pectic enzyme',
    type: 'Enzyme',
    gramsPerLitre: 0.1,
    match: /pecti/i,
    hint:
      tx('Breaks down pectin, for a clearer cider. Follow the dose on the packet; sulphite slows it, so add it about 12 hours after the Campden.'),
  },
]

/** The `use` of an additive that goes into the must, as the recipe editor names it. */
export const MUST_USE = 'Must'

/** Whether an additive's `use` says it goes into the must. */
export function isMustUse(use: string | null | undefined): boolean {
  return (use ?? '').trim().toLowerCase() === MUST_USE.toLowerCase()
}

/** A treatment's suggested amount for `litres` of must, in grams to one decimal; null without a volume. */
export function suggestedTreatmentGrams(treatment: MustTreatment, litres: number | null | undefined): number | null {
  if (litres == null || !Number.isFinite(litres) || litres <= 0) return null
  return Math.round(litres * treatment.gramsPerLitre * 10) / 10
}

/**
 * The litres of must a batch holds, for a dose: what was measured into the
 * fermenter, else the juice rows' litres, else the batch size.
 */
export function mustLitres(batch: {
  fermenter_volume_l?: number | null
  batch_size?: number | null
  inventory_fermentables?: unknown
} | null | undefined): number | null {
  const measured = Number(batch?.fermenter_volume_l)
  if (Number.isFinite(measured) && measured > 0) return measured
  const { litres } = mustTotals(batchMustRows(batch))
  if (litres > 0) return litres
  const size = Number(batch?.batch_size)
  return Number.isFinite(size) && size > 0 ? size : null
}
