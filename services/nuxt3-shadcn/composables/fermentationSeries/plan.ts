/**
 * The fermentation plan on the chart: its types as the plan endpoint sends
 * them, and the target lines, step bands and "now" line it adds (part of
 * `composables/useFermentationSeries`).
 */
import { ms, num } from './shared'
import { AXIS_IDS, nowColours, TARGET_COLORS, TARGET_COLORS_DARK } from './palette'
import { PSI_PER_BAR } from '~/lib/pressure'
import { dashType, type ChartBand, type ChartLine } from '~/lib/chartParts'
import { palette, withOpacity } from '~/lib/palette'
import { tx } from '@/lib/translate'

// ---------------------------------------------------------------------------
// The fermentation plan (GET /batches/{id}/fermentation/plan)
// ---------------------------------------------------------------------------

export interface PlanStep {
  index: number
  step_order: number
  name: string
  step_type: string | null
  temperature_c: number | null
  pressure_psi: number | null
  pressure_bar: number | null
  ramp_days: number
  hold_days: number
  total_days: number
  notes: string | null
  start: string | null
  hold_start: string | null
  end: string | null
}

export interface PlanTargetPoint {
  time: string
  temperature_c: number | null
  /**
   * The top of a temperature range, when the target is a range rather than
   * one value (bottles carbonating at 18-22 C); `temperature_c` is then its
   * bottom. Never sent by the fermentation plan endpoint.
   */
  temperature_max_c?: number | null
  pressure_psi: number | null
  pressure_bar: number | null
  step_index: number
}

export interface FermentationPlan {
  batch_id: number
  profile: { id: number; name: string; is_pressurized?: boolean | null } | null
  started_at: string | null
  now: string
  status: 'no_profile' | 'not_started' | 'in_progress' | 'complete'
  ends_at: string | null
  steps: PlanStep[]
  current_index: number | null
  current_phase: 'ramp' | 'hold' | null
  day_of_step: number | null
  next_index: number | null
  next_starts_at: string | null
  target: PlanTargetPoint[]
}

/**
 * A piece of ECharts options as this module writes it: plain data. The
 * facade (`useFermentationSeries`) hands it to callers as it always typed it.
 */
export type ChartRecord = Record<string, unknown>

/** What `planOverlay` adds to the chart. */
export interface PlanOverlay {
  /** The target lines, as ECharts line series. */
  series: ChartRecord[]
  /** One band per step (drawn as the chart's mark areas). */
  plotBands: ChartBand[]
  /** The "now" line (drawn as a mark line). */
  plotLines: ChartLine[]
  hasPressure: boolean
}

/** Alternating light tints, so neighbouring steps can be told apart. */
const BAND_OPACITY = [0.07, 0.14]

/**
 * What the plan adds to the combined chart: the target temperature (and
 * target pressure, when the profile has any) as stepped lines that ramp where
 * the profile ramps, one shaded band per step with its name, and a "now" line.
 *
 * The target series are not per source: one plan covers every fermenter of a
 * batch, which is the point -- FermZilla A and B are both judged against it.
 */
export function planOverlay(
  plan: FermentationPlan | null | undefined,
  now = Date.now(),
  dark = false
): PlanOverlay {
  const { temperature: targetTemperatureColor, pressure: targetPressureColor } = dark
    ? TARGET_COLORS_DARK
    : TARGET_COLORS
  const nowColour = nowColours(dark)
  const empty: PlanOverlay = { series: [], plotBands: [], plotLines: [], hasPressure: false }
  if (!plan || !Array.isArray(plan.target) || plan.target.length === 0) return empty

  const temperature = plan.target
    .map((p) => [ms(p.time), num(p.temperature_c)] as [number | null, number | null])
    .filter(([t]) => t != null) as [number, number | null][]
  const pressure = plan.target
    .map((p) => [ms(p.time), num(p.pressure_bar)] as [number | null, number | null])
    .filter(([t]) => t != null) as [number, number | null][]
  const hasPressure = pressure.some(([, v]) => v != null)
  // A range (the conditioning page's 18-22 C for bottles): its top as a
  // second line, and the two named apart.
  const temperatureMax = plan.target
    .map((p) => [ms(p.time), num(p.temperature_max_c)] as [number | null, number | null])
    .filter(([t]) => t != null) as [number, number | null][]
  const hasRange = temperatureMax.some(([, v]) => v != null)

  const temperatureLine = (id: string, name: string, data: [number, number | null][]): ChartRecord => ({
    type: 'line',
    id,
    name,
    data,
    yAxisId: AXIS_IDS.temperature,
    itemStyle: { color: targetTemperatureColor },
    // Long dashes: the measured temperature is short-dashed.
    lineStyle: { color: targetTemperatureColor, width: 2, type: dashType('longDash', 2) },
    showSymbol: false,
    // A gap where a step has no temperature, never a line to zero.
    connectNulls: false,
    z: 2,
  })
  const series: ChartRecord[] = [
    temperatureLine(
      'target-temperature',
      hasRange ? tx('Target temperature, lowest') : tx('Target temperature'),
      temperature
    ),
  ]
  if (hasRange) {
    series.push(
      temperatureLine('target-temperature-max', tx('Target temperature, highest'), temperatureMax)
    )
  }
  if (hasPressure) {
    series.push({
      type: 'line',
      id: 'target-pressure',
      name: tx('Target pressure'),
      data: pressure,
      yAxisId: AXIS_IDS.pressure,
      itemStyle: { color: targetPressureColor },
      lineStyle: { color: targetPressureColor, width: 1.5, type: dashType('shortDot', 1.5) },
      // Pressure is set, not ramped: hold the value until the next point.
      step: 'end',
      showSymbol: false,
      z: 2,
    })
  }

  // Bands are scenery only: no mouse events. A band with events catches the
  // pointer over its whole span, and the bands cover the whole plan, so the
  // crosshair and tooltip never appeared (owner, 7 Dec 2026). The step under
  // the pointer is named in the tooltip instead (fermentationTooltip).
  const plotBands: ChartBand[] = plan.steps
    .filter((s) => ms(s.start) != null && ms(s.end) != null)
    .map((s, i) => ({
      id: `step-${s.index}`,
      from: ms(s.start)!,
      to: ms(s.end)!,
      color: withOpacity(palette(dark).neutral, BAND_OPACITY[i % BAND_OPACITY.length]),
      label: { text: s.name, color: palette(dark).mutedForeground, fontSize: 10 },
    }))

  const first = ms(plan.steps[0]?.start)
  const last = ms(plan.ends_at)
  const plotLines: ChartLine[] =
    first != null && last != null && now >= first && now <= last
      ? [
          {
            id: 'now',
            value: now,
            color: nowColour.line,
            width: 1,
            dash: 'dash',
            label: { text: tx('now'), color: nowColour.text, fontSize: 10 },
          },
        ]
      : []

  return { series, plotBands, plotLines, hasPressure }
}

/** psi to bar, rounded for display (`lib/pressure`: 1 bar = 14.5038 psi). */
export const psiToBar = (psi: number | null | undefined) =>
  psi == null ? null : Math.round((psi / PSI_PER_BAR) * 100) / 100
