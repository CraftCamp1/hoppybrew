/**
 * After fermentation: stabilising and back-sweetening a cider
 * (docs/beverage-types.md).
 *
 * The figures themselves -- the fermented and the final ABV, whether a
 * sweetener can ferment again -- are worked out on the server
 * (`modules/must.py`) and come with the batch as `finishing`; nothing here
 * repeats them. This is what the pages add: which of a batch's rows went in
 * at back-sweetening, what a stabiliser is, and the request of the "how much
 * juice" helper, which the server answers too (`/calculators/back-sweeten`):
 * no brewing formula lives in the browser (#428).
 *
 * No Vue, no network.
 */
import {
  BACK_SWEETEN_STAGE,
  JUICE_TYPE,
  isBackSweetenRow,
  type BatchMustRow,
  type MustRowLike,
  type MustTreatment,
} from '@/lib/must'
import { tx } from '@/lib/translate'

export { BACK_SWEETEN_STAGE, isBackSweetenRow }


/** The step keys of the cider definition this file is about (lib/beverageTypes.ts). */
export const STABILISE_STEP = 'stabilise'
export const BACK_SWEETEN_STEP = 'back_sweeten'

/** The `use` of an additive that stabilises, as the cider recipe editor names it. */
export const STABILISE_USE = 'Stabilise'

/** Whether an additive's `use` says it goes in at stabilising. */
export function isStabiliseUse(use: string | null | undefined): boolean {
  return (use ?? '').trim().toLowerCase() === STABILISE_USE.toLowerCase()
}

/** What a cider was sweetened with, as the batch's `finishing` lists it. */
export interface FinishingSweetener {
  id: number | null
  name: string
  amount: number | null
  unit: 'L' | 'kg'
  /** False for a sweetener the yeast leaves alone. */
  fermentable: boolean
}

/**
 * What was done to a cider after fermentation and the ABV it leaves: the
 * batch response's `finishing`, derived on every read. Null for a beer.
 */
export interface BatchFinishing {
  /** A stabilise step is recorded. */
  stabilised: boolean
  /**
   * What the batch's additives with the use "Stabilise" say about sorbate:
   * true, one of them is a sorbate; false, some are listed and none is; null,
   * none are listed. The server's reading (`modules/must.sorbate_listed`).
   */
  sorbate: boolean | null
  stabilised_at: string | null
  stabilise_wait_until: string | null
  back_sweetened: boolean
  back_sweetened_at: string | null
  gravity_before: number | null
  gravity_after: number | null
  /** The record's, else what went into the fermenter, else the batch size. */
  volume_before_l: number | null
  /** The litres the back-sweetening rows added. */
  volume_added_l: number
  sweeteners: FinishingSweetener[]
  /** From the measured OG down to the gravity before sweetening. */
  fermented_abv: number | null
  /** The fermented ABV, thinned by the litres added. */
  final_abv: number | null
  /**
   * A fermentable sweetener went in, and the cider was not stabilised, was
   * stabilised without sorbate (Campden alone does not stop the yeast), or was
   * sweetened before the stabiliser had worked.
   */
  refermentation_risk: boolean
  /** The sentence for it, or null. */
  warning: string | null
  /**
   * What priming this cider with sugar would do, or null: one that was
   * stabilised does not carbonate, one that can ferment again
   * over-carbonates. Shown while priming is the carbonation chosen.
   */
  priming_warning: string | null
}

/** "stabilised", as the pages say it of a cider whose step is recorded. */
export function stabilisedWording(finishing: Pick<BatchFinishing, 'stabilised' | 'sorbate'>): string {
  if (!finishing.stabilised) return ''
  return finishing.sorbate === false ? tx('stabilised without sorbate') : 'stabilised'
}

/** Said under the Conditioning header beside the warning: what the estimate cannot know. */
export const REFERMENTATION_CARBONATION_NOTE =
  tx('While the yeast is at it, the carbonation estimate here is unreliable: it only knows the gas you put on the keg, not what the yeast makes.')

/** Said on the Stabilise card, always. */
export const STABILISE_RULE =
  tx('Sorbate does the work: it stops the remaining yeast from multiplying. Campden alone is not enough; it only guards the cider and helps the sorbate along.')

/**
 * How a sorbate is recognised by the name of an additive, case-insensitive:
 * "Potassium sorbate (E202)", "Kaliumsorbat", "E 202"; not "Polysorbate".
 * The server's rule (`SORBATE_PATTERN` in `modules/must.py`), which decides
 * whether a cider counts as stabilised; here it only keeps the Stabilise step
 * from offering sorbate to a batch that has it. Both are tested against
 * `services/backend/tests/fixtures/sorbate_contract.json`.
 */
export const SORBATE_PATTERN = String.raw`\b(?:kalium)?sorbat|\bsorban|\be[\s-]?202\b`

/** Whether an additive of this name is a sorbate. */
export function isSorbate(name: string | null | undefined): boolean {
  return new RegExp(SORBATE_PATTERN, 'i').test(String(name ?? ''))
}

/**
 * What a cider is stabilised with, as the Stabilise step offers it. The
 * names, types and doses are the starter library's
 * (`seeds/starter_library_data.py`), like the must's treatments
 * (`MUST_TREATMENTS`), so stock finds an addition made here by its name; the
 * suggested amount is `suggestedTreatmentGrams`.
 */
export const STABILISERS: readonly MustTreatment[] = [
  {
    key: 'sorbate',
    name: 'Potassium sorbate (E202)',
    type: 'Stabiliser',
    gramsPerLitre: 0.2,
    match: new RegExp(SORBATE_PATTERN, 'i'),
    hint: tx('Stops the remaining yeast from multiplying. About 2 g per 10 L.'),
  },
  {
    key: 'campden',
    name: 'Campden (potassium metabisulphite, E224)',
    type: 'Stabiliser',
    gramsPerLitre: 0.1,
    match: /campden|metabisul/i,
    hint: tx('Sulphite, together with the sorbate. About 1 g of powder per 10 L, or 1 tablet (0.44 g) per 4.5 L.'),
  },
]

// ── What a sweetener is, for the row the Back-sweeten step writes ────────────

/** The three kinds the Back-sweeten step offers. */
export type SweetenerKind = 'juice' | 'sugar' | 'sweetener'

export interface SweetenerKindOption {
  key: SweetenerKind
  label: string
  /** The name the box starts on. */
  defaultName: string
  unit: 'L' | 'kg'
  hint: string
}

export const SWEETENER_KINDS: readonly SweetenerKindOption[] = [
  {
    key: 'juice',
    label: tx('Juice'),
    defaultName: 'Apple juice',
    unit: 'L',
    hint: tx('Sweetens and adds apple flavour. It thins the alcohol a little, and the yeast can ferment it.'),
  },
  {
    key: 'sugar',
    label: tx('Sugar or honey'),
    defaultName: 'Table sugar',
    unit: 'kg',
    hint: tx('The yeast can ferment it: stabilise first, or keep the cider cold.'),
  },
  {
    key: 'sweetener',
    label: tx('Non-fermentable sweetener'),
    defaultName: 'Xylitol',
    unit: 'kg',
    hint: tx('Xylitol, erythritol, stevia or lactose: the yeast leaves it alone, so it needs no stabilising.'),
  },
]

/** A typical shop apple juice, for the box the juice's gravity starts on. */
export const DEFAULT_JUICE_SG = 1.048

export interface SweetenerForm {
  kind: SweetenerKind
  name: string
  /** Litres of juice, or kilograms of anything else. */
  amount: number
  /** The juice's own gravity; read for a juice only. */
  juiceSg?: number | null
}

/**
 * The body of `POST /inventory/fermentables` for what a cider was sweetened
 * with: a row of the batch with the stage `BACK_SWEETEN_STAGE`. A juice is
 * measured in litres and carries its gravity; anything else is weighed.
 */
export function sweetenerRowBody(form: SweetenerForm, batchId: number | string): Record<string, unknown> {
  const juice = form.kind === 'juice'
  return {
    name: form.name.trim(),
    type: juice ? JUICE_TYPE : 'Sugar',
    amount: form.amount,
    amount_is_weight: !juice,
    potential: juice ? form.juiceSg ?? null : null,
    yield_: juice ? null : 100,
    not_fermentable: form.kind === 'sweetener',
    stage: BACK_SWEETEN_STAGE,
    batch_id: Number(batchId),
  }
}

/** A batch's back-sweetening rows, of its own fermentable rows. */
export function backSweetenRows(
  batch: { inventory_fermentables?: unknown } | null | undefined
): BatchMustRow[] {
  const rows = batch?.inventory_fermentables
  return Array.isArray(rows) ? (rows as BatchMustRow[]).filter(isBackSweetenRow) : []
}

/** Whether the yeast can ferment a back-sweetening row. */
export function isFermentableSweetener(row: MustRowLike & { stage?: string | null }): boolean {
  return isBackSweetenRow(row) && row.not_fermentable !== true
}

// ── The helper: how much juice for a target ─────────────────────────────────

/**
 * What the helper sends to `POST /api/calculators/back-sweeten`: the cider,
 * the juice, and a target gravity or a target ABV, one of the two. A key
 * that is not known is left out, not sent as null.
 */
export interface BackSweetenPlanRequest {
  volume_l: number
  gravity: number
  juice_gravity?: number
  original_gravity?: number
  target_gravity?: number
  target_abv?: number
}

/** Its answer: the juice, and what that amount leaves (`modules/must.back_sweeten_plan`). */
export interface BackSweetenPlan {
  juice_l: number
  gravity_after: number | null
  abv_now: number | null
  abv_after: number | null
}

/** The highest ABV the helper takes as a target; the endpoint's own bound. */
export const MAX_TARGET_ABV = 25

/**
 * The helper's request, or the sentence saying which box it still needs.
 *
 * Only what can be seen in the boxes is decided here: one is empty, or holds
 * something that is not a gravity or an ABV. Whether a target can be reached
 * at all is the server's to say, since that takes the formulas.
 */
export function backSweetenPlanRequest(form: {
  mode: 'gravity' | 'abv'
  volume: number | null
  gravity: number | null
  juiceGravity: number | null
  originalGravity: number | null
  target: number | null
}): { body: BackSweetenPlanRequest } | { problem: string } {
  if (form.volume == null) return { problem: tx('Fill in the volume before, below.') }
  if (form.gravity == null) return { problem: tx('Fill in the gravity before, below.') }
  const body: BackSweetenPlanRequest = { volume_l: form.volume, gravity: form.gravity }
  if (form.juiceGravity != null) body.juice_gravity = form.juiceGravity
  if (form.originalGravity != null) body.original_gravity = form.originalGravity
  if (form.mode === 'gravity') {
    if (form.juiceGravity == null) return { problem: tx('Fill in the gravity of the juice.') }
    if (form.target == null) return { problem: tx('A gravity is a number like 1.006.') }
    body.target_gravity = form.target
    return { body }
  }
  if (form.originalGravity == null) {
    return { problem: tx('This needs the measured OG of the batch and the gravity before.') }
  }
  if (form.target == null || form.target > MAX_TARGET_ABV) {
    return { problem: tx('An ABV is a number like 5.5.') }
  }
  body.target_abv = form.target
  return { body }
}

/** A typed decimal, comma or point; null when it is not a number above zero. */
export function parsePositive(raw: string | number | null | undefined): number | null {
  const text = String(raw ?? '').trim().replace(',', '.')
  if (text === '') return null
  const value = Number(text)
  return Number.isFinite(value) && value > 0 ? value : null
}

/** A typed gravity: a number from 0.98 to 1.2, else null. */
export function parseGravity(raw: string | number | null | undefined): number | null {
  const value = parsePositive(raw)
  return value != null && value >= 0.98 && value <= 1.2 ? value : null
}
