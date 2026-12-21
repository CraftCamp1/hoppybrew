/**
 * The conditioning page's trend: the readings typed in since the beer was
 * packaged, the targets they are judged by, and the estimated carbonation
 * curve (part of `composables/useFermentationSeries`' chart, reshaped for a
 * beer that is in kegs or bottles).
 *
 * The chart itself is the fermentation chart's (`chartOptions`): the keg
 * readings go in as its one "Manual" source, and the targets as a plan with
 * no steps, so the target lines, the tooltip, the zoom and the phone layout
 * are the same code. What this adds on top (`withCarbonation`, merged in the
 * way `withAnnotations` merges the notes) is the one thing the fermentation
 * chart has no place for: the carbonation estimate, on an axis of its own.
 *
 * Nothing of the fermentation is drawn here: no hydrometer series, no
 * gravity, no fermenter colours. That history stays on the fermentation
 * page.
 *
 * The estimate comes from `GET /batches/{id}/conditioning/carbonation`
 * (`modules/carbonation_estimate.py` has the model). It is an estimate, and
 * every label made from it says so.
 */
import type { ChartData } from './sources'
import type { ChartRecord, FermentationPlan } from './plan'
import { alignedExtent, dashType, niceExtent, type ChartLine } from '~/lib/chartParts'
import { escapeHtml } from './tooltip'
import { PHONE_AXIS_FONT_SIZE } from './chartOptions'
import { AXIS_IDS, METRIC_COLORS, METRIC_COLORS_DARK } from './palette'

// ---------------------------------------------------------------------------
// The estimate (GET /batches/{id}/conditioning/carbonation)
// ---------------------------------------------------------------------------

export type CarbonationOutcome = 'carbonating' | 'ready' | 'short' | 'over' | 'too_cold'

export interface CarbonationEstimate {
  batch_id: number
  /** False when there is nothing to estimate from; `reason` says why. */
  available: boolean
  reason?: 'no_packaging_record' | 'not_carbonated' | null
  method?: 'keg' | 'bottles' | null
  target?: {
    volumes: number
    source: 'batch' | 'request' | 'default'
    /** Kegs: the keg temperature and the regulator pressure that holds the target. */
    temperature_c?: number | null
    pressure_psi?: number | null
    pressure_bar?: number | null
    /** Bottles: the range to keep them in. */
    temperature_range_c?: number[] | null
  } | null
  started_at?: string | null
  /** Now, or when a finished batch left conditioning. */
  as_of?: string | null
  start?: {
    volumes: number
    source: 'override' | 'estimate'
    estimated_volumes: number
    temperature_c: number
    pressure_psi: number
    pressure_bar: number
    temperature_source: 'readings' | 'plan' | 'bottling' | 'default'
    pressure_source: 'reading' | 'plan' | 'none'
  } | null
  current_volumes?: number | null
  percent?: number | null
  settles_at_volumes?: number | null
  conditions?: {
    temperature_c: number
    pressure_psi?: number | null
    pressure_bar?: number | null
    source: 'reading' | 'record' | 'target' | 'default'
  } | null
  outcome?: CarbonationOutcome | null
  ready_at?: string | null
  time_constant_days?: number | null
  curve: { time: string; volumes: number }[]
}

const time = (iso: string | null | undefined): number | null => {
  if (!iso) return null
  const t = new Date(iso).getTime()
  return Number.isFinite(t) ? t : null
}

// ---------------------------------------------------------------------------
// The readings, as the chart's data
// ---------------------------------------------------------------------------

/** The fields of a reading the conditioning chart reads. */
export interface ConditioningReading {
  id: number
  timestamp: string
  temperature?: number | null
  pressure_bar?: number | null
  excluded?: boolean
}

/**
 * The conditioning page's readings as chart data: temperature and, for kegs,
 * pressure. Gravity and pH are left out even when a reading has them (the
 * table shows them), and every reading is the batch's own: no fermenter.
 * Hidden readings are left out and listed, as the chart-data endpoint does.
 */
export function conditioningChartData(
  readings: ConditioningReading[],
  options: { pressure?: boolean } = {}
): ChartData {
  const withPressure = options.pressure ?? true
  const shown = readings
    .filter((r) => !r.excluded)
    .slice()
    .sort((a, b) => new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime())
  const blank = shown.map(() => null)
  return {
    timestamps: shown.map((r) => r.timestamp),
    gravity: blank,
    temperature: shown.map((r) => r.temperature ?? null),
    ph: blank,
    abv: blank,
    attenuation: blank,
    device_id: blank,
    reading_id: shown.map((r) => r.id),
    flat_reading_id: [],
    pressure_bar: shown.map((r) => (withPressure ? r.pressure_bar ?? null : null)),
    devices: {},
    excluded_reading_id: readings.filter((r) => r.excluded).map((r) => r.id),
  }
}

// ---------------------------------------------------------------------------
// The chart's span and the targets
// ---------------------------------------------------------------------------

/**
 * From when to when the chart runs: from the day conditioning started (or
 * the moment the estimate starts, or the first reading) to the end of the
 * estimated curve, and to now at least while the beer is conditioning.
 * Null when nothing dates it.
 */
export function conditioningSpan(input: {
  /** Local midnight of the day conditioning started (ms). */
  start: number | null
  estimate: CarbonationEstimate | null
  /** The readings' times (ms). */
  readings: number[]
  now: number
  /** The beer is conditioning now, so the chart runs up to now. */
  current: boolean
}): { start: number; end: number } | null {
  const curve = input.estimate?.curve ?? []
  const starts = [input.start, time(input.estimate?.started_at), ...input.readings].filter(
    (t): t is number => t != null
  )
  if (!starts.length) return null
  const start = Math.min(...starts)
  const ends = [
    time(curve[curve.length - 1]?.time),
    ...input.readings,
    input.current ? input.now : null,
  ].filter((t): t is number => t != null)
  const end = Math.max(start, ...ends)
  // A chart of one instant has no width: a day at least.
  return { start, end: Math.max(end, start + 24 * 3600 * 1000) }
}

/**
 * The targets as the chart takes them: a plan with no steps whose target is
 * flat from one end of the span to the other. The keg temperature and the
 * regulator pressure for kegs; the 18-22 C range, and no pressure, for
 * bottles. Null when there is no target or no span.
 */
export function conditioningPlan(
  estimate: CarbonationEstimate | null,
  span: { start: number; end: number } | null,
  now: number
): FermentationPlan | null {
  const target = estimate?.target
  if (!target || !span) return null
  const range = target.temperature_range_c
  const temperature = range?.length === 2 ? range[0] : target.temperature_c ?? null
  const max = range?.length === 2 ? range[1] : null
  if (temperature == null && target.pressure_bar == null) return null
  const point = (at: number) => ({
    time: new Date(at).toISOString(),
    temperature_c: temperature,
    temperature_max_c: max,
    pressure_psi: target.pressure_psi ?? null,
    pressure_bar: target.pressure_bar ?? null,
    step_index: 0,
  })
  return {
    batch_id: estimate.batch_id,
    profile: null,
    started_at: null,
    now: new Date(now).toISOString(),
    status: 'in_progress',
    ends_at: new Date(span.end).toISOString(),
    steps: [],
    current_index: null,
    current_phase: null,
    day_of_step: null,
    next_index: null,
    next_starts_at: null,
    target: [point(span.start), point(span.end)],
  }
}

// ---------------------------------------------------------------------------
// "now" and "ready" on the time axis
// ---------------------------------------------------------------------------

const READY_COLOUR = { light: '#047857', dark: '#34d399' }

/**
 * The vertical lines of the conditioning chart: "now", while the beer is
 * conditioning, and the estimated ready date when there is one ahead of it.
 */
export function carbonationLines(
  estimate: CarbonationEstimate | null,
  options: { now: number; current: boolean; dark?: boolean }
): ChartLine[] {
  const lines: ChartLine[] = []
  if (options.current) {
    lines.push({
      id: 'now',
      value: options.now,
      color: '#ef4444',
      width: 1,
      dash: 'dash',
      label: { text: 'now', color: '#ef4444', fontSize: 10 },
    })
  }
  const ready = estimate?.available ? time(estimate.ready_at) : null
  if (ready != null && (!options.current || ready > options.now)) {
    const colour = options.dark ? READY_COLOUR.dark : READY_COLOUR.light
    lines.push({
      id: 'carbonation-ready',
      value: ready,
      color: colour,
      width: 1,
      dash: 'dash',
      label: { text: 'ready (estimate)', color: colour, fontSize: 10 },
    })
  }
  return lines
}

// ---------------------------------------------------------------------------
// The carbonation curve
// ---------------------------------------------------------------------------

/** The axis and series ids the curve adds to the chart. */
/**
 * The least the temperature axis spans on the conditioning chart, in degrees.
 * A keg in a fridge reads the same for weeks; fitted to the readings alone
 * the axis would run from 2.99 to 3.01.
 */
export const CONDITIONING_MIN_SPAN = { [AXIS_IDS.temperature]: 2 }

export const CO2_AXIS_ID = 'co2-axis'
export const CO2_SERIES_ID = 'carbonation'
export const CO2_AHEAD_SERIES_ID = 'carbonation-ahead'
export const CO2_SERIES_NAME = 'Carbonation (estimate)'

/** The curve's colour: the chart palette's aqua, unused on this page otherwise. */
export const carbonationColour = (dark = false) =>
  dark ? METRIC_COLORS_DARK.ph : METRIC_COLORS.ph

/** The estimate at `x` (ms), a straight line between its points; null outside it. */
export function carbonationAt(points: [number, number][], x: number): number | null {
  for (let i = 0; i < points.length; i++) {
    const [x0, y0] = points[i]
    if (x0 === x) return y0
    const next = points[i + 1]
    if (!next || x < x0 || x > next[0]) continue
    return y0 + ((next[1] - y0) * (x - x0)) / (next[0] - x0)
  }
  return null
}

export interface CarbonationView {
  dark?: boolean
  /** Laid out for a phone: no axis title, the unit in the tick label. */
  compact?: boolean
  /** Switched off in the toolbar: the chart is returned as it came. */
  hidden?: boolean
}

/**
 * The chart options with the legend showing the markers of the series that
 * are markers only. The shared legend draws each line's stroke without its
 * point marker, which suits a chart of device lines; here every measured
 * series is a handful of spot checks, and a stroke of no width would leave
 * "Temperature" and "Pressure" without a key. Pure.
 */
export function withMarkerLegend(options: ChartRecord): ChartRecord {
  const legend = options.legend as ChartRecord | undefined
  if (!legend || !Array.isArray(legend.data) || !Array.isArray(options.series)) return options
  const markersOnly = new Set(
    (options.series as ChartRecord[])
      .filter((s) => s?.showSymbol === true && (s.lineStyle as ChartRecord | undefined)?.width === 0)
      .map((s) => s.name)
  )
  if (!markersOnly.size) return options
  return {
    ...options,
    legend: {
      ...legend,
      data: (legend.data as unknown[]).map((entry) =>
        typeof entry === 'string' && markersOnly.has(entry)
          ? { name: entry, itemStyle: { opacity: 1 } }
          : entry
      ),
    },
  }
}

/** A value axis option's round ends, when it has them. */
const axisEnds = (axis: ChartRecord | undefined) => {
  const min = Number(axis?.min)
  const max = Number(axis?.max)
  const interval = Number(axis?.interval)
  return Number.isFinite(min) && Number.isFinite(max) && interval > 0
    ? Math.round((max - min) / interval)
    : 0
}

/**
 * The chart options with the estimated carbonation curve merged in: an axis
 * of its own on the left (volumes of CO2), the curve as a solid line up to
 * the estimate's "as of" moment and dashed from there (the projection), the
 * target as a horizontal line, and a row in the tooltip. Pure: the options
 * that came in are not changed. Without an estimate, or with the curve
 * switched off, they are returned as they are.
 */
export function withCarbonation(
  options: ChartRecord,
  estimate: CarbonationEstimate | null,
  view: CarbonationView = {}
): ChartRecord {
  const target = estimate?.target?.volumes
  const points = (estimate?.available ? estimate.curve : [])
    .map((p) => [time(p.time), p.volumes] as [number | null, number])
    .filter((p): p is [number, number] => p[0] != null && Number.isFinite(p[1]))
  if (view.hidden || !estimate?.available || points.length < 2 || target == null) return options

  const dark = !!view.dark
  const compact = !!view.compact
  const colour = carbonationColour(dark)
  const asOf = time(estimate.as_of) ?? points[points.length - 1][0]
  const reached = carbonationAt(points, asOf)
  const past = points.filter(([x]) => x < asOf)
  const ahead = points.filter(([x]) => x > asOf)
  // Both halves meet at the "as of" moment, so the line has no gap there.
  if (reached != null) {
    past.push([asOf, reached])
    ahead.unshift([asOf, reached])
  }

  const yAxis: ChartRecord[] = Array.isArray(options.yAxis)
    ? [...(options.yAxis as ChartRecord[])]
    : []
  const values = [...points.map(([, y]) => y), target]
  const low = Math.min(...values)
  const high = Math.max(...values)
  // On the grid lines the first axis draws, when it has round ends to share.
  const intervals = axisEnds(yAxis.find((a) => a?.show !== false))
  const ends = (intervals ? alignedExtent(low, high, intervals) : null) ?? niceExtent(low, high)
  const label = (yAxis[0]?.axisLabel ?? {}) as ChartRecord
  yAxis.push({
    type: 'value',
    id: CO2_AXIS_ID,
    show: true,
    position: 'left',
    name: compact ? '' : 'CO2 (volumes, estimate)',
    nameLocation: 'middle',
    nameRotate: 90,
    nameGap: 36,
    nameTextStyle: (yAxis[0]?.nameTextStyle as ChartRecord) ?? {},
    axisLabel: {
      ...(label.color ? { color: label.color } : {}),
      ...(compact ? { fontSize: PHONE_AXIS_FONT_SIZE, margin: 4 } : {}),
      formatter: (v: number) => (compact ? `${v} vol` : String(v)),
    },
    axisLine: { show: false },
    axisTick: { show: false },
    // The grid is the first axis's.
    splitLine: { show: false },
    ...(ends ? { min: ends.min, max: ends.max, interval: ends.interval } : { scale: true }),
  })

  const line = (id: string, data: [number, number][], projected: boolean): ChartRecord => ({
    type: 'line',
    id,
    name: CO2_SERIES_NAME,
    data,
    yAxisId: CO2_AXIS_ID,
    itemStyle: { color: colour },
    lineStyle: {
      color: colour,
      width: 2.5,
      type: projected ? dashType('dash', 2.5) : 'solid',
      ...(projected ? { opacity: 0.75 } : {}),
    },
    showSymbol: false,
    z: 4,
  })
  const curve: ChartRecord[] = []
  if (past.length > 1) curve.push(line(CO2_SERIES_ID, past, false))
  if (ahead.length > 1) curve.push(line(CO2_AHEAD_SERIES_ID, ahead, true))
  if (!curve.length) return options
  // The target rides on the first half drawn: one horizontal line.
  curve[0] = {
    ...curve[0],
    markLine: {
      silent: true,
      symbol: ['none', 'none'],
      animation: false,
      data: [
        {
          id: 'target-co2',
          name: 'Target carbonation',
          yAxis: target,
          lineStyle: { color: colour, width: 1, type: dashType('longDash', 1), opacity: 0.8 },
          label: {
            show: true,
            position: 'insideStartTop',
            formatter: `Target ${target} vol`,
            color: colour,
            fontSize: 10,
          },
        },
      ],
    },
  }

  // Before the marks series (the plan's and the notes' scenery), after the readings.
  const series: ChartRecord[] = Array.isArray(options.series)
    ? [...(options.series as ChartRecord[])]
    : []
  const marks = series.findIndex((s) => s?.id === 'marks')
  series.splice(marks >= 0 ? marks : series.length, 0, ...curve)

  const baseTooltip = (options.tooltip ?? {}) as ChartRecord
  const baseFormatter = baseTooltip.formatter as ((params: unknown) => string) | undefined
  const tooltip = {
    ...baseTooltip,
    formatter(params: unknown) {
      const html = baseFormatter ? baseFormatter(params) : ''
      const first = (Array.isArray(params) ? params[0] : params) as { axisValue?: unknown } | undefined
      const at = carbonationAt(points, Number(first?.axisValue))
      if (!html || at == null) return html
      return (
        `${html}<br/><span style="color:${escapeHtml(colour)}">●</span> ` +
        `Carbonation: <b>≈ ${at.toFixed(2)} vol</b> of ${target} (estimate)`
      )
    },
  }

  const legend = (options.legend ?? {}) as ChartRecord
  return {
    ...options,
    yAxis,
    series,
    tooltip,
    legend: {
      ...legend,
      data: [...(Array.isArray(legend.data) ? legend.data : []), CO2_SERIES_NAME],
    },
  }
}
