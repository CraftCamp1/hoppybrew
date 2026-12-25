/**
 * The ECharts options for the combined fermentation chart (part of
 * `composables/useFermentationSeries`). Everything it draws is decided by
 * the sibling modules; this puts it together.
 *
 * Besides the ECharts option, the result carries `handlers` (see
 * `lib/echarts.ts`): what a click, a dragged window, a pan and a legend
 * switch mean for the page. `drawChart` wires them to the chart's events.
 */
import { AXIS_IDS, METRIC_COLORS, METRIC_COLORS_DARK, sourceColors } from './palette'
import type { ReadingSource } from './sources'
import { planOverlay, type ChartRecord, type FermentationPlan } from './plan'
import { chartAxes, windowFromExtremes, type ChartTheme, type ChartView } from './layout'
import { fermentationTooltip, targetAt, toTooltipSeries, type ChartSeriesLike } from './tooltip'
import { barToPsi } from '~/lib/pressure'
import {
  bandsToMarkArea,
  dashType,
  formatChartTime,
  linesToMarkLine,
  alignedExtent,
  niceExtent,
  type LineDash,
} from '~/lib/chartParts'
import type { ChartApi, ChartClickEvent, ChartWindow } from '~/lib/echarts'
import { CHART_TOOLTIP_FONT_SIZE, DARK_SURFACE, LIGHT_MUTED } from '~/composables/chartSurface'
import { palette } from '~/lib/palette'
import { currentLanguage, tx } from '@/lib/translate'

/**
 * Axis labels on a phone: no smaller than this (#695: they were 10 px). The
 * desktop keeps the library's own size (12 px).
 */
export const PHONE_AXIS_FONT_SIZE = 12

/** The id of the series that carries the plan's bands and lines (no data of its own). */
export const MARKS_SERIES_ID = 'marks'

/** A pressure tick, bar then psi: "0.5 / 7.3". */
export function pressureTickLabel(value: number | string): string {
  const bar = Number(value)
  const psi = barToPsi(bar)
  return psi == null ? String(value) : `${bar} / ${Math.round(psi * 10) / 10}`
}

const METRICS = [
  { key: 'gravity', label: tx('Gravity'), axis: AXIS_IDS.gravity },
  { key: 'temperature', label: tx('Temperature'), axis: AXIS_IDS.temperature },
  { key: 'ph', label: 'pH', axis: AXIS_IDS.ph },
  // Spunding gauge readings, typed in by hand (0074). Only drawn -- and the
  // pressure axis only exists -- when a batch has pressure to show.
  { key: 'pressure', label: tx('Pressure'), axis: AXIS_IDS.pressure },
] as const

/** ECharts' names for the marker shapes. */
type MarkerShape = 'circle' | 'triangle' | 'rect' | 'diamond'

/** How each metric is drawn, now that colour is the source. */
export const METRIC_STYLE: Record<
  (typeof METRICS)[number]['key'],
  { dash: LineDash; lineWidth: number; symbol: MarkerShape }
> = {
  // The headline curve: solid and a little heavier.
  gravity: { dash: 'solid', lineWidth: 2.5, symbol: 'circle' },
  // Same fermenter colour, short dashes, thinner: reads as "the other line".
  temperature: { dash: 'shortDash', lineWidth: 1.5, symbol: 'triangle' },
  // Spot checks: markers only.
  ph: { dash: 'solid', lineWidth: 0, symbol: 'rect' },
  pressure: { dash: 'solid', lineWidth: 0, symbol: 'diamond' },
}

/** Room each value axis takes beside the plot (labels, and the title on a desktop), px. */
const AXIS_ROOM = {
  desktop: { [AXIS_IDS.gravity]: 64, [AXIS_IDS.temperature]: 54, [AXIS_IDS.ph]: 50, [AXIS_IDS.pressure]: 84 },
  compact: { [AXIS_IDS.gravity]: 40, [AXIS_IDS.temperature]: 30, [AXIS_IDS.ph]: 44, [AXIS_IDS.pressure]: 48 },
} as const

/** The x of a series' data item (`[x, y, ...]` or `{ value: [x, y] }`). */
const pointOf = (item: unknown): [number, number] | null => {
  const value = Array.isArray(item) ? item : (item as { value?: unknown } | null)?.value
  if (!Array.isArray(value) || value[1] == null) return null
  const x = Number(value[0])
  const y = Number(value[1])
  return Number.isFinite(x) && Number.isFinite(y) ? [x, y] : null
}

/** The time axis's labels at each zoom level. */
export const TIME_LABELS = {
  year: '{yyyy}',
  // ECharts knows the English month names; another language gets numbers.
  month: currentLanguage() === 'en' ? "{MMM} '{yy}" : '{M}/{yyyy}',
  day: currentLanguage() === 'en' ? '{d} {MMM}' : '{d}. {M}.',
  hour: '{HH}:{mm}',
  minute: '{HH}:{mm}',
  second: '{HH}:{mm}:{ss}',
}

/** A value axis's series, as `fitValueAxes` reads them. */
interface FitSeries {
  id: string
  name: string
  yAxisId: string
  data: unknown[]
  step?: unknown
}

/**
 * Round ends for each value axis over what is visible: the series not
 * switched off, within the time window (the whole span when open-ended).
 * The plan's target counts where it crosses the window's edges too, so a
 * window inside one long hold still shows the target. Pressure starts at 0.
 *
 * The chart's own autoscale would fit all the data, not the window; this is
 * what makes a zoom into a day show that day's gravity at full height.
 *
 * `minSpan` (by axis id) keeps an axis from being fitted tighter than that:
 * values closer together are centred in a span of that size.
 */
export function fitValueAxes(
  series: FitSeries[],
  axisIds: string[],
  window: { min: number | null; max: number | null },
  off: Set<string> = new Set(),
  minSpan: Record<string, number> = {}
): ChartRecord[] {
  // The first axis with something to show sets the grid lines; the others
  // take as many steps, so their ticks sit on the same lines.
  let intervals = 0
  return axisIds.map((id) => {
    let lo = Infinity
    let hi = -Infinity
    const take = (y: number | null) => {
      if (y == null || !Number.isFinite(y)) return
      if (y < lo) lo = y
      if (y > hi) hi = y
    }
    for (const s of series) {
      if (s.yAxisId !== id || off.has(s.name)) continue
      for (const item of s.data) {
        const p = pointOf(item)
        if (!p) continue
        if (window.min != null && p[0] < window.min) continue
        if (window.max != null && p[0] > window.max) continue
        take(p[1])
      }
      if (s.id.startsWith('target-')) {
        if (window.min != null) take(targetAt(s.data, window.min, !!s.step))
        if (window.max != null) take(targetAt(s.data, window.max, !!s.step))
      }
    }
    if (id === AXIS_IDS.pressure && Number.isFinite(lo)) lo = Math.min(lo, 0)
    const least = minSpan[id]
    if (least && Number.isFinite(lo) && hi - lo < least) {
      const middle = (lo + hi) / 2
      lo = middle - least / 2
      hi = middle + least / 2
    }
    const ends = intervals ? alignedExtent(lo, hi, intervals) : niceExtent(lo, hi)
    if (!ends) return { id, min: null, max: null, interval: null }
    if (!intervals) intervals = Math.round((ends.max - ends.min) / ends.interval)
    return { id, min: ends.min, max: ends.max, interval: ends.interval }
  })
}

/**
 * ECharts options for the combined chart. A metric a source never measured
 * (an iSpindel has no pH) gets no series, so the legend lists only real lines.
 *
 * With a `plan`, the target lines, step bands and "now" line from
 * `planOverlay` are added behind the readings (batch 34, 7 Dec 2026: the
 * profile existed, but the chart could not say whether 17.4 C was on plan).
 *
 * Each measured point is `[time, value, readingId]`, so a click can open the
 * reading behind it.
 */
export function buildFermentationChartOptions(
  sources: ReadingSource[],
  theme: ChartTheme = {},
  plan: FermentationPlan | null = null,
  now: number = Date.now(),
  view: ChartView = {}
): ChartRecord {
  const dark = !!view.dark
  const hiddenMetrics = new Set(view.hiddenMetrics ?? [])
  const hiddenSources = new Set(view.hiddenSources ?? [])
  // Decided over all sources, before filtering: colour follows the entity, and
  // hiding A must neither repaint B nor switch the chart to colour-by-metric.
  const single = sources.length === 1
  const colors = sourceColors(sources, dark)
  const metricColors = dark ? METRIC_COLORS_DARK : METRIC_COLORS

  const compact = !!view.compact
  const overlay = planOverlay(plan, now, dark)
  // Axes follow the data, not the filters (chartAxes).
  const axes = chartAxes(sources, plan, compact)

  const series: (ChartRecord & FitSeries)[] = []
  for (const metric of METRICS) {
    if (!axes[metric.key]) continue
    if (hiddenMetrics.has(metric.key)) continue
    for (const source of sources) {
      if (hiddenSources.has(source.key)) continue
      const data = source.points
        .filter((p) => p[metric.key] != null)
        .map((p) => [p.time, p[metric.key] as number, p.readingId])
      if (data.length === 0) continue
      const style = METRIC_STYLE[metric.key]
      // Hand readings are spot checks: points, not a line between them.
      const markersOnly = source.deviceId == null || style.lineWidth === 0
      const color = single ? metricColors[metric.key] : colors.get(source.key)
      const width = markersOnly ? 0 : style.lineWidth
      series.push({
        type: 'line',
        id: `${metric.key}:${source.key}`,
        name: single ? metric.label : `${metric.label} · ${source.name}`,
        data,
        encode: { x: 0, y: 1 },
        yAxisId: metric.axis,
        itemStyle: { color },
        lineStyle: { color, width, type: dashType(markersOnly ? 'solid' : style.dash, width) },
        // A line's points show on hover; spot checks always.
        showSymbol: markersOnly,
        symbol: style.symbol,
        symbolSize: markersOnly ? 8 : 6,
        // Hovering a spot check must not draw a line between them.
        ...(markersOnly ? { emphasis: { lineStyle: { width: 0 } } } : {}),
        z: 3,
      })
    }
  }

  // A target goes on its metric's axis, so it is drawn only where that axis
  // is (on a phone, the target pressure waits for a gauge reading).
  if (!hiddenMetrics.has('target')) {
    series.push(
      ...(overlay.series.filter((s) =>
        s.id === 'target-pressure' ? axes.pressure : axes.temperature
      ) as (ChartRecord & FitSeries)[])
    )
  }

  const axisTheme = theme.yAxis || {}
  const themed = <T extends ChartRecord>(key: string, own: T): T => ({
    ...((axisTheme[key] as ChartRecord) || {}),
    ...own,
  })
  const room = compact ? AXIS_ROOM.compact : AXIS_ROOM.desktop
  // An axis whose lines are all switched off disappears with them.
  const shown = (id: string) => series.some((s) => s.yAxisId === id)
  // Gravity left; the others right, side by side, outward in this order.
  let rightOffset = 0
  let gridDrawn = false
  const yAxis: ChartRecord[] = []
  const axis = (
    id: string,
    title: string,
    format: ((value: number) => string) | undefined,
    compactFormat: (value: number) => string,
    position: 'left' | 'right'
  ) => {
    const show = shown(id)
    const offset = position === 'right' && show ? rightOffset : 0
    if (position === 'right' && show) rightOffset += room[id as keyof typeof room]
    // One axis draws the grid (the first shown): on a phone each axis
    // picks its own round ticks, and grid lines of two scales do not meet.
    const grid = show && !gridDrawn
    if (grid) gridDrawn = true
    const labelFormat = compact ? compactFormat : format
    yAxis.push({
      type: 'value',
      id,
      show,
      position,
      offset,
      // Titles on a desktop; on a phone none (rotated, they took a third of
      // the width): the unit is in the tick label instead.
      name: compact ? '' : title,
      nameLocation: 'middle',
      nameRotate: position === 'left' ? 90 : -90,
      nameGap: room[id as keyof typeof room] - 18,
      nameTextStyle: themed('nameTextStyle', {}),
      axisLabel: themed('axisLabel', {
        ...(labelFormat ? { formatter: labelFormat } : {}),
        ...(compact ? { fontSize: PHONE_AXIS_FONT_SIZE, margin: 4 } : {}),
      }),
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: { ...themed('splitLine', {}), show: grid },
      // Not from zero: a gravity of 1.010-1.060 fills the height.
      scale: true,
    })
  }
  if (axes.gravity) {
    axis(AXIS_IDS.gravity, tx('Gravity (SG)'), (v) => v.toFixed(3), (v) => v.toFixed(3), 'left')
  }
  if (axes.temperature) {
    axis(AXIS_IDS.temperature, tx('Temperature (°C)'), undefined, (v) => `${v}°`, 'right')
  }
  if (axes.ph) {
    axis(AXIS_IDS.ph, 'pH', undefined, (v) => `pH ${v}`, 'right')
  }
  if (axes.pressure) {
    // Stored and drawn in bar; each tick also says psi (owner, 12 Dec 2026:
    // both units everywhere). On a phone, bar only: the tooltip says both.
    axis(AXIS_IDS.pressure, tx('Pressure (bar / psi)'), pressureTickLabel, (v) => tx('{0} bar', [v]), 'right')
  }

  // Each value axis fitted to the visible window (fitValueAxes).
  const axisIds = yAxis.map((a) => a.id as string)
  const window = { min: view.xMin ?? null, max: view.xMax ?? null }
  const fit = (range: { min: number | null; max: number | null }, off: Set<string>) =>
    fitValueAxes(series, axisIds, range, off, view.minSpan)
  for (const ends of fit(window, new Set())) {
    const target = yAxis.find((a) => a.id === ends.id)!
    if (ends.min != null) Object.assign(target, { min: ends.min, max: ends.max, interval: ends.interval })
  }

  const onPointClick = view.onPointClick
  const onZoom = view.onZoom
  const onWindowMove = view.onWindowMove
  const crosshairColor = palette(dark).mutedForeground
  const xAxisTheme = theme.xAxis || {}
  const showLegend = !compact && !view.short
  // Series switched off in the legend: out of the tooltip and the axis fit.
  const legendOff = new Set<string>()
  let currentWindow = window

  // The page's window: the dragged zoom or the preset. Open ends fit the
  // data. ECharts keeps the window on the slider, which still shows it all.
  const windowEnds = {
    ...(window.min != null ? { startValue: window.min } : { start: 0 }),
    ...(window.max != null ? { endValue: window.max } : { end: 100 }),
  }

  // Legend: the readings and the plan's targets, never the scenery.
  const legendNames = series.map((s) => s.name)

  // The plan's bands and lines ride on a series of their own, after the
  // readings (the slider's overview draws the first series).
  const marks: ChartRecord = {
    type: 'line',
    id: MARKS_SERIES_ID,
    name: MARKS_SERIES_ID,
    data: [],
    yAxisId: axisIds[0],
    silent: true,
    z: 1,
    markArea: bandsToMarkArea(overlay.plotBands),
    markLine: linesToMarkLine(overlay.plotLines),
  }

  const sliderBottom = showLegend ? 30 : compact ? 6 : 8
  const sliderHeight = compact ? 28 : 32
  const sliderGap = compact ? 6 : 8

  return {
    ...(theme.chart || {}),
    animationDuration: 600,
    // Fill the page's box for the chart (60% of the screen) rather than a
    // fixed size; labels and titles stay inside it.
    grid: {
      left: compact ? 0 : 10,
      right: compact ? 2 : 10,
      top: compact ? 8 : 12,
      bottom: sliderBottom + sliderHeight + sliderGap,
      outerBoundsMode: 'same',
      outerBoundsContain: 'all',
    },
    xAxis: {
      type: 'time',
      ...xAxisTheme,
      // About one label per 100 px, as before: each day across a desktop
      // chart, three on a phone (its plot is some 260 px wide).
      splitNumber: compact ? 3 : 8,
      splitLine: { show: false },
      axisLabel: {
        ...((xAxisTheme.axisLabel as ChartRecord) || {}),
        hideOverlap: true,
        // "8 Dec" for a day, "12:00" within one, as the chart always read.
        formatter: TIME_LABELS,
        ...(compact ? { fontSize: PHONE_AXIS_FONT_SIZE } : {}),
      },
    },
    yAxis,
    // Drag across the chart (mouse) to zoom in on a stretch of time, pinch on
    // a touch screen or a trackpad (Ctrl+wheel). Shift+drag moves the window
    // left or right. The plain wheel scrolls the page (lib/echarts.ts): on a
    // page that scrolls, a chart this tall would trap it. The page keeps the
    // window (so a refresh or a filter change does not lose it) and offers
    // its own "Reset zoom".
    dataZoom: [
      {
        type: 'inside',
        xAxisIndex: 0,
        filterMode: 'none',
        zoomOnMouseWheel: 'ctrl',
        moveOnMouseMove: 'shift',
        moveOnMouseWheel: false,
        // A finger on the chart still scrolls the page.
        preventDefaultMouseMove: false,
        ...windowEnds,
      },
      // An overview of the whole batch under the chart: drag its handles or
      // the window between them to move a zoomed view left and right.
      {
        type: 'slider',
        xAxisIndex: 0,
        filterMode: 'none',
        height: sliderHeight,
        bottom: sliderBottom,
        left: compact ? 4 : 'center',
        ...(compact ? { right: 4 } : { width: '90%' }),
        showDetail: false,
        ...(theme.slider || {}),
        ...windowEnds,
      },
    ],
    // One tooltip for the hovered time: the plan step there, every visible
    // fermenter's nearest reading and the target, so "17.4 C against a target
    // of 18" is one look. A crosshair at the hovered time, snapped to the
    // nearest reading.
    tooltip: {
      trigger: 'axis',
      confine: true,
      transitionDuration: 0.2,
      padding: [6, 8],
      axisPointer: {
        type: 'line',
        snap: true,
        label: { show: false },
        lineStyle: { color: crosshairColor, width: 1, type: 'dashed' },
      },
      ...(theme.tooltip || {}),
      textStyle: {
        fontSize: CHART_TOOLTIP_FONT_SIZE,
        ...((theme.tooltip?.textStyle as ChartRecord) || {}),
      },
      formatter(params: unknown) {
        const first = (Array.isArray(params) ? params[0] : params) as
          | { axisValue?: unknown; value?: unknown }
          | undefined
        const x = Number(first?.axisValue ?? (Array.isArray(first?.value) ? first.value[0] : NaN))
        if (!Number.isFinite(x)) return ''
        return fermentationTooltip(
          x,
          series.map((s) => toTooltipSeries(s as ChartSeriesLike, !legendOff.has(s.name))),
          plan,
          formatChartTime,
          compact ? 36 : 60,
          view.pressureUnit ?? 'psi',
          dark ? DARK_SURFACE.muted : LIGHT_MUTED
        )
      },
    },
    // One legend, not two: on a phone the toolbar's fermenter buttons (with
    // their colour) and metric buttons (with their line style) are the key,
    // and they switch lines on and off as the legend would.
    // Nor on a short chart (a phone held sideways, #695): the legend took a
    // sixth of its height.
    legend: {
      type: 'scroll',
      bottom: 4,
      itemGap: 14,
      // Each line's own stroke (solid, dashed), without its point marker.
      itemStyle: { opacity: 0 },
      ...(theme.legend || {}),
      show: showLegend,
      data: legendNames,
    },
    series: [...series, marks],
    handlers: {
      // A reading's point (its marker, or the line within a few px of it)
      // opens the reading. Returns whether it did, for withAnnotations.
      click(event: ChartClickEvent) {
        const id = event.item?.seriesId ?? ''
        if (!onPointClick || !event.item || !id.includes(':')) return false
        const readingId = Array.isArray(event.item.data) ? event.item.data[2] : undefined
        if (typeof readingId !== 'number') return false
        onPointClick(readingId)
        return true
      },
      ...(onZoom
        ? {
            // The page re-renders with the dragged window.
            select(range: { min: number; max: number }) {
              if (Number.isFinite(range?.min) && Number.isFinite(range?.max)) {
                onZoom({ min: range.min, max: range.max })
              } else {
                onZoom(null)
              }
            },
          }
        : {}),
      // A pan, a pinch or the slider moved the window: refit the value axes
      // to it, and tell the page without redrawing (the chart is already
      // there).
      datazoom(win: ChartWindow, chart: ChartApi) {
        const moved = windowFromExtremes({ trigger: 'datazoom', ...win })
        if (!moved) return
        currentWindow = moved.coversAll ? { min: null, max: null } : moved.range
        chart.setOption({ yAxis: fit(currentWindow, legendOff) })
        onWindowMove?.(moved.range, moved.coversAll)
      },
      legendselectchanged(selected: Record<string, boolean>, chart: ChartApi) {
        legendOff.clear()
        for (const [name, on] of Object.entries(selected)) if (!on) legendOff.add(name)
        chart.setOption({ yAxis: fit(currentWindow, legendOff) })
      },
    },
  }
}
