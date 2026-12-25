/**
 * Apache ECharts, as the app draws its charts (#103, #359: Highcharts was
 * proprietary and could not ship with the app).
 *
 * Only the parts the charts use are registered (`echarts/core` and the
 * modules below, tree-shaken by the build), and only the components that draw
 * a chart import this file, so the library travels with the pages that use
 * it and never sits in the entry chunk (#325; test/build/chartLibrary.spec.ts).
 * Everything is bundled: no CDN, the app works offline.
 *
 * The chart option builders (composables/fermentationSeries/chartOptions,
 * composables/batchAnnotations, composables/profileTemperatureChart) return
 * plain ECharts options plus a `handlers` record: what a click, a dragged
 * window, a pan or a legend switch means. ECharts takes its events on the
 * instance rather than in the options, so `drawChart` wires the handlers up
 * and hands them what ECharts measured, already turned into chart terms
 * (a time, the reading under the pointer). The builders stay testable
 * without a browser.
 */
import { init, use, type EChartsCoreOption, type EChartsType } from 'echarts/core'
import { LineChart, ScatterChart } from 'echarts/charts'
import {
  DataZoomInsideComponent,
  DataZoomSliderComponent,
  GridComponent,
  LegendComponent,
  LegendScrollComponent,
  MarkAreaComponent,
  MarkLineComponent,
  TooltipComponent,
} from 'echarts/components'
import { SVGRenderer } from 'echarts/renderers'

use([
  LineChart,
  ScatterChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  LegendScrollComponent,
  DataZoomInsideComponent,
  DataZoomSliderComponent,
  MarkAreaComponent,
  MarkLineComponent,
  // SVG, as the charts always were: crisp at any zoom, and every mark is an
  // element a browser test can find.
  SVGRenderer,
])

/** A data item of a series: the series' id and the item as it was given. */
export interface ChartItem {
  seriesId: string
  data: unknown
}

/** A click on the plot, in chart terms. */
export interface ChartClickEvent {
  /** The time (x value) under the pointer. */
  time: number
  /** Where in the chart's box the click was (px). */
  chartX: number
  chartY: number
  /**
   * The point clicked: a marker, or the point of a line within a few px of
   * the pointer (a line's points have no marker until hovered). Null on the
   * plot's background.
   */
  item: ChartItem | null
  /** The series whose point is nearest the pointer, at any distance. */
  nearestSeriesId: string | null
}

/** The part of the chart instance a handler may use. */
export interface ChartApi {
  setOption: (option: Record<string, unknown>) => void
  dispatchAction: (action: Record<string, unknown>) => void
}

/** The visible window of the time axis after a pan, a pinch or the slider. */
export interface ChartWindow {
  min: number
  max: number
  /** Percent of the data's span the window starts and ends at. */
  start: number
  end: number
}

/** What the chart's events mean, from the option builders. */
export interface ChartHandlers {
  click?: (event: ChartClickEvent, chart: ChartApi) => void
  /** A mouse drag across the plot (without Shift): the time span dragged over. */
  select?: (range: { min: number; max: number }, chart: ChartApi) => void
  /** The window moved without a redraw from the page: pan, pinch, slider. */
  datazoom?: (window: ChartWindow, chart: ChartApi) => void
  /** A series switched on or off in the legend: every series' state by name. */
  legendselectchanged?: (selected: Record<string, boolean>, chart: ChartApi) => void
  /** The pointer entered a data item (null: left it), at a position in the box. */
  hover?: (item: (ChartItem & { x: number; y: number }) | null, chart: ChartApi) => void
}

/** A drawn chart: replace its options in part, or let it go. */
export interface DrawnChart {
  setOption: (option: Record<string, unknown>) => void
  destroy: () => void
}

/** Within this many px of a line's point, a click is a click on the point. */
export const POINT_HIT_PX = 10
/** A mouse drag shorter than this (px) is a click, not a window. */
export const MIN_SELECT_PX = 8

type Pair = [number, number]

/** `[x, y, ...]` or `{ value: [x, y] }`, as a series' data items are written. */
function pairOf(item: unknown): Pair | null {
  const value = Array.isArray(item) ? item : (item as { value?: unknown } | null)?.value
  if (!Array.isArray(value)) return null
  const x = Number(value[0])
  const y = value[1] == null ? NaN : Number(value[1])
  return Number.isFinite(x) && Number.isFinite(y) ? [x, y] : null
}

interface SeriesLike {
  id?: string
  data?: unknown[]
  name?: string
}

/** `font-family: inherit` is not a thing in SVG text: take the element's own. */
function resolveFonts(option: Record<string, unknown>, el: HTMLElement) {
  const family = getComputedStyle(el).fontFamily || 'sans-serif'
  const fix = (style: unknown) => {
    const s = style as { fontFamily?: string } | undefined
    if (s && s.fontFamily === 'inherit') s.fontFamily = family
  }
  fix(option.textStyle)
  fix((option.tooltip as { textStyle?: unknown } | undefined)?.textStyle)
}

/**
 * Draw `options` into `el`. The `handlers` key is taken out and wired to the
 * chart's events; the rest is the ECharts option.
 */
export function drawChart(el: HTMLElement, options: Record<string, unknown>): DrawnChart {
  const { handlers: rawHandlers, ...rest } = options
  const handlers = (rawHandlers ?? {}) as ChartHandlers
  const option = rest as Record<string, unknown>
  resolveFonts(option, el)

  const chart: EChartsType = init(el, undefined, { renderer: 'svg' })
  chart.setOption(option as EChartsCoreOption)
  const api: ChartApi = {
    setOption: (o) => chart.setOption(o as EChartsCoreOption),
    dispatchAction: (a) => chart.dispatchAction(a as { type: string }),
  }
  const zr = chart.getZr()
  const cleanups: (() => void)[] = []

  const inPlot = (x: number, y: number) => chart.containPixel({ gridIndex: 0 }, [x, y])
  const timeAt = (x: number, y: number) => {
    const value = chart.convertFromPixel({ gridIndex: 0 }, [x, y]) as unknown
    return Array.isArray(value) ? Number(value[0]) : Number(value)
  }

  // ---- Clicks: a marker, the point of a line near the pointer, or the plot.
  let clickedItem: ChartItem | null = null
  let swallowClick = false
  chart.on('click', (params) => {
    if (params.seriesId != null) clickedItem = { seriesId: String(params.seriesId), data: params.data }
  })
  const nearestTo = (x: number, y: number) => {
    const current = chart.getOption() as { series?: SeriesLike[]; legend?: { selected?: Record<string, boolean> }[] }
    const off = current.legend?.[0]?.selected ?? {}
    // Only points within a band of the pointer's time: a click must not
    // measure every reading of a three-week batch.
    const t0 = timeAt(x - 60, y)
    const t1 = timeAt(x + 60, y)
    let best: { item: ChartItem; distance: number } | null = null
    for (const s of current.series ?? []) {
      if (!s.id || !Array.isArray(s.data) || (s.name && off[s.name] === false)) continue
      for (const raw of s.data) {
        const p = pairOf(raw)
        if (!p || p[0] < Math.min(t0, t1) || p[0] > Math.max(t0, t1)) continue
        const px = chart.convertToPixel({ seriesId: s.id }, p) as unknown as number[] | null
        if (!Array.isArray(px)) continue
        const distance = Math.hypot(px[0] - x, px[1] - y)
        if (!best || distance < best.distance) best = { item: { seriesId: s.id, data: raw }, distance }
      }
    }
    return best
  }
  const onZrClick = (e: { offsetX: number; offsetY: number }) => {
    const item = clickedItem
    clickedItem = null
    if (swallowClick) {
      swallowClick = false
      return
    }
    if (!handlers.click || (!item && !inPlot(e.offsetX, e.offsetY))) return
    const nearest = nearestTo(e.offsetX, e.offsetY)
    handlers.click(
      {
        time: timeAt(e.offsetX, e.offsetY),
        chartX: e.offsetX,
        chartY: e.offsetY,
        item: item ?? (nearest && nearest.distance <= POINT_HIT_PX ? nearest.item : null),
        nearestSeriesId: nearest?.item.seriesId ?? null,
      },
      api
    )
  }
  zr.on('click', onZrClick)

  // ---- Drag across the plot with the mouse: a window to zoom to. Shift+drag
  // pans instead (the inside dataZoom); a finger scrolls the page.
  if (handlers.select) {
    let from: number | null = null
    let to = 0
    const box = document.createElement('div')
    box.setAttribute('data-testid', 'chart-selection')
    Object.assign(box.style, {
      position: 'absolute',
      top: '0',
      display: 'none',
      pointerEvents: 'none',
      background: 'hsl(var(--primary) / 0.25)',
      zIndex: '2',
    })
    if (getComputedStyle(el).position === 'static') el.style.position = 'relative'
    el.appendChild(box)
    const isMouse = (event: unknown) => {
      const e = event as PointerEvent | MouseEvent | undefined
      return !!e && (!('pointerType' in e) || e.pointerType === 'mouse' || e.pointerType === '')
    }
    const draw = () => {
      box.style.display = 'block'
      box.style.left = `${Math.min(from!, to)}px`
      box.style.width = `${Math.abs(to - from!)}px`
      box.style.height = `${el.clientHeight}px`
    }
    zr.on('mousedown', (e) => {
      const event = e.event as MouseEvent | undefined
      if (!event || event.button !== 0 || event.shiftKey || !isMouse(event)) return
      if (!inPlot(e.offsetX, e.offsetY)) return
      from = e.offsetX
      to = e.offsetX
    })
    zr.on('mousemove', (e) => {
      if (from == null) return
      to = e.offsetX
      if (Math.abs(to - from) >= MIN_SELECT_PX) draw()
    })
    const finish = (x: number | null) => {
      if (from == null) return
      if (x != null) to = x
      const start = from
      from = null
      box.style.display = 'none'
      if (Math.abs(to - start) < MIN_SELECT_PX) return
      swallowClick = true
      const y = el.clientHeight / 2
      const a = timeAt(start, y)
      const b = timeAt(to, y)
      if (Number.isFinite(a) && Number.isFinite(b)) handlers.select!({ min: Math.min(a, b), max: Math.max(a, b) }, api)
    }
    zr.on('mouseup', (e) => finish(e.offsetX))
    const onDocumentUp = () => finish(null)
    document.addEventListener('mouseup', onDocumentUp)
    cleanups.push(() => {
      document.removeEventListener('mouseup', onDocumentUp)
      box.remove()
    })
  }

  // ---- The wheel scrolls the page, never the chart (a chart this tall
  // would trap it). Ctrl+wheel -- a trackpad's pinch -- zooms.
  const onWheel = (event: Event) => {
    if (!(event as WheelEvent).ctrlKey) event.stopPropagation()
  }
  for (const type of ['wheel', 'mousewheel', 'DOMMouseScroll']) {
    el.addEventListener(type, onWheel, { capture: true })
    cleanups.push(() => el.removeEventListener(type, onWheel, { capture: true }))
  }

  if (handlers.datazoom) {
    chart.on('datazoom', () => {
      const dz = (chart.getOption() as { dataZoom?: Partial<ChartWindow & { startValue: number; endValue: number }>[] })
        .dataZoom?.[0]
      if (!dz) return
      handlers.datazoom!(
        { min: Number(dz.startValue), max: Number(dz.endValue), start: Number(dz.start), end: Number(dz.end) },
        api
      )
    })
  }
  if (handlers.legendselectchanged) {
    chart.on('legendselectchanged', (params) => {
      handlers.legendselectchanged!({ ...((params as { selected?: Record<string, boolean> }).selected ?? {}) }, api)
    })
  }
  if (handlers.hover) {
    const at = (params: { event?: { offsetX?: number; offsetY?: number } }) => ({
      x: params.event?.offsetX ?? 0,
      y: params.event?.offsetY ?? 0,
    })
    chart.on('mouseover', (params) => {
      if (params.seriesId == null) return
      handlers.hover!({ seriesId: String(params.seriesId), data: params.data, ...at(params) }, api)
    })
    chart.on('mouseout', (params) => {
      if (params.seriesId != null) handlers.hover!(null, api)
    })
  }

  // The box changes size (a phone turned, the sidebar folded): fit it.
  if (typeof ResizeObserver !== 'undefined') {
    const observer = new ResizeObserver(() => {
      if (!chart.isDisposed()) chart.resize()
    })
    observer.observe(el)
    cleanups.push(() => observer.disconnect())
  }

  return {
    setOption: api.setOption,
    destroy: () => {
      for (const cleanup of cleanups) cleanup()
      if (!chart.isDisposed()) chart.dispose()
    },
  }
}
