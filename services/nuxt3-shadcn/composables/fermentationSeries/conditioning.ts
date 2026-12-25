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
import { PALETTE } from '~/lib/palette'
import { escapeHtml } from './tooltip'
import { PHONE_AXIS_FONT_SIZE } from './chartOptions'
import { AXIS_IDS, METRIC_COLORS, METRIC_COLORS_DARK, nowColours } from './palette'
import { kegLitresText } from '~/lib/carbonationEstimate'
import { tx } from '@/lib/translate'

// ---------------------------------------------------------------------------
// The estimate (GET /batches/{id}/conditioning/carbonation)
// ---------------------------------------------------------------------------

export type CarbonationOutcome = 'carbonating' | 'ready' | 'short' | 'over' | 'too_cold'

/** One keg of the packaging record, and where its beer is by now. */
export interface CarbonationKeg {
  position: number
  label?: string | null
  size_l: number
  volume_l: number
  /** Shorter for a keg with less in it. */
  time_constant_days: number
  current_volumes: number
  percent?: number | null
  outcome: CarbonationOutcome
  ready_at?: string | null
  /** Index into the estimate's `curves`. */
  curve: number
}

/** One estimated curve: kegs equally full share it. */
export interface CarbonationCurve {
  time_constant_days: number
  /** The positions of the kegs on this curve. */
  kegs: number[]
  points: { time: string; volumes: number }[]
}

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
  /**
   * When the packaging record lists its kegs: each keg's own figures. The
   * fields above are then the slowest keg's, so "ready" means every keg is.
   * Empty (or absent, from an older server) otherwise.
   */
  kegs?: CarbonationKeg[]
  /** One curve per fill level, slowest first; `curve` above is the first. */
  curves?: CarbonationCurve[]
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

const READY_COLOUR = { light: PALETTE.light.goodText, dark: PALETTE.dark.goodText }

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
    const nowColour = nowColours(!!options.dark)
    lines.push({
      id: 'now',
      value: options.now,
      color: nowColour.line,
      width: 1,
      dash: 'dash',
      label: { text: tx('now'), color: nowColour.text, fontSize: 10 },
    })
  }
  const colour = options.dark ? READY_COLOUR.dark : READY_COLOUR.light
  const readyLine = (id: string, at: number | null, text: string) => {
    if (at == null || (options.current && at <= options.now)) return
    lines.push({
      id,
      value: at,
      color: colour,
      width: 1,
      dash: 'dash',
      label: { text, color: colour, fontSize: 10 },
    })
  }
  const curves = kegCurves(estimate)
  if (curves.length > 1) {
    // Kegs that are not equally full: one date per fill level, each named.
    for (const curve of curves) {
      readyLine(
        curve.index === 0 ? 'carbonation-ready' : `carbonation-ready-${curve.index}`,
        time(curve.kegs[0]?.ready_at),
        `${curve.litres} ready (estimate)`
      )
    }
  } else {
    readyLine('carbonation-ready', estimate?.available ? time(estimate.ready_at) : null, 'ready (estimate)')
  }
  return lines
}

/** A curve of the estimate with the kegs that are on it. */
interface KegCurve {
  /** Index into the estimate's `curves`: 0 is the slowest. */
  index: number
  kegs: CarbonationKeg[]
  /** "2 × 19 L" */
  litres: string
  points: [number, number][]
}

const curvePoints = (points: { time: string; volumes: number }[] | undefined) =>
  (points ?? [])
    .map((p) => [time(p.time), p.volumes] as [number | null, number])
    .filter((p): p is [number, number] => p[0] != null && Number.isFinite(p[1]))

/**
 * The estimate's curves when the packaging record lists its kegs, each with
 * its kegs; empty when it lists none (one curve, `estimate.curve`).
 */
function kegCurves(estimate: CarbonationEstimate | null): KegCurve[] {
  if (!estimate?.available || !estimate.kegs?.length || !estimate.curves?.length) return []
  return estimate.curves
    .map((curve, index) => {
      const kegs = estimate.kegs!.filter((keg) => keg.curve === index)
      return { index, kegs, litres: kegLitresText(kegs), points: curvePoints(curve.points) }
    })
    .filter((curve) => curve.kegs.length > 0 && curve.points.length > 1)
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
export const CO2_SERIES_NAME = tx('Carbonation (estimate)')

/**
 * Shades of the curve's colour for kegs that are not equally full: one hue,
 * because it is one measure, and far enough apart in lightness to tell two
 * lines apart. The first is the palette's own.
 */
const KEG_SHADES = {
  light: [METRIC_COLORS.ph, '#2f9f7c', '#063d2d'],
  dark: [METRIC_COLORS_DARK.ph, '#eefff8', '#36a87c'],
}

/**
 * The curve's colour: the pH line's green, as this page has no pH. `index` picks the shade of a second and third fill level.
 */
export const carbonationColour = (dark = false, index = 0) => {
  const shades = dark ? KEG_SHADES.dark : KEG_SHADES.light
  return shades[Math.min(Math.max(index, 0), shades.length - 1)]!
}

/**
 * Which curve is which, for a key in the page: the litres and the shade of
 * each. Empty unless the kegs are at several fill levels. A phone's chart
 * has no legend, so the note under it carries this.
 */
export function carbonationCurveKey(
  estimate: CarbonationEstimate | null,
  dark = false
): { litres: string; colour: string }[] {
  const curves = kegCurves(estimate)
  if (curves.length < 2) return []
  return curves.map((curve) => ({
    litres: curve.litres,
    colour: carbonationColour(dark, curve.index),
  }))
}

/** A curve's name in the legend: "Carbonation, 9.5 L (estimate)". */
export const carbonationSeriesName = (litres: string | null) =>
  litres ? tx('Carbonation, {0} (estimate)', [litres]) : CO2_SERIES_NAME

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
  if (view.hidden || !estimate?.available || target == null) return options

  const dark = !!view.dark
  const compact = !!view.compact
  // One curve per fill level when the record lists kegs that differ; the one
  // curve it always was otherwise (equal kegs share theirs).
  const perKeg = kegCurves(estimate)
  const drawn: { points: [number, number][]; litres: string | null; index: number }[] =
    perKeg.length > 1
      ? perKeg
      : [{ points: curvePoints(estimate.curve), litres: null, index: 0 }]
  const points = drawn[0]!.points
  if (points.length < 2) return options
  const colour = carbonationColour(dark)
  const asOf = time(estimate.as_of) ?? points[points.length - 1][0]

  const yAxis: ChartRecord[] = Array.isArray(options.yAxis)
    ? [...(options.yAxis as ChartRecord[])]
    : []
  const values = [...drawn.flatMap((curve) => curve.points.map(([, y]) => y)), target]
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
    name: compact ? '' : tx('CO2 (volumes, estimate)'),
    nameLocation: 'middle',
    nameRotate: 90,
    nameGap: 36,
    nameTextStyle: (yAxis[0]?.nameTextStyle as ChartRecord) ?? {},
    axisLabel: {
      ...(label.color ? { color: label.color } : {}),
      ...(compact ? { fontSize: PHONE_AXIS_FONT_SIZE, margin: 4 } : {}),
      formatter: (v: number) => (compact ? tx('{0} vol', [v]) : String(v)),
    },
    axisLine: { show: false },
    axisTick: { show: false },
    // The grid is the first axis's.
    splitLine: { show: false },
    ...(ends ? { min: ends.min, max: ends.max, interval: ends.interval } : { scale: true }),
  })

  const line = (
    id: string,
    name: string,
    shade: string,
    data: [number, number][],
    projected: boolean
  ): ChartRecord => ({
    type: 'line',
    id,
    name,
    data,
    yAxisId: CO2_AXIS_ID,
    itemStyle: { color: shade },
    lineStyle: {
      color: shade,
      width: 2.5,
      type: projected ? dashType('dash', 2.5) : 'solid',
      ...(projected ? { opacity: 0.75 } : {}),
    },
    showSymbol: false,
    z: 4,
  })
  const curve: ChartRecord[] = []
  const names: string[] = []
  for (const one of drawn) {
    const reached = carbonationAt(one.points, asOf)
    const past = one.points.filter(([x]) => x < asOf)
    const ahead = one.points.filter(([x]) => x > asOf)
    // Both halves meet at the "as of" moment, so the line has no gap there.
    if (reached != null) {
      past.push([asOf, reached])
      ahead.unshift([asOf, reached])
    }
    const suffix = one.index === 0 ? '' : `-${one.index}`
    const name = carbonationSeriesName(one.litres)
    const shade = carbonationColour(dark, one.index)
    const before = curve.length
    if (past.length > 1) curve.push(line(`${CO2_SERIES_ID}${suffix}`, name, shade, past, false))
    if (ahead.length > 1) {
      curve.push(line(`${CO2_AHEAD_SERIES_ID}${suffix}`, name, shade, ahead, true))
    }
    if (curve.length > before) names.push(name)
  }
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
          name: tx('Target carbonation'),
          yAxis: target,
          lineStyle: { color: colour, width: 1, type: dashType('longDash', 1), opacity: 0.8 },
          label: {
            show: true,
            position: 'insideStartTop',
            formatter: tx('Target {0} vol', [target]),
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
      if (!html) return html
      // One row per curve: "Carbonation, 9.5 L: ≈ 2.21 vol of 2.5 (estimate)".
      const rows = drawn
        .map((one) => {
          const at = carbonationAt(one.points, Number(first?.axisValue))
          if (at == null) return null
          const shade = carbonationColour(dark, one.index)
          const name = one.litres ? tx('Carbonation, {0}', [escapeHtml(one.litres)]) : tx('Carbonation')
          return (
            `<span style="color:${escapeHtml(shade)}">●</span> ` +
            tx('{0}: <b>≈ {1} vol</b> of {2} (estimate)', [name, at.toFixed(2), target])
          )
        })
        .filter((row): row is string => row != null)
      return rows.length ? `${html}<br/>${rows.join('<br/>')}` : html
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
      data: [...(Array.isArray(legend.data) ? legend.data : []), ...names],
    },
  }
}
