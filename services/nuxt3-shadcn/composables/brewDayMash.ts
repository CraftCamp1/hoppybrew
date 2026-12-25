/**
 * The Mashing card's pure parts (#66): the mash pH readout and the
 * water-chemistry request, the mash steps as chart curves, the learned heat
 * profile and the sparge-water lead time.
 *
 * Extracted from components/batch/BrewDayWorkflow.vue, next to brewDay.ts.
 */
import {
  MASH_PH_MAX,
  MASH_PH_MIN,
  MASH_PH_TARGET,
  RAMP_TO_BOIL_TEMP,
  type BrewDayState,
} from '@/composables/brewDay'
import { tx } from '@/lib/translate'

export interface MashPhReadout {
  measured: number
  inRange: boolean
  offset: number | null
  tone: 'ok' | 'high' | 'low'
  dose: string | null
}

/** The measured mash pH against the target window, with a dose to correct it. */
export function mashPhReadout(measured: number | null, predicted: number | null): MashPhReadout | null {
  if (measured == null || !Number.isFinite(Number(measured))) return null
  const inRange = measured >= MASH_PH_MIN && measured <= MASH_PH_MAX
  const offset = predicted != null ? Math.round((measured - predicted) * 100) / 100 : null
  let tone: 'ok' | 'high' | 'low' = 'ok'
  let dose: string | null = null
  if (measured > MASH_PH_MAX) {
    tone = 'high'
    const mlPer10L = Math.max(0.1, Math.round(((measured - MASH_PH_TARGET) / 0.1) * 10) / 10)
    dose = tx('Add acid to lower it — roughly {0} mL of 88% lactic acid per 10 L of mash, stir, then re-measure.', [mlPer10L])
  } else if (measured < MASH_PH_MIN) {
    tone = 'low'
    const gPer10L = Math.max(0.5, Math.round(((MASH_PH_TARGET - measured) / 0.1) * 10) / 10)
    dose = tx('Raise it — roughly {0} g of baking soda per 10 L of mash, stir, then re-measure.', [gPer10L])
  }
  return { measured, inRange, offset, tone, dose }
}

/** An ion of a water profile, in ppm; older rows may carry it as text. */
type IonValue = number | string | null

/** The ions of the target water profile the mash pH estimate reads. */
export interface MashPhWater {
  calcium?: IonValue
  magnesium?: IonValue
  sodium?: IonValue
  chloride?: IonValue
  sulfate?: IonValue
  bicarbonate?: IonValue
}

/**
 * The fields of a batch fermentable line (`batch.inventory_fermentables`) the
 * mash pH estimate reads. `color` is in the stored malt colour unit, which the
 * caller passes on as `colourUnit`.
 */
export interface MashPhFermentable {
  name?: string | null
  amount?: number | string | null
  color?: number | string | null
  type?: string | null
}

/**
 * The water-chemistry calculator's body for this water and this batch's own
 * grain bill (#429); null without a target water profile or without grain.
 */
export function mashPhRequestBody(
  water: MashPhWater | null,
  fermentables: MashPhFermentable[],
  colourUnit: string
) {
  const grist = fermentables
    .map((f) => ({
      ...(f.name ? { name: String(f.name).slice(0, 200) } : {}),
      weight_kg: Number(f.amount) || 0,
      color: Math.max(0, Number(f.color) || 0),
      ...(f.type ? { type: String(f.type).slice(0, 100) } : {}),
    }))
    .filter((f) => f.weight_kg > 0)
  if (!water || grist.length === 0) return null
  const ion = (value: unknown) => Math.max(0, Number(value) || 0)
  return {
    water_profile: {
      calcium: ion(water.calcium),
      magnesium: ion(water.magnesium),
      sodium: ion(water.sodium),
      chloride: ion(water.chloride),
      sulfate: ion(water.sulfate),
      bicarbonate: ion(water.bicarbonate),
    },
    grist: grist.slice(0, 50),
    color_unit: colourUnit,
    target_ph: MASH_PH_TARGET,
  }
}

/**
 * The fields of a mash step (`GET /mash/{id}/steps`) the brew day reads.
 * Numbers may arrive as strings from older rows, hence `Number()` below.
 */
export interface BrewDayMashStep {
  id?: number | string | null
  name?: string | null
  step_temp?: number | string | null
  step_time?: number | string | null
  ramp_time?: number | string | null
}

/** A mash step's key in `mashActuals`. */
export const mashStepKey = (s: Pick<BrewDayMashStep, 'id'> | null | undefined, i: number) =>
  String(s?.id ?? `idx-${i}`)

export type LearnedRamps = Record<string, { avgMin: number; n: number }>
export type MashActuals = BrewDayState['mashActuals']

/** Learned ramp (minutes) the gear typically takes to reach a given step temp. */
export function learnedRampFor(learned: LearnedRamps, stepTemp: unknown): number | null {
  const r = learned[String(Number(stepTemp))]
  return r && Number.isFinite(r.avgMin) ? r.avgMin : null
}

/** Fold this batch's recorded ramps into the gear's running per-temp average. */
export function foldLearnedRamps(learned: LearnedRamps, steps: BrewDayMashStep[], actuals: MashActuals): LearnedRamps {
  const ramps: LearnedRamps = { ...(learned || {}) }
  steps.forEach((s, i) => {
    const a = actuals[mashStepKey(s, i)]
    const actual = a?.ramp
    const temp = Number(s.step_temp)
    if (actual == null || !Number.isFinite(temp)) return
    const key = String(temp)
    const prev = ramps[key] || { avgMin: 0, n: 0 }
    const n = prev.n + 1
    const avgMin = Math.round(((prev.avgMin * prev.n + actual) / n) * 10) / 10
    ramps[key] = { avgMin, n }
  })
  return ramps
}

export interface MashChartStep {
  name: string
  temperature: number
  hold: number
  ramp: number
}

/** Mash steps → the temperature-profile chart, preferring the gear's learned ramps. */
export function toMashChartSteps(steps: BrewDayMashStep[], learned: LearnedRamps): MashChartStep[] {
  return steps.map((s) => ({
    name: s.name || 'Step',
    temperature: Number(s.step_temp) || 0,
    hold: Number(s.step_time) || 0,
    ramp: learnedRampFor(learned, s.step_temp) ?? (Number(s.ramp_time) || 0),
  }))
}

/** Whether at least one actual ramp or temp has been recorded. */
export function hasAnyMashActual(steps: BrewDayMashStep[], actuals: MashActuals): boolean {
  return steps.some((s, i) => {
    const a = actuals[mashStepKey(s, i)]
    return Boolean(a && (a.ramp != null || a.temp != null))
  })
}

/**
 * The "as-brewed" overlay: each step uses the actual ramp/temp recorded,
 * falling back to the planned value; null until one actual exists.
 */
export function toMashActualChartSteps(steps: BrewDayMashStep[], actuals: MashActuals): MashChartStep[] | null {
  if (!hasAnyMashActual(steps, actuals)) return null
  return steps.map((s, i) => {
    const a = actuals[mashStepKey(s, i)] || { ramp: null, temp: null }
    return {
      name: s.name || 'Step',
      temperature: a.temp != null ? a.temp : Number(s.step_temp) || 0,
      hold: Number(s.step_time) || 0,
      ramp: a.ramp != null ? a.ramp : Number(s.ramp_time) || 0,
    }
  })
}

/** Planned mash length including ramps, up to mash-out (ramp-to-boil is not mash). */
export function plannedMashEndMinutes(chartSteps: MashChartStep[]): number {
  return chartSteps
    .filter((s) => s.temperature < RAMP_TO_BOIL_TEMP)
    .reduce((sum, s) => sum + s.hold + (Number(s.ramp) || 0), 0)
}

/** Minutes into the mash at which to start heating the sparge water. */
export function spargeHeatAtMinutes(leadMinutes: unknown, plannedEnd: number): number | null {
  const lead = Number(leadMinutes)
  if (!Number.isFinite(lead) || lead <= 0 || plannedEnd <= 0) return null
  return Math.max(0, plannedEnd - lead)
}
