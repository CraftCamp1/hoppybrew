/**
 * Reading the fermentation chart's ECharts options in the terms the specs
 * talk about: the visible window, a series' colour and line, the plan's
 * bands and lines, the axes' titles. One place that knows where ECharts
 * keeps each, so the specs assert intent rather than option paths.
 */
import type { ChartClickEvent } from '@/lib/echarts'

type Options = Record<string, any>

/** The visible time window (the page's preset or zoom); null ends fit the data. */
export const windowOf = (options: Options) => ({
  min: options.dataZoom?.[0]?.startValue ?? null,
  max: options.dataZoom?.[0]?.endValue ?? null,
})

/** A series by its name. */
export const seriesNamed = (options: Options, name: string) =>
  options.series.find((s: Options) => s.name === name)

/** The readings and targets, without the scenery series (bands and lines). */
export const dataSeries = (options: Options) =>
  options.series.filter((s: Options) => s.id !== 'marks' && s.id !== 'notes')

/** The names of the readings' and targets' series, in order. */
export const seriesNames = (options: Options) => dataSeries(options).map((s: Options) => s.name)

/** A series' colour (its points and line). */
export const colorOf = (series: Options) => series.itemStyle?.color

/** A series' line width (0: points only). */
export const lineWidthOf = (series: Options) => series.lineStyle?.width

/** The step bands and note windows, as ECharts mark areas (first item of each pair). */
export const bandsOf = (options: Options) =>
  (options.series.find((s: Options) => s.id === 'marks')?.markArea?.data ?? []).map((pair: Options[]) => pair[0])

/** The "now" and note lines, as ECharts mark lines. */
export const linesOf = (options: Options) =>
  options.series.find((s: Options) => s.id === 'marks')?.markLine?.data ?? []

/** The value axes' titles, in order (shown axes and hidden alike). */
export const axisTitles = (options: Options) =>
  options.yAxis.filter((a: Options) => a.id !== 'notes-axis').map((a: Options) => a.name)

/** A click on the plot, as lib/echarts.ts reports it. */
export const plotClick = (over: Partial<ChartClickEvent> = {}): ChartClickEvent => ({
  time: 0,
  chartX: 0,
  chartY: 0,
  item: null,
  nearestSeriesId: null,
  ...over,
})

/** A stand-in for the chart instance the handlers are given. */
export const fakeChart = () => {
  const calls: { setOption: Options[]; dispatchAction: Options[] } = { setOption: [], dispatchAction: [] }
  return {
    calls,
    setOption: (o: Options) => {
      calls.setOption.push(o)
    },
    dispatchAction: (a: Options) => {
      calls.dispatchAction.push(a)
    },
  }
}

/** The tooltip's text at a time, as ECharts asks the formatter for it. */
export const tooltipAt = (options: Options, time: number) =>
  options.tooltip.formatter([{ axisValue: time }])

/** A click on a reading's point: the item lib/echarts.ts reports for it. */
export const readingClick = (options: Options, readingId: number): ChartClickEvent => {
  for (const s of dataSeries(options)) {
    const data = (s.data ?? []).find((p: unknown) => Array.isArray(p) && p[2] === readingId)
    if (data) return plotClick({ time: data[0], item: { seriesId: s.id, data }, nearestSeriesId: s.id })
  }
  throw new Error(`no point for reading ${readingId}`)
}
