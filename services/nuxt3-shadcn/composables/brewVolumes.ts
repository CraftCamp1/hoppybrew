/**
 * Brew-day volumes and "where the wort went" (#457).
 *
 * The brewer records the volume at each step of the brew day; the backend
 * derives every loss between two of them (`batch.brew_losses`, computed on
 * read in `modules/brew_losses.py`) and the measured efficiencies. This file
 * is the pure half of the batch page's card and sheet, kept apart so the
 * rules can be tested without mounting either:
 *
 *  - what a volume box accepts (a comma is a decimal separator: a phone's
 *    decimal keypad gives one in most of Europe);
 *  - what the sheet sends (an emptied box is null -- "not recorded" -- never
 *    0);
 *  - how a derived loss reads: litres and a share, "not recorded" with what is
 *    missing, or a warning for a pair where more came out than went in --
 *    never a negative litre count.
 *
 * The arithmetic is not repeated here. One definition of a loss, in the
 * backend, so the card, the equipment averages and the API cannot disagree.
 */
import { tx, uiLocale } from '@/lib/translate'
import { plural } from '@/lib/plural'

export type VolumeKey =
  | 'water_in_volume_l'
  | 'pre_boil_volume_l'
  | 'post_boil_volume_l'
  | 'fermenter_volume_l'

export type LossStatus = 'recorded' | 'not_recorded' | 'inconsistent'

/** The three measurements inside the steps (0094), in litres. */
export type PartVolumeKey = 'kettle_left_volume_l' | 'fermenter_left_volume_l' | 'spilled_volume_l'
/** The two gravities measured on the day. */
export type GravityKey = 'pre_boil_gravity' | 'measured_og'
/** Everything the brew-day prompts and the volumes sheet can save. */
export type BrewDayFieldKey = VolumeKey | PartVolumeKey | GravityKey
/** Where a spill happened; the backend takes a spill with no step as the mash. */
export type SpillStep = 'mash' | 'boil' | 'kettle' | 'ferment'

/** One part of a step's loss (0094): a leftover, a spill, or the rest. */
export interface BrewLossPart {
  key: string
  label: string
  status: LossStatus
  loss_l: number | null
  loss_pct: number | null
  excess_l: number | null
}

export interface BrewLossStep {
  key: 'mash' | 'boil' | 'kettle' | 'ferment'
  label: string
  from_volume: string
  to_volume: string
  status: LossStatus
  loss_l: number | null
  loss_pct: number | null
  gain_l: number | null
  missing: string[]
  rate_l_per_h: number | null
  rate_pct_per_h: number | null
  rate_l_per_kg?: number | null
  // 0094: the spill at this step, what stayed behind in the vessel, the loss
  // without the spill, and the parts the loss is made of.
  spilled_l?: number | null
  left_l?: number | null
  gear_loss_l?: number | null
  parts?: BrewLossPart[]
}

export type EfficiencyBasis = 'pre_boil_gravity' | 'og_post_boil' | 'og_fermenter'

export interface EfficiencyFigure {
  status: LossStatus
  pct: number | null
  implausible_pct: number | null
  missing: string[]
  basis?: EfficiencyBasis | null
}

export type ChainPoint = 'water_in' | 'pre_boil' | 'post_boil' | 'fermenter' | 'packaged'

export interface WhereItWentRow {
  key: string
  label: string
  steps: string[]
  status: LossStatus
  litres: number | null
  pct: number | null
  gain_l: number | null
  excess_l: number | null
  merged_over: string[]
}

/** Every litre from the first recorded volume to the last (`brew_losses.where_it_went`). */
export interface WhereItWent {
  status: LossStatus
  start: { volume: ChainPoint; litres: number; pct?: number | null } | null
  end: { volume: ChainPoint; litres: number; pct?: number | null } | null
  rows: WhereItWentRow[]
}

export interface BrewLosses {
  steps: BrewLossStep[]
  boil_minutes: number | null
  /**
   * Null for a drink not made from wort (a cider): juice is not mashed, so
   * there is no efficiency to work out (`modules/brew_losses.py`).
   */
  mash_efficiency: EfficiencyFigure | null
  brewhouse_efficiency: EfficiencyFigure | null
  planned_efficiency_pct: number | null
  where_it_went?: WhereItWent | null
}

/** Whether the folded wort card is open, per browser, like the sidebar. */
export const WORT_CARD_OPEN_KEY = 'hoppybrew_wort_card_open'

/** The sanity ceiling the server holds too: a homebrew vessel, not a product limit. */
export const VOLUME_MAX_L = 2000

/** The four volumes the sheet edits, in brew-day order. */
export const EDITABLE_VOLUMES: { key: VolumeKey; label: string; hint: string }[] = [
  {
    key: 'water_in_volume_l',
    label: tx('Water in (strike + sparge)'),
    hint: tx('All the water that went into the mash.'),
  },
  {
    key: 'pre_boil_volume_l',
    label: tx('Pre-boil volume'),
    hint: tx('In the kettle before the boil starts.'),
  },
  {
    key: 'post_boil_volume_l',
    label: tx('Post-boil volume'),
    hint: tx('In the kettle when the boil ends.'),
  },
  {
    key: 'fermenter_volume_l',
    label: tx('Into the fermenter'),
    hint: tx('What actually went into the fermenter.'),
  },
]

/**
 * The measurements inside the steps (0094), in the order the day reaches
 * them. Each splits a step's loss into the parts the owner named: "hoses,
 * the bottom sludge of the fermenter, evaporation, chiller and occasional
 * spills, when taking out the mash basket".
 */
export const PART_VOLUMES: { key: PartVolumeKey; label: string; hint: string }[] = [
  {
    key: 'spilled_volume_l',
    label: tx('Spilled'),
    hint: tx('Only if something spilled, like lifting the mash basket out. Taken out of that step, so it does not count as the gear losing it.'),
  },
  {
    key: 'kettle_left_volume_l',
    label: tx('Left in the kettle'),
    hint: tx('Trub and hops left behind once the transfer is done. Splits the kettle loss from the chiller and hoses.'),
  },
  {
    key: 'fermenter_left_volume_l',
    label: tx('Left in the fermenter'),
    hint: tx('The yeast and sludge left behind after packaging.'),
  },
]

/** The two gravities measured on the day. */
export const GRAVITY_FIELDS: { key: GravityKey; label: string; hint: string }[] = [
  {
    key: 'pre_boil_gravity',
    label: tx('Pre-boil gravity'),
    hint: tx('A sample from the kettle before the boil: the mash efficiency, measured where it happens.'),
  },
  {
    key: 'measured_og',
    label: tx('Original gravity (OG)'),
    hint: tx('Into the fermenter, after chilling. The same OG the packaging form asks for.'),
  },
]

/** The steps a spill can be at, as the sheet's picker names them. */
export const SPILL_STEPS: { value: SpillStep; label: string }[] = [
  { value: 'mash', label: tx('Mash (lifting the basket)') },
  { value: 'boil', label: tx('Boil (boil-over)') },
  { value: 'kettle', label: tx('Transfer to the fermenter') },
  { value: 'ferment', label: tx('Packaging') },
]

/** One brew-day field, whichever list it is in. */
export interface BrewDayField {
  key: BrewDayFieldKey
  label: string
  hint: string
  unit: 'L' | 'SG'
}

export const BREW_DAY_FIELDS: BrewDayField[] = [
  ...EDITABLE_VOLUMES.map((f) => ({ ...f, unit: 'L' as const })),
  ...PART_VOLUMES.map((f) => ({ ...f, unit: 'L' as const })),
  ...GRAVITY_FIELDS.map((f) => ({ ...f, unit: 'SG' as const })),
]

export function brewDayField(key: BrewDayFieldKey): BrewDayField {
  return BREW_DAY_FIELDS.find((f) => f.key === key) ?? BREW_DAY_FIELDS[0]
}

/** Short names for the five points of the chain, as the steps are labelled. */
const POINT_NAMES: Record<string, string> = {
  water_in: tx('Water in'),
  pre_boil: tx('Pre-boil'),
  post_boil: tx('Post-boil'),
  fermenter: tx('Fermenter'),
  packaged: tx('Packaged'),
}

/** What a missing input is called in a "needs ..." sentence. */
const MISSING_NAMES: Record<string, string> = {
  water_in_volume_l: tx('the water in'),
  pre_boil_volume_l: tx('the pre-boil volume'),
  post_boil_volume_l: tx('the post-boil volume'),
  fermenter_volume_l: tx('the volume into the fermenter'),
  packaged_volume_l: tx('the packaged volume (recorded when you package)'),
  measured_og: tx('the measured OG (on the Chilling card, or when you package)'),
  grain_bill: tx('a grain bill with amounts'),
}

// ---------------------------------------------------------------------------
// Input
// ---------------------------------------------------------------------------

export type ParsedVolume =
  | { state: 'empty' }
  | { state: 'valid'; value: number }
  | { state: 'invalid'; reason: string }

/**
 * What was typed into a volume box.
 *
 * Comma or point as the decimal separator; a number with both, or two of
 * either, is refused rather than guessed at (`1,200` is one point two here,
 * so `1.200,5` cannot be read safely). Spaces are dropped.
 */
export function parseVolumeInput(raw: string | number | null | undefined): ParsedVolume {
  if (raw === null || raw === undefined) return { state: 'empty' }
  const text = String(raw).replace(/[\s\u00A0\u202F]/g, '')
  if (text === '') return { state: 'empty' }
  if (/^[-\u2212]/.test(text)) {
    return { state: 'invalid', reason: tx('A volume cannot be below zero.') }
  }
  if (!/^(\d+[.,]?\d*|[.,]\d+)$/.test(text)) {
    return { state: 'invalid', reason: tx('Type litres as a plain number, like 23.5 or 23,5.') }
  }
  const value = Number(text.replace(',', '.'))
  if (!Number.isFinite(value)) {
    return { state: 'invalid', reason: tx('Type litres as a plain number, like 23.5 or 23,5.') }
  }
  if (value <= 0) {
    return {
      state: 'invalid',
      reason: tx('No step of a brew day has 0 L in it. Leave the box empty if you did not measure it.'),
    }
  }
  if (value > VOLUME_MAX_L) {
    return { state: 'invalid', reason: tx('That is more than {0} L.', [VOLUME_MAX_L]) }
  }
  return { state: 'valid', value: Math.round(value * 100) / 100 }
}

/** Gravity bounds, the server's (the packaging run's) too. */
export const GRAVITY_MIN = 0.98
export const GRAVITY_MAX = 1.25

/**
 * What was typed into a gravity box: `1.046` or `1,046`, to three decimals.
 *
 * Gravity points ("46") and Plato ("12.5") are refused rather than guessed
 * at: 46 could be either, and a wrong guess would be a wrong efficiency
 * shown as a measurement.
 */
export function parseGravityInput(raw: string | number | null | undefined): ParsedVolume {
  if (raw === null || raw === undefined) return { state: 'empty' }
  const text = String(raw).replace(/[\s\u00A0\u202F]/g, '')
  if (text === '') return { state: 'empty' }
  const value = /^\d+([.,]\d*)?$/.test(text) ? Number(text.replace(',', '.')) : NaN
  if (!Number.isFinite(value) || value < GRAVITY_MIN || value > GRAVITY_MAX) {
    return {
      state: 'invalid',
      reason: tx('Type the gravity as a specific gravity, like 1.046 or 1,046.'),
    }
  }
  return { state: 'valid', value: Math.round(value * 1000) / 1000 }
}

/** A box's text read for its field: litres or a gravity. */
export function parseFieldInput(key: BrewDayFieldKey, raw: string | number | null | undefined) {
  return brewDayField(key).unit === 'SG' ? parseGravityInput(raw) : parseVolumeInput(raw)
}

/** A stored volume as a box's text: '' for null, never '0'. */
export function toVolumeInput(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return ''
  return String(value)
}

export type VolumeInputs = Record<VolumeKey, string>

/**
 * The body the sheet sends to `PUT /batches/{id}`, or the reasons it cannot.
 *
 * All four keys, every time: an emptied box is `null`, which clears the
 * column -- the brewer meant "I did not measure that" -- and is how "not
 * recorded" is stored. `payload` is null while any box holds something that
 * is not a volume, so nothing is half-saved.
 */
export function buildVolumesPayload(inputs: VolumeInputs): {
  payload: Record<VolumeKey, number | null> | null
  errors: Partial<Record<VolumeKey, string>>
} {
  const payload = {} as Record<VolumeKey, number | null>
  const errors: Partial<Record<VolumeKey, string>> = {}
  for (const { key } of EDITABLE_VOLUMES) {
    const parsed = parseVolumeInput(inputs[key])
    if (parsed.state === 'invalid') errors[key] = parsed.reason
    else payload[key] = parsed.state === 'valid' ? parsed.value : null
  }
  return { payload: Object.keys(errors).length ? null : payload, errors }
}

export type BrewDayInputs = Record<BrewDayFieldKey, string>
export type BrewDayPayload = Partial<Record<BrewDayFieldKey, number | null>> & {
  spilled_step?: SpillStep | null
}

/**
 * The body the volumes sheet sends: every box (an empty one is null), and
 * the spill's step with the spill -- null with no spill, so a cleared spill
 * does not leave a step behind. Null `payload` while any box is wrong.
 */
export function buildBrewDayPayload(
  inputs: BrewDayInputs,
  spillStep: SpillStep
): { payload: BrewDayPayload | null; errors: Partial<Record<BrewDayFieldKey, string>> } {
  const payload: BrewDayPayload = {}
  const errors: Partial<Record<BrewDayFieldKey, string>> = {}
  for (const { key } of BREW_DAY_FIELDS) {
    const parsed = parseFieldInput(key, inputs[key])
    if (parsed.state === 'invalid') errors[key] = parsed.reason
    else payload[key] = parsed.state === 'valid' ? parsed.value : null
  }
  if (Object.keys(errors).length) return { payload: null, errors }
  payload.spilled_step = payload.spilled_volume_l == null ? null : spillStep
  return { payload, errors }
}

// ---------------------------------------------------------------------------
// Display
// ---------------------------------------------------------------------------

/** A gravity as `1.046`, or null. */
export function formatGravity(value: number | null | undefined): string | null {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return null
  return Number(value).toFixed(3)
}

/** Litres with at most two decimals and no trailing zeros: `6.5 L`, `23 L`. */
export function formatLitres(value: number | null | undefined): string | null {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return null
  return `${Number(Number(value).toFixed(2))} L`
}

function formatPct(value: number | null | undefined): string | null {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return null
  return `${Number(value).toFixed(1)} %`
}

/** "the pre-boil volume and the post-boil volume" */
export function describeMissing(missing: string[]): string {
  const names = missing.map((m) => MISSING_NAMES[m] ?? m.replace(/_/g, ' '))
  if (names.length <= 1) return names[0] ?? ''
  return tx('{0} and {1}', [names.slice(0, -1).join(', '), names[names.length - 1]])
}

export interface LossRow {
  key: string
  /** "Water in -> Pre-boil" */
  span: string
  /** What the loss is made of: "Grain absorption and mash tun deadspace". */
  what: string
  status: LossStatus
  /** `6.5 L`, or null when there is no loss to show. */
  amount: string | null
  /** `18.1 % of water in`, or null. */
  share: string | null
  /** The boil only: `2.67 L/h, 9.0 %/h over 90 min`. */
  rate: string | null
  /** The sentence under a gap or a warning; null on a plain recorded loss. */
  note: string | null
  /**
   * What the loss is made of, when something inside it was measured (0094):
   * a leftover, a spill, and the rest. Empty when the step is one part.
   */
  parts: LossPartRow[]
}

export interface LossPartRow {
  key: string
  label: string
  /**
   * `1.5 L`, or null for a rest the parts outgrow. Litres only: the step's
   * own line gives its share, and "Where it went" gives each part's share of
   * the water in -- a third percentage here, of yet another base, read as
   * a contradiction on the phone.
   */
  amount: string | null
  note: string | null
}

/** What a split step's own line is called once its parts are listed under it. */
const SPLIT_STEP_NAMES: Record<BrewLossStep['key'], string> = {
  mash: tx('Lost in the mash'),
  boil: tx('Lost in the boil'),
  kettle: tx('Lost between the kettle and the fermenter'),
  ferment: tx('Lost between the fermenter and the keg'),
}

function partRows(step: BrewLossStep): LossPartRow[] {
  const parts = step.parts ?? []
  if (parts.length < 2) return []
  return parts.map((p) => ({
    key: p.key,
    label: tx(p.label),
    amount: p.status === 'recorded' ? formatLitres(p.loss_l) : null,
    note:
      p.status === 'inconsistent'
        ? tx('The parts above add up to {0} more than was lost here. Check them.', [formatLitres(p.excess_l)])
        : null,
  }))
}

/** One row per loss, in brew-day order. */
export function lossRows(losses: BrewLosses | null | undefined): LossRow[] {
  if (!losses?.steps) return []
  return losses.steps.map((step) => {
    const from = POINT_NAMES[step.from_volume] ?? step.from_volume
    const to = POINT_NAMES[step.to_volume] ?? step.to_volume
    const row: LossRow = {
      key: step.key,
      span: `${from} \u2192 ${to}`,
      what: tx(step.label),
      status: step.status,
      amount: null,
      share: null,
      rate: null,
      note: null,
      parts: partRows(step),
    }
    if (row.parts.length) row.what = SPLIT_STEP_NAMES[step.key] ?? tx(step.label)
    if (step.status === 'not_recorded') {
      row.note = tx('Needs {0}.', [describeMissing(step.missing)])
      return row
    }
    if (step.status === 'inconsistent') {
      // Never "-2 L". Say what is odd and the two likely reasons.
      row.note =
        tx('{0} is {1} more than {2}. One of the two measurements is off, or water was added and not recorded.', [to, formatLitres(step.gain_l), from.toLowerCase()])
      return row
    }
    row.amount = formatLitres(step.loss_l)
    row.share = step.loss_pct != null ? tx('{0} of {1}', [formatPct(step.loss_pct), from.toLowerCase()]) : null
    if (step.key === 'boil') {
      if (step.rate_l_per_h != null && step.rate_pct_per_h != null) {
        row.rate =
          `${Number(step.rate_l_per_h.toFixed(2))} L/h, ${formatPct(step.rate_pct_per_h)}/h` +
          (losses.boil_minutes ? tx(' over {0} min', [losses.boil_minutes]) : '')
      } else {
        row.note = tx('The recipe has no boil length, so there is no rate per hour.')
      }
    }
    return row
  })
}

export interface EfficiencyRow {
  key: 'mash' | 'brewhouse'
  label: string
  status: LossStatus
  value: string | null
  /** The recipe's planned efficiency, beside the brewhouse figure. */
  planned: string | null
  note: string | null
  /** Which measurements the figure came from, once there is one. */
  basis: string | null
}

const BASIS_NAMES: Record<EfficiencyBasis, string> = {
  pre_boil_gravity: tx('From the pre-boil gravity and volume'),
  og_post_boil: tx('From the OG and the post-boil volume'),
  og_fermenter: tx('From the OG and the volume into the fermenter'),
}

export function efficiencyRows(losses: BrewLosses | null | undefined): EfficiencyRow[] {
  if (!losses) return []
  const candidates: [EfficiencyRow['key'], string, EfficiencyFigure | null | undefined][] = [
    ['mash', tx('Mash efficiency (into the kettle)'), losses.mash_efficiency],
    ['brewhouse', tx('Brewhouse efficiency (into the fermenter)'), losses.brewhouse_efficiency],
  ]
  // A drink with no mash has no efficiency: no row, not a row that says nothing.
  const rows = candidates.filter(
    (row): row is [EfficiencyRow['key'], string, EfficiencyFigure] => row[2] != null
  )
  return rows.map(([key, label, figure]) => {
    const row: EfficiencyRow = {
      key,
      label,
      status: figure.status,
      value: null,
      planned: null,
      note: null,
      basis: figure.basis && figure.status === 'recorded' ? BASIS_NAMES[figure.basis] : null,
    }
    if (key === 'brewhouse' && losses.planned_efficiency_pct != null) {
      row.planned = tx('planned {0}', [formatPct(losses.planned_efficiency_pct)])
    }
    if (figure.status === 'recorded') {
      row.value = formatPct(figure.pct)
    } else if (figure.status === 'not_recorded') {
      row.note = tx('Needs {0}.', [describeMissing(figure.missing)])
    } else {
      row.note =
        tx('Works out at {0}, which no mash can do. Check the OG and the volumes.', [formatPct(figure.implausible_pct) ?? tx('an impossible figure')])
    }
    return row
  })
}

/** The volume columns of a batch the chain reads. */
export type BatchVolumes = Partial<Record<VolumeKey | 'packaged_volume_l', number | null>>

/** The five volumes of the chain, as recorded on the batch. */
export function volumeChain(batch: BatchVolumes | null | undefined) {
  const b: BatchVolumes = batch ?? {}
  return [
    ...EDITABLE_VOLUMES.map((v) => ({ key: v.key, label: v.label, value: formatLitres(b[v.key]) })),
    { key: 'packaged_volume_l', label: tx('Packaged'), value: formatLitres(b.packaged_volume_l) },
  ]
}

// ---------------------------------------------------------------------------
// Where the liquid went, from the water in to the keg
// ---------------------------------------------------------------------------

/** What the first recorded volume is, after its litres: "36 L of water in". */
const START_NAMES: Record<ChainPoint, string> = {
  water_in: tx('of water in'),
  pre_boil: tx('in the kettle before the boil'),
  post_boil: tx('in the kettle after the boil'),
  fermenter: tx('into the fermenter'),
  packaged: tx('packaged'),
}

/** What the last recorded volume is, as the breakdown's final row. */
const END_NAMES: Record<ChainPoint, string> = {
  water_in: tx('Water in'),
  pre_boil: tx('In the kettle before the boil'),
  post_boil: tx('In the kettle after the boil'),
  fermenter: tx('Into the fermenter'),
  packaged: tx('Packaged'),
}

const MISSING_POINT_NAMES: Record<string, string> = {
  pre_boil_volume_l: tx('pre-boil volume'),
  post_boil_volume_l: tx('post-boil volume'),
  fermenter_volume_l: tx('volume into the fermenter'),
}

export interface WhereItWentDisplayRow {
  key: string
  label: string
  status: LossStatus
  /** `6 L`, or null for a row with no litres to show. */
  amount: string | null
  /** The share of the start as a number, for the bar's width. */
  pct: number | null
  /** `16.7 %` */
  share: string | null
  note: string | null
}

export interface WhereItWentDisplay {
  /** `36 L of water in` */
  start: string
  end: { label: string; amount: string | null; pct: number | null; share: string | null } | null
  rows: WhereItWentDisplayRow[]
  /** Said once under the list when the rows do not add up. */
  note: string | null
}

/** The server joins the steps of a span: "Evaporation + trub, chiller and hoses". */
const lossLabel = (label: string) =>
  label
    .split(' + ')
    .map((part, i) => {
      if (!i) return tx(part)
      const word = tx(part.charAt(0).toUpperCase() + part.slice(1))
      return word.charAt(0).toLowerCase() + word.slice(1)
    })
    .join(' + ')

/**
 * The batch page's "where it went" list: each loss as litres and a share of
 * the first recorded volume, and what reached the last one. Null until two
 * volumes are recorded. The rows and their arithmetic are the backend's
 * (`where_it_went`); this only words them.
 */
export function whereItWentRows(losses: BrewLosses | null | undefined): WhereItWentDisplay | null {
  const went = losses?.where_it_went
  if (!went || !went.start || !went.end || went.status === 'not_recorded') return null
  const rows = went.rows.map((r) => {
    let note: string | null = null
    if (r.status === 'inconsistent' && r.gain_l != null) {
      note =
        tx('{0} more came out than went in. One of the two measurements is off, or water was added and not recorded.', [formatLitres(r.gain_l)])
    } else if (r.status === 'inconsistent') {
      note = tx('The parts measured inside add up to {0} more than was lost here.', [formatLitres(r.excess_l)])
    } else if (r.merged_over.length) {
      const names = r.merged_over.map((m) => MISSING_POINT_NAMES[m] ?? m.replace(/_/g, ' '))
      note = tx('Together, because the {0} was not recorded.', [names.join(' and the ')])
    }
    const ok = r.status === 'recorded'
    return {
      key: r.key,
      label: lossLabel(r.label),
      status: r.status,
      amount: ok ? formatLitres(r.litres) : null,
      pct: ok ? r.pct : null,
      share: ok ? formatPct(r.pct) : null,
      note,
    }
  })
  return {
    start: `${formatLitres(went.start.litres)} ${START_NAMES[went.start.volume]}`,
    end: {
      label: END_NAMES[went.end.volume],
      amount: formatLitres(went.end.litres),
      pct: went.end.pct ?? null,
      share: formatPct(went.end.pct),
    },
    rows,
    note:
      went.status === 'inconsistent'
        ? tx('Some numbers do not add up, so the shares do not make 100 %. The rows marked say which.')
        : null,
  }
}

/** `21:07`, in 24 hours, in the reader's zone (or `timeZone`). */
export function formatClock(iso: string | null | undefined, timeZone?: string): string | null {
  if (!iso) return null
  const when = new Date(iso)
  if (Number.isNaN(when.getTime())) return null
  return when.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', hour12: false, timeZone })
}

/** The fields `recordedTimes` reads. */
export type BatchWithTimes = BatchVolumes & {
  brew_day_state?: Record<string, unknown> | null
  packaging_date?: string | null
}

/**
 * When each volume was recorded: `at 14:32` for one saved from the brew day
 * (the time the prompt saved it, kept in `brew_day_state.volumesRecordedAt`),
 * `on 10 Jan` for the packaged volume (its packaging date). Only for a
 * volume that is still recorded; one typed in later on the batch page has no
 * time, because nobody knows when it was measured.
 */
export function recordedTimes(batch: BatchWithTimes | null | undefined, timeZone?: string) {
  const out: Partial<Record<string, string>> = {}
  const state = batch?.brew_day_state
  const stamps = (state && typeof state === 'object' ? state.volumesRecordedAt : null) as
    | Record<string, unknown>
    | null
    | undefined
  for (const { key } of EDITABLE_VOLUMES) {
    const value = batch?.[key]
    const stamp = stamps?.[key]
    if (value == null || typeof stamp !== 'string') continue
    const clock = formatClock(stamp, timeZone)
    if (clock) out[key] = tx('at {0}', [clock])
  }
  if (batch?.packaged_volume_l != null && batch?.packaging_date) {
    const day = new Date(`${batch.packaging_date}T12:00:00Z`)
    if (!Number.isNaN(day.getTime())) {
      out.packaged_volume_l = tx('on {0}', [
        day.toLocaleDateString(uiLocale('en-GB'), { day: 'numeric', month: 'short', timeZone: 'UTC' }),
      ])
    }
  }
  return out
}

// ---------------------------------------------------------------------------
// Equipment: "measured over N brews"
// ---------------------------------------------------------------------------

export interface MeasuredFigure {
  mean: number | null
  brews: number
}

export type EquipmentMeasured = Record<string, MeasuredFigure>

type FigureUnit = 'L' | 'L/h' | 'L/kg' | '%' | '%/h'

// Evaporation is one row with both units (`9.6 %/h, 5.5 L/h`): the two come
// from the same brews, and %/h is the unit `evap_rate` above is typed in.
const EQUIPMENT_FIGURES: { key: string; label: string; unit: FigureUnit; also?: [string, FigureUnit] }[] = [
  {
    key: 'evaporation_pct_per_h',
    label: tx('Evaporation'),
    unit: '%/h',
    also: ['evaporation_l_per_h', 'L/h'],
  },
  // The mash loss per kg of grain (#457): what the batch planner uses as its
  // grain absorption.
  { key: 'grain_absorption_l_per_kg', label: tx('Mash loss per kg of grain'), unit: 'L/kg' },
  { key: 'trub_chiller_loss_l', label: tx('Trub, chiller and hoses'), unit: 'L' },
  { key: 'kettle_left_l', label: tx('Left in the kettle'), unit: 'L' },
  { key: 'fermenter_loss_l', label: tx('Fermenter sludge and transfer'), unit: 'L' },
  { key: 'fermenter_left_l', label: tx('Left in the fermenter'), unit: 'L' },
  { key: 'mash_efficiency_pct', label: tx('Mash efficiency'), unit: '%' },
  { key: 'brewhouse_efficiency_pct', label: tx('Brewhouse efficiency'), unit: '%' },
]

export interface EquipmentMeasuredRow {
  key: string
  label: string
  /** `9.6 %/h`, or null when no brew on this gear recorded it. */
  value: string | null
  /** `over 3 brews`, or `not measured yet`. */
  basis: string
}

/**
 * The read-only "measured over N brews" rows of an equipment profile.
 *
 * Each figure carries its own count, because one brew may record the boil
 * and not the fermenter. A figure with 0 brews reads "not measured yet",
 * never 0 -- a 0 %/h evaporation is the very number the Brewfather import
 * left on every profile.
 */
export function equipmentMeasuredRows(
  measured: EquipmentMeasured | null | undefined
): EquipmentMeasuredRow[] {
  // Litres to two decimals without trailing zeros, percentages to one; null
  // for a figure no brew recorded.
  const show = (figure: MeasuredFigure | undefined, unit: FigureUnit): string | null => {
    const mean = figure?.mean
    if (!figure?.brews || mean === null || mean === undefined || !Number.isFinite(Number(mean))) {
      return null
    }
    const number = unit.startsWith('%')
      ? Number(mean).toFixed(1)
      : String(Number(Number(mean).toFixed(2)))
    return `${number} ${unit}`
  }

  return EQUIPMENT_FIGURES.map(({ key, label, unit, also }) => {
    const figure = measured?.[key]
    let value = show(figure, unit)
    const extra = also ? show(measured?.[also[0]], also[1]) : null
    if (value && extra) value = `${value}, ${extra}`
    const brews = figure?.brews ?? 0
    return {
      key,
      label,
      value,
      basis: value ? tx('over {0}', [plural(brews, 'brew')]) : tx('not measured yet'),
    }
  })
}

/** True when any brew on the gear has measured anything at all. */
export function hasEquipmentMeasurements(measured: EquipmentMeasured | null | undefined): boolean {
  return Object.values(measured ?? {}).some((f) => (f?.brews ?? 0) > 0)
}

/** True when any of the five volumes has been recorded. */
export function hasAnyVolume(batch: BatchVolumes | null | undefined): boolean {
  return volumeChain(batch).some((v) => v.value !== null)
}

// ---------------------------------------------------------------------------
// Equipment: the measured figures, offered for the profile
// ---------------------------------------------------------------------------

/** The profile settings a measured figure can be copied into. */
export type SuggestibleField = 'evap_rate' | 'trub_chiller_loss' | 'brewhouse_efficiency' | 'mash_efficiency'

export interface MeasuredSuggestion {
  field: SuggestibleField
  label: string
  /** The value that would be saved: the measured mean, as the API gives it. */
  value: number
  /** `10.6 %/h (3.1 L/h)` */
  measured: string
  /** What the profile says now: `0.0 %/h`, or `not set`. */
  current: string
  /** `over 4 brews` */
  basis: string
}

const SUGGESTIONS: { field: SuggestibleField; figure: string; label: string; unit: '%/h' | 'L' | '%' }[] = [
  { field: 'evap_rate', figure: 'evaporation_pct_per_h', label: tx('Evaporation'), unit: '%/h' },
  { field: 'trub_chiller_loss', figure: 'trub_chiller_loss_l', label: tx('Trub/chiller loss'), unit: 'L' },
  { field: 'brewhouse_efficiency', figure: 'brewhouse_efficiency_pct', label: tx('Brewhouse efficiency'), unit: '%' },
  { field: 'mash_efficiency', figure: 'mash_efficiency_pct', label: tx('Mash efficiency'), unit: '%' },
]

/** The profile fields `measuredSuggestions` reads. */
export type SuggestionProfile = Partial<Record<SuggestibleField, number | null>> & {
  measured_from_brews?: EquipmentMeasured | null
}

/**
 * The measured figures that differ from what the profile has typed in,
 * offered as a suggestion to copy across (#457).
 *
 * A suggestion, never an overwrite: the card shows each one with a button,
 * and nothing is saved until the brewer confirms it. A figure no brew
 * measured is not offered, nor one that already matches at the precision
 * the card shows (one decimal for a percentage, two for litres).
 */
export function measuredSuggestions(profile: SuggestionProfile | null | undefined): MeasuredSuggestion[] {
  const measured = profile?.measured_from_brews ?? {}
  const out: MeasuredSuggestion[] = []
  for (const { field, figure, label, unit } of SUGGESTIONS) {
    const found = measured[figure]
    const mean = found?.mean
    if (!found?.brews || mean === null || mean === undefined || !Number.isFinite(Number(mean))) continue
    const places = unit === 'L' ? 2 : 1
    const show = (v: number) =>
      unit === 'L' ? `${Number(v.toFixed(places))} L` : `${v.toFixed(places)} ${unit}`
    const typed = profile?.[field]
    const hasTyped = typed !== null && typed !== undefined && Number.isFinite(Number(typed))
    if (hasTyped && Number(Number(typed).toFixed(places)) === Number(Number(mean).toFixed(places))) continue
    let shown = show(Number(mean))
    if (field === 'evap_rate') {
      const litres = measured.evaporation_l_per_h?.mean
      if (litres != null && Number.isFinite(Number(litres))) shown += ` (${Number(Number(litres).toFixed(2))} L/h)`
    }
    out.push({
      field,
      label,
      value: Number(mean),
      measured: shown,
      current: hasTyped ? show(Number(typed)) : tx('not set'),
      basis: tx('over {0}', [plural(found.brews, 'brew')]),
    })
  }
  return out
}
