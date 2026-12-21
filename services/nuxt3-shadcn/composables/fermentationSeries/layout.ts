/**
 * The chart's view and layout: the filter and view types, the phone layout,
 * which value axes are drawn, and what a moved window means for the page
 * (part of `composables/useFermentationSeries`).
 */
import { ms, num } from './shared'
import type { ReadingSource } from './sources'
import type { FermentationPlan } from './plan'
import type { PressureUnit } from '~/lib/pressure'

export type ChartMetricKey = 'gravity' | 'temperature' | 'ph' | 'pressure'
/**
 * What the chart's filter toggles switch: the four metrics, the plan's target,
 * the timeline notes (`composables/batchAnnotations`, 0076) and, on the
 * conditioning page, the estimated carbonation curve.
 */
export type ChartToggleKey = ChartMetricKey | 'target' | 'notes' | 'carbonation'

/**
 * The chart's colours per mode (`chartTheme` in composables/fermentationTracker),
 * as ECharts option fragments.
 */
export interface ChartTheme {
  /** Top-level options: the background and the text style. */
  chart?: Record<string, unknown>
  xAxis?: Record<string, unknown>
  /** `axisLabel`, `nameTextStyle` and `splitLine` for every value axis. */
  yAxis?: Record<string, unknown>
  legend?: Record<string, unknown>
  /** Colours only (`chartSurface`); the chart's own tooltip options win. */
  tooltip?: Record<string, unknown>
  /** The time slider under the chart (`chartSliderTheme`). */
  slider?: Record<string, unknown>
}

/**
 * The page's view of the chart: dark mode, what the filters hide, the time
 * window, and what clicking a reading does. Everything optional, so a bare
 * call draws everything, as before.
 */
export interface ChartView {
  dark?: boolean
  /** Metric toggles switched off (`target` hides the plan's target lines). */
  hiddenMetrics?: ChartToggleKey[]
  /** Source keys (`device-<id>`, `manual`) switched off. */
  hiddenSources?: string[]
  /** Visible time window (ms); null/undefined means "fit the data". */
  xMin?: number | null
  xMax?: number | null
  /** Called with the reading's id when a measured point is clicked. */
  onPointClick?: (readingId: number) => void
  /** Called when the user drags a window on the chart (or resets it). */
  onZoom?: (range: { min: number; max: number } | null) => void
  /**
   * Called when the window moves without a redraw from the page: a pan
   * (Shift+drag), a pinch or the time slider. `coversAll` when it now shows
   * all the data. The page keeps it, so a refresh does not jump back.
   */
  onWindowMove?: (range: { min: number; max: number }, coversAll: boolean) => void
  /**
   * Laid out for a phone (`isCompactChart` of the chart's width): gravity left,
   * temperature right, short tick labels with the unit in them, no axis
   * titles, no legend (the toolbar's fermenter and metric buttons are the key
   * and the switches), and no pressure axis for a plan's target alone.
   */
  compact?: boolean
  /**
   * Short (`isShortChart` of the chart's height): a phone held sideways. No
   * legend, as on a phone; the toolbar's buttons are the key (#695).
   */
  short?: boolean
  /** The pressure unit said first in the tooltip (`usePressureUnit`). */
  pressureUnit?: PressureUnit
  /**
   * The smallest span a value axis may be fitted to, by axis id. None by
   * default: a fermentation's readings move enough on their own. The
   * conditioning page sets one for temperature, where a keg in a fridge reads
   * the same to a tenth of a degree for weeks and the fit would otherwise
   * stretch that tenth over the whole height.
   */
  minSpan?: Record<string, number>
}

// ---------------------------------------------------------------------------
// Phone layout (owner, 8 Dec 2026: "this graph is very good on pc, but not so
// good on mobile"). On a 412 px Samsung the three right-hand axes and their
// titles took half the width, the default window was the whole three-week
// plan with one day of readings in a sliver at its left edge, and there were
// two legends. Keyed on the chart's own width, not the device, so a narrow
// desktop window gets the same layout and a tablet gets the desktop one.
// ---------------------------------------------------------------------------

/** Below this chart width (CSS px) the chart is laid out for a phone. */
export const COMPACT_CHART_WIDTH = 640

/** A width of 0 is "not laid out yet", never a phone. */
export function isCompactChart(width: number | null | undefined): boolean {
  return typeof width === 'number' && Number.isFinite(width) && width > 0 && width < COMPACT_CHART_WIDTH
}

/**
 * Below this chart height (CSS px) the chart is short: a phone held sideways,
 * where the chart is sized to the 292 px under the app bar and the batch
 * header (#695). Its two-line legend took a sixth of that; the toolbar's
 * buttons, with their line styles, are the key instead, as on a phone.
 * Upright phones (506 px) and desktops (440 px and up) are not short.
 */
export const SHORT_CHART_HEIGHT = 400

/** A height of 0 is "not laid out yet", never short. */
export function isShortChart(height: number | null | undefined): boolean {
  return typeof height === 'number' && Number.isFinite(height) && height > 0 && height < SHORT_CHART_HEIGHT
}

/** How far past now (or the newest reading) a phone's default window reaches. */
export const COMPACT_LOOKAHEAD_MS = 18 * 3600 * 1000
/** And how far before the pitch (or the first reading) it starts. */
export const COMPACT_LOOKBEHIND_MS = 2 * 3600 * 1000

export interface ChartExtent {
  /** The pitch time (ms), if the plan has one. */
  pitchedAt: number | null
  /** The first and last reading on the chart (ms). */
  firstReading: number | null
  lastReading: number | null
  /** Where the plan ends (ms), if it has dates. */
  planEnd: number | null
}

/** The readings' first and last time and the plan's pitch and end, in ms. */
export function chartExtent(
  sources: ReadingSource[],
  plan: FermentationPlan | null | undefined
): ChartExtent {
  let firstReading: number | null = null
  let lastReading: number | null = null
  for (const source of sources) {
    for (const p of source.points) {
      if (firstReading == null || p.time < firstReading) firstReading = p.time
      if (lastReading == null || p.time > lastReading) lastReading = p.time
    }
  }
  const targetTimes = (plan?.target ?? []).map((p) => ms(p.time)).filter((t): t is number => t != null)
  const planEnd = ms(plan?.ends_at) ?? (targetTimes.length ? Math.max(...targetTimes) : null)
  return { pitchedAt: ms(plan?.started_at), firstReading, lastReading, planEnd }
}

/**
 * A phone's window for a preset: an open-ended window ("Since pitch", "All")
 * ends a little after now instead of at the end of the plan, and "All" starts
 * just before the pitch, so a day of readings fills the width instead of a
 * sliver of three weeks. Fixed windows (24 h, 3 days, 7 days) already end now
 * and are left alone; so is a window with nothing beyond it to cut. The rest
 * of the plan stays a pinch, the time slider or "Show whole plan" away.
 */
export function compactRange(
  range: { min: number | null; max: number | null },
  extent: ChartExtent,
  now: number
): { min: number | null; max: number | null } {
  if (range.max != null) return range
  const latest = Math.max(now, extent.lastReading ?? -Infinity)
  const ahead = latest + COMPACT_LOOKAHEAD_MS
  const max = extent.planEnd != null && extent.planEnd > ahead ? ahead : null
  let min = range.min
  if (min == null) {
    // The pitch, unless it is after every reading (a pitch time typed wrong):
    // then the readings themselves.
    const pitch =
      extent.pitchedAt != null && (extent.lastReading == null || extent.pitchedAt <= extent.lastReading)
        ? extent.pitchedAt
        : null
    const anchor = pitch ?? extent.firstReading
    if (anchor != null) min = anchor - COMPACT_LOOKBEHIND_MS
  }
  if (min != null && max != null && min >= max) return range
  return { min, max }
}

/** Which value axes the chart has: only those with something to draw. */
export interface ChartAxes {
  gravity: boolean
  temperature: boolean
  ph: boolean
  pressure: boolean
}

/**
 * An axis is there when its metric has readings, or -- temperature and
 * pressure -- a target from the plan. Decided over the data, not the filters,
 * so switching a metric off does not move the others (its axis hides itself:
 * `show: false`). On a phone a plan's pressure alone gets no axis: the
 * target line is left off until there is a gauge reading to compare it with.
 * With nothing at all, gravity stays as the one axis to hang the time on.
 */
export function chartAxes(
  sources: ReadingSource[],
  plan: FermentationPlan | null | undefined,
  compact = false
): ChartAxes {
  const measured = (metric: ChartMetricKey) =>
    sources.some((s) => s.points.some((p) => p[metric] != null))
  const target = plan?.target ?? []
  const axes = {
    gravity: measured('gravity'),
    temperature: measured('temperature') || target.some((p) => num(p.temperature_c) != null),
    ph: measured('ph'),
    pressure: measured('pressure') || (!compact && target.some((p) => num(p.pressure_bar) != null)),
  }
  if (!axes.temperature && !axes.ph && !axes.pressure) axes.gravity = true
  return axes
}

/**
 * What a moved window means for the page: the range when the user moved it
 * (pan, pinch, the time slider), with whether it now shows all the data;
 * null for the chart's own set-up (no `trigger`), which must not be mistaken
 * for a choice. All the data: the window spans the data's own ends
 * (`dataMin`/`dataMax`), or 0-100% of it (`start`/`end`, as ECharts says it).
 */
export function windowFromExtremes(event: {
  trigger?: string
  min?: number
  max?: number
  dataMin?: number
  dataMax?: number
  start?: number
  end?: number
}): { range: { min: number; max: number }; coversAll: boolean } | null {
  if (!event?.trigger) return null
  const { min, max, dataMin, dataMax, start, end } = event
  if (!Number.isFinite(min) || !Number.isFinite(max)) return null
  const coversAll =
    (Number.isFinite(dataMin) && Number.isFinite(dataMax) && min! <= dataMin! && max! >= dataMax!) ||
    (Number.isFinite(start) && Number.isFinite(end) && start! <= 0 && end! >= 100)
  return { range: { min: min!, max: max! }, coversAll }
}
