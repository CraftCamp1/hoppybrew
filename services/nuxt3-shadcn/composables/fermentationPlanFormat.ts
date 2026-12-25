/**
 * How the fermentation plan is put into words, shared by the status strip
 * above the chart and the Plan view's cards, so both say the same thing.
 */
import type { FermentationPlan, PlanStep } from './useFermentationSeries'
import { formatPressure, type PressureUnit } from '~/lib/pressure'
import { tx, uiLocale } from '@/lib/translate'

const DATE_FMT: Intl.DateTimeFormatOptions = {
  weekday: 'short',
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
}

/** "Tue, 9 Dec, 14:00"; an em dash when there is no date. */
export const formatWhen = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString(uiLocale(), DATE_FMT) : '—'

/** "9 Dec". */
export const formatDay = (iso: string | null | undefined) =>
  iso
    ? new Date(iso).toLocaleDateString(uiLocale(), { day: 'numeric', month: 'short' })
    : '—'

/** "18 °C", "18.5 °C". */
export const formatTemp = (t: number | null | undefined) =>
  t == null ? '—' : `${Number(t).toFixed(t % 1 === 0 ? 0 : 1)} °C`

/**
 * A step's target pressure, "10 psi (0.69 bar)" (`lib/pressure`), the
 * preferred unit first; null for a step with no pressure.
 */
export const formatStepPressure = (step: PlanStep, first: PressureUnit = 'psi') =>
  formatPressure(step.pressure_psi, first)

/** "1 day", "2.5 days". */
export const formatDays = (d: number) => {
  const n = Number(d)
  const shown = n % 1 === 0 ? n.toFixed(0) : n.toFixed(1)
  return n === 1 ? tx('1 day') : tx('{0} days', [shown])
}

/** "in 3 days", "in 5 hours", "now", counted from the plan's `now`. */
export const relativeTo = (iso: string | null | undefined, nowIso: string | null | undefined) => {
  if (!iso || !nowIso) return ''
  const diff = new Date(iso).getTime() - new Date(nowIso).getTime()
  if (diff <= 0) return tx('now')
  const hours = diff / 3_600_000
  if (hours < 1) return tx('in {0} min', [Math.max(1, Math.round(hours * 60))])
  if (hours < 36) return Math.round(hours) === 1 ? tx('in 1 hour') : tx('in {0} hours', [Math.round(hours)])
  return tx('in {0} days', [Math.round(hours / 24)])
}

/** A step's length in whole days, for "day X of Y". */
export const stepDays = (step: PlanStep | null) =>
  step ? Math.max(1, Math.ceil(Number(step.total_days) || 0)) : 0

export const currentStep = (plan: FermentationPlan | null | undefined): PlanStep | null => {
  const i = plan?.current_index
  return i != null ? plan!.steps[i] ?? null : null
}

export const nextStep = (plan: FermentationPlan | null | undefined): PlanStep | null => {
  const i = plan?.next_index
  return i != null ? plan!.steps[i] ?? null : null
}

/** The temperature the current step ramps from, when there is one. */
export const previousTemperature = (plan: FermentationPlan | null | undefined) => {
  const i = plan?.current_index
  if (i == null || i === 0) return null
  return plan!.steps[i - 1]?.temperature_c ?? null
}

/** "18 °C", or "Ramping 18 °C → 20 °C" while the current step ramps. */
export const targetTemperatureText = (plan: FermentationPlan | null | undefined) => {
  const step = currentStep(plan)
  if (!step) return '—'
  const from = previousTemperature(plan)
  if (plan?.current_phase === 'ramp' && from != null) {
    return tx('Ramping {0} → {1}', [formatTemp(from), formatTemp(step.temperature_c)])
  }
  return formatTemp(step.temperature_c)
}
