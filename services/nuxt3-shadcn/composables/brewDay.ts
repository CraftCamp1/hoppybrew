/**
 * The guided brew day's pure parts (#66): its saved state, the constants and
 * checklists, and the arithmetic behind the timers, the boil timeline, the
 * mash pH readout and the learned heat profile.
 *
 * Extracted from components/batch/BrewDayWorkflow.vue. Nothing here touches
 * Vue or the network, so every rule can be tested on its own.
 */
import type { MashPhFermentable } from '@/composables/brewDayMash'
import type { BatchVolumes } from '@/composables/brewVolumes'
import { tx } from '@/lib/translate'

/**
 * The fields of the batch the brew-day composables read (#239). The workflow
 * hands them the whole batch; ids may be numbers or numeric strings.
 */
export interface BrewDayBatch {
  id?: number | string | null
  /** The saved screen state; `restoreBrewDayState` accepts any shape. */
  brew_day_state?: unknown
  mash_profile_id?: number | string | null
  equipment_id?: number | string | null
  target_water_profile_id?: number | string | null
  recipe?: { boil_time?: number | string | null } | null
}

/** How the brew-day composables read the current batch. */
export type BrewDayBatchSource = () => BrewDayBatch | null | undefined

export interface BrewDayState {
  init: Record<string, boolean>
  brewStartedAt: string | null
  mashStartedAt: string | null
  mashPh: number | null
  mashCorrections: string
  // Per-step actuals recorded live, keyed by mash step id. `ramp` = actual minutes
  // taken to climb to this step, `temp` = actual °C reached. The planned profile only
  // guesses the ramps; these are the real heat behaviour of the brew gear.
  mashActuals: Record<string, { ramp: number | null; temp: number | null }>
  boilStartedAt: string | null
  boilAdditionsDone: Record<string, boolean>
  // Which alarms have already sounded (#324). Persisted with the rest of the
  // brew day deliberately: the tick re-evaluates "is this due?" every
  // second, and the page is reloaded often during a brew, so without a record
  // of what has already fired the mash alarm would beep every second from the
  // moment it came due, and every reload would replay the whole brew's alarms
  // at once. Keyed by event, so resetting one timer re-arms only its own.
  alarmsFired: Record<string, boolean>
  // Minutes the separate sparge kettle needs to reach sparge temperature; the
  // "start heating" alarm goes off this long before the mash is planned to end.
  spargeHeatMinutes: number | null
  // Whirlpool / hopstand after the boil: drop to ~80°C, add aroma hops, recirculate.
  whirlpoolStartedAt: string | null
  whirlpoolTargetTemp: number | null
  whirlpoolActualTemp: number | null
  whirlpoolMinutes: number | null
  whirlpoolHopsDone: Record<string, boolean>
  chillTemp: number | null
  chillTransferred: boolean
  chillPitched: boolean
  cleaning: Record<string, boolean>
  // When each brew-day measurement was saved from its prompt (#457), keyed by
  // the batch column (`pre_boil_volume_l`, `measured_og`, ...), as an ISO
  // time. The values themselves are batch columns; only the time of day is
  // brew-day state, so the batch page can say "pre-boil 29.5 L at 11:05".
  volumesRecordedAt: Record<string, string>
}

// A separate sparge kettle (e.g. a 40 L electric kettle heating ~25 L from cold) takes
// roughly this long to reach 76-78 °C. Editable per brew on the Mashing card.
export const SPARGE_HEAT_DEFAULT_MIN = 45

// Typical mash pH window (room-temp measurement).
export const MASH_PH_MIN = 5.2
export const MASH_PH_MAX = 5.6
export const MASH_PH_TARGET = 5.4
// Transfer to the fermenter once chilled to this (cold break + safe to pitch).
export const CHILL_TARGET_C = 25
// Whirlpool/hopstand defaults: drop to ~80°C, recirculate ~20 min.
export const WHIRLPOOL_DEFAULT_TEMP = 80
export const WHIRLPOOL_DEFAULT_MIN = 20
// The mash profile only takes you to mash-out; a 100 °C "ramp to boil" step
// makes the heat curve continuous through to the boil.
export const RAMP_TO_BOIL_TEMP = 100

/**
 * How late an alarm may be and still ring (#426).
 *
 * The timers are saved with the batch, and "came due while the tab was
 * closed" is a case the alarm is meant to cover: a brewer who reloads during
 * the mash should still hear that it finished. But the same rule rang "Mash
 * complete -- time to mash out" on every fresh visit to a batch whose mash
 * timer had been started in June and never stopped, 137 days late, and with
 * ntfy set up it would have gone to the phone as well.
 *
 * Three hours is longer than any step of a brew day and shorter than the gap
 * to the next one: inside it the alarm is late but still about the brew in
 * front of the brewer, past it the timer is one somebody forgot.
 */
export const ALARM_STALE_AFTER_MIN = 180

// Light end-of-day cleaning checklist ("clean the worst, finish tomorrow").
export const BREW_DAY_CLEANING_TASKS = [
  { key: 'kettle', label: tx('Rinse the kettle / mash tun while still warm') },
  { key: 'chiller', label: tx('Rinse & store the chiller') },
  { key: 'grain', label: tx('Empty & rinse the grain basket') },
  { key: 'tomorrow', label: tx('Leave the deep clean for tomorrow') },
]

export const BREW_DAY_PHASES = [
  { key: 'init', label: tx('Initialization'), icon: 'mdi:clipboard-check-outline' },
  { key: 'mashing', label: tx('Mashing'), icon: 'mdi:pot-steam-outline' },
  { key: 'boil', label: tx('Boil'), icon: 'mdi:fire' },
  { key: 'chilling', label: tx('Chilling'), icon: 'mdi:snowflake' },
  { key: 'cleaning', label: tx('Cleaning'), icon: 'mdi:broom' },
]

// Prep checklist for the Initialization phase (from the brewer's real routine).
export const BREW_DAY_INIT_TASKS = [
  {
    key: 'heatWater',
    label: tx('Heat water to strike temperature'),
    hint: tx('RO water was collected yesterday — add the minerals/salts to build the water profile, then start heating.'),
  },
  {
    key: 'grindGrains',
    label: tx('Grind / mill the grains'),
    hint: tx('Have the milled grain ready to add to the mash.'),
  },
  {
    key: 'layoutIngredients',
    label: tx('Lay out hops, Campden, yeast & nutrients'),
    hint: tx('Everything labelled on the table with its step and timing.'),
  },
  {
    key: 'programMash',
    label: tx('Program the controller with the mash steps'),
    hint: tx('Enter the steps from the selected mash profile into the controller.'),
  },
]

export function defaultBrewDayState(): BrewDayState {
  return {
    init: Object.fromEntries(BREW_DAY_INIT_TASKS.map((t) => [t.key, false])),
    brewStartedAt: null,
    mashStartedAt: null,
    mashPh: null,
    mashCorrections: '',
    mashActuals: {},
    boilStartedAt: null,
    boilAdditionsDone: {},
    alarmsFired: {},
    spargeHeatMinutes: SPARGE_HEAT_DEFAULT_MIN,
    whirlpoolStartedAt: null,
    whirlpoolTargetTemp: WHIRLPOOL_DEFAULT_TEMP,
    whirlpoolActualTemp: null,
    whirlpoolMinutes: WHIRLPOOL_DEFAULT_MIN,
    whirlpoolHopsDone: {},
    chillTemp: null,
    chillTransferred: false,
    chillPitched: false,
    cleaning: Object.fromEntries(BREW_DAY_CLEANING_TASKS.map((t) => [t.key, false])),
    volumesRecordedAt: {},
  }
}

/** The saved `brew_day_state` laid over the defaults, key by key. */
export function restoreBrewDayState(savedState: unknown): BrewDayState {
  const saved = (savedState || {}) as Partial<BrewDayState>
  const base = defaultBrewDayState()
  return {
    init: { ...base.init, ...(saved.init || {}) },
    brewStartedAt: saved.brewStartedAt ?? base.brewStartedAt,
    mashStartedAt: saved.mashStartedAt ?? base.mashStartedAt,
    mashPh: saved.mashPh ?? base.mashPh,
    mashCorrections: saved.mashCorrections ?? base.mashCorrections,
    mashActuals: { ...base.mashActuals, ...(saved.mashActuals || {}) },
    boilStartedAt: saved.boilStartedAt ?? base.boilStartedAt,
    boilAdditionsDone: { ...base.boilAdditionsDone, ...(saved.boilAdditionsDone || {}) },
    alarmsFired: { ...base.alarmsFired, ...(saved.alarmsFired || {}) },
    spargeHeatMinutes: saved.spargeHeatMinutes ?? base.spargeHeatMinutes,
    whirlpoolStartedAt: saved.whirlpoolStartedAt ?? base.whirlpoolStartedAt,
    whirlpoolTargetTemp: saved.whirlpoolTargetTemp ?? base.whirlpoolTargetTemp,
    whirlpoolActualTemp: saved.whirlpoolActualTemp ?? base.whirlpoolActualTemp,
    whirlpoolMinutes: saved.whirlpoolMinutes ?? base.whirlpoolMinutes,
    whirlpoolHopsDone: { ...base.whirlpoolHopsDone, ...(saved.whirlpoolHopsDone || {}) },
    chillTemp: saved.chillTemp ?? base.chillTemp,
    chillTransferred: saved.chillTransferred ?? base.chillTransferred,
    chillPitched: saved.chillPitched ?? base.chillPitched,
    cleaning: { ...base.cleaning, ...(saved.cleaning || {}) },
    volumesRecordedAt: { ...(saved.volumesRecordedAt || {}) },
  }
}

/**
 * The phase the brew is actually in, so a reload mid-mash lands on Mashing
 * rather than on the finished prep checklist (brew day 2026-12-06).
 */
export function brewDayCurrentPhase(state: BrewDayState): string {
  if (state.chillTransferred || state.chillPitched) return 'cleaning'
  if (state.whirlpoolStartedAt || state.chillTemp != null) return 'chilling'
  if (state.boilStartedAt) return 'boil'
  if (state.mashStartedAt) return 'mashing'
  if (BREW_DAY_INIT_TASKS.every((t) => state.init[t.key])) return 'mashing'
  return 'init'
}

/** Whole seconds since `startIso`, never negative; null when not started. */
export function brewDayElapsedSeconds(startIso: string | null, nowMs: number): number | null {
  if (!startIso) return null
  return Math.max(0, Math.floor((nowMs - new Date(startIso).getTime()) / 1000))
}

/** Minutes since `startIso` to one decimal (not clamped); null when not started. */
export function brewDayElapsedMinutes(startIso: string | null, nowMs: number): number | null {
  return startIso
    ? Math.round(((nowMs - new Date(startIso).getTime()) / 60000) * 10) / 10
    : null
}

/** "hh:mm:ss" since `startIso`; null when not started. */
export function formatBrewDayElapsed(startIso: string | null, nowMs: number): string | null {
  const s = brewDayElapsedSeconds(startIso, nowMs)
  if (s == null) return null
  const hh = String(Math.floor(s / 3600)).padStart(2, '0')
  const mm = String(Math.floor((s % 3600) / 60)).padStart(2, '0')
  const ss = String(s % 60).padStart(2, '0')
  return `${hh}:${mm}:${ss}`
}

/** A typed box's number: empty or unparsable is "not set" (null), never 0. */
export function parseBrewDayNumber(v: string): number | null {
  const n = parseFloat(v)
  return v.trim() === '' || !Number.isFinite(n) ? null : n
}

/** The fields of a batch hop line (`batch.inventory_hops`) the boil reads. */
export interface BrewDayHopLine {
  id?: number | string
  name?: string
  amount?: number | string | null
  use?: string | null
  /** Minutes before flame-out; a line without one is not a boil addition. */
  time?: number | string | null
}

/** The fields of a batch misc line (`batch.inventory_miscs`) the boil reads. */
export interface BrewDayMiscLine {
  id?: number | string
  name?: string
  amount?: number | string | null
  unit?: string | null
  use?: string | null
  time?: number | string | null
}

/** A batch fermentable line (`batch.inventory_fermentables`): the brew bill and the mash pH read it. */
export interface BrewDayFermentableLine extends MashPhFermentable {
  id?: number | string
}

/** The fields of a batch yeast line (`batch.inventory_yeasts`) the brew bill reads. */
export interface BrewDayYeastLine {
  id?: number | string
  name?: string
  form?: string | null
  type?: string | null
}

/**
 * The batch as the brew-day workflow and its phase cards read it: the
 * brew-day fields, the recorded volumes (the volume prompts) and the
 * ingredient lines (the brew bill, the boil and the mash pH).
 */
export type BrewDayWorkflowBatch = BrewDayBatch &
  BatchVolumes & {
    inventory_fermentables?: BrewDayFermentableLine[] | null
    inventory_hops?: BrewDayHopLine[] | null
    inventory_miscs?: BrewDayMiscLine[] | null
    inventory_yeasts?: BrewDayYeastLine[] | null
  }

/** A hop destined for the whirlpool/hopstand rather than the boil. */
export const isWhirlpoolHop = (use: unknown) => {
  const u = String(use || '').toLowerCase()
  return u.includes('whirlpool') || u.includes('aroma') || u.includes('hopstand') || u.includes('hop stand')
}

export interface BoilAddition {
  key: string
  name: string
  amount: string
  time: number
}

/**
 * Boil additions (hops + boil miscs) sorted longest-time first (60 → 0). Dry
 * and whirlpool/aroma hops are excluded — they go in fermentation / the whirlpool.
 */
export function brewDayBoilAdditions(hops: BrewDayHopLine[], miscs: BrewDayMiscLine[]): BoilAddition[] {
  const items: BoilAddition[] = []
  for (const h of hops) {
    if (h.time == null) continue
    if (String(h.use || '').toLowerCase().includes('dry')) continue
    if (isWhirlpoolHop(h.use)) continue
    items.push({ key: `hop-${h.id}`, name: h.name, amount: `${h.amount} g`, time: Number(h.time) || 0 })
  }
  for (const m of miscs) {
    if (String(m.use || '').toLowerCase() !== 'boil') continue
    items.push({ key: `misc-${m.id}`, name: m.name, amount: `${m.amount}${m.unit || ''}`, time: Number(m.time) || 0 })
  }
  return items.sort((a, b) => b.time - a.time)
}

/**
 * Additions that share the same time, so the timeline can cluster them side
 * by side instead of stacking them at the same x (where they'd hide each
 * other — e.g. a hop + a fining + a nutrient all at 10 min).
 */
export function groupBoilAdditions(additions: BoilAddition[]) {
  const map = new Map<number, { time: number; items: BoilAddition[] }>()
  for (const a of additions) {
    const g = map.get(a.time) || { time: a.time, items: [] as BoilAddition[] }
    g.items.push(a)
    map.set(a.time, g)
  }
  return [...map.values()]
}

/** The hops whose use is Whirlpool / Aroma / Hopstand (set in planning). */
export function brewDayWhirlpoolHops(hops: BrewDayHopLine[]): BoilAddition[] {
  return hops
    .filter((h) => isWhirlpoolHop(h.use))
    .map((h) => ({ key: `whp-${h.id}`, name: h.name, amount: `${h.amount} g`, time: Number(h.time) || 0 }))
}

/** x position along the boil: an addition at "t min remaining" happens at boilTime−t. */
export function boilAdditionLeftPct(time: number, boilTime: number): number {
  if (!boilTime) return 0
  return Math.max(0, Math.min(100, ((boilTime - time) / boilTime) * 100))
}
