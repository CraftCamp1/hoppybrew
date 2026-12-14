/**
 * Fermentation readings split per source (batch 34, 2026-12-06: two
 * FermZillas, an iSpindel in each). Before this, every reading went into one
 * line, so the curve zigzagged between vessels and "current gravity" was
 * whichever sensor reported last.
 */
import { describe, expect, it } from 'vitest'

import {
  buildFermentationChartOptions,
  DEFAULT_CHART_FILTERS,
  groupBySource,
  latestPerSource,
  loadChartFilters,
  METRIC_COLORS,
  rangeForPreset,
  saveChartFilters,
  SOURCE_COLORS,
  sourceColors,
  type ChartData,
} from '@/composables/useFermentationSeries'
import { colorOf, fakeChart, lineWidthOf, readingClick, seriesNames, windowOf } from './chartOptionReaders'

const chartData = (rows: Array<[string, number | null, number | null, number | null, number | null]>, devices = {}) => ({
  timestamps: rows.map((r) => r[0]),
  device_id: rows.map((r) => r[1]),
  gravity: rows.map((r) => r[2]),
  temperature: rows.map((r) => r[3]),
  ph: rows.map((r) => r[4]),
  abv: rows.map(() => 0),
  attenuation: rows.map(() => 0),
  reading_id: rows.map((_, i) => i + 1),
  devices,
}) as ChartData

const DEVICES = { '1': 'iSpindel 1 · FermZilla A', '2': 'iSpindel 2 · FermZilla B' }

describe('groupBySource', () => {
  it('gives each device its own time-sorted list, with Manual last', () => {
    const sources = groupBySource(
      chartData(
        [
          ['2026-12-06T12:00:00Z', null, null, null, 4.4],
          ['2026-12-06T11:00:00Z', 2, 1.058, 19.5, null],
          ['2026-12-06T10:00:00Z', 1, 1.06, 19.0, null],
          ['2026-12-06T09:00:00Z', 2, 1.06, 19.2, null],
        ],
        DEVICES
      )
    )
    expect(sources.map((s) => s.name)).toEqual([
      'iSpindel 1 · FermZilla A',
      'iSpindel 2 · FermZilla B',
      'Manual',
    ])
    const two = sources[1].points.map((p) => p.time)
    expect(two).toEqual([...two].sort((a, b) => a - b))
    expect(sources[1].points.map((p) => p.gravity)).toEqual([1.06, 1.058])
  })

  it('treats chart-data from before device_id existed as all Manual', () => {
    const legacy = chartData([['2026-12-01T10:00:00Z', null, 1.05, 20, null]])
    delete legacy.device_id
    expect(groupBySource(legacy).map((s) => s.name)).toEqual(['Manual'])
  })
})

describe('latestPerSource', () => {
  it('keeps the last pH even when newer readings carry none', () => {
    const [one] = latestPerSource(
      groupBySource(
        chartData(
          [
            ['2026-12-06T09:00:00Z', 1, 1.06, 19.0, 5.2],
            ['2026-12-06T10:00:00Z', 1, 1.055, 19.4, null],
          ],
          DEVICES
        )
      )
    )
    expect(one.gravity).toBe(1.055)
    expect(one.temperature).toBe(19.4)
    expect(one.ph).toBe(5.2)
  })
})

describe('buildFermentationChartOptions', () => {
  it('draws one series per metric and source, named after the source', () => {
    const options = buildFermentationChartOptions(
      groupBySource(
        chartData(
          [
            ['2026-12-06T09:00:00Z', 1, 1.06, 19.0, null],
            ['2026-12-06T09:00:00Z', 2, 1.061, 19.2, null],
            ['2026-12-06T12:00:00Z', 2, null, null, 4.4],
            ['2026-12-06T13:00:00Z', null, 1.059, null, 5.1],
          ],
          DEVICES
        )
      )
    )
    expect(seriesNames(options)).toEqual([
      'Gravity · iSpindel 1 · FermZilla A',
      'Gravity · iSpindel 2 · FermZilla B',
      'Gravity · Manual',
      'Temperature · iSpindel 1 · FermZilla A',
      'Temperature · iSpindel 2 · FermZilla B',
      // Nobody measured iSpindel 1's pH: no empty series in the legend.
      'pH · iSpindel 2 · FermZilla B',
      'pH · Manual',
    ])
    const byName = Object.fromEntries(options.series.map((s: any) => [s.name, s]))
    // Colour follows the fermenter (7 Dec 2026: both iSpindels were amber).
    const [a, b] = SOURCE_COLORS.light.devices
    expect(colorOf(byName['Gravity · iSpindel 1 · FermZilla A'])).toBe(a)
    expect(colorOf(byName['Temperature · iSpindel 1 · FermZilla A'])).toBe(a)
    expect(colorOf(byName['Gravity · iSpindel 2 · FermZilla B'])).toBe(b)
    expect(colorOf(byName['pH · Manual'])).toBe(SOURCE_COLORS.light.manual)
    // The line is the series' colour too.
    expect(byName['Gravity · iSpindel 1 · FermZilla A'].lineStyle.color).toBe(a)
    expect(a).not.toBe(b)
    // The metric is the line style: gravity solid, temperature short-dashed.
    expect(byName['Gravity · iSpindel 1 · FermZilla A'].lineStyle.type).toBe('solid')
    expect(byName['Gravity · iSpindel 2 · FermZilla B'].lineStyle.type).toBe('solid')
    expect(byName['Temperature · iSpindel 2 · FermZilla B'].lineStyle.type).toEqual([4.5, 1.5])
    expect(lineWidthOf(byName['Gravity · iSpindel 1 · FermZilla A'])).toBe(2.5)
    expect(lineWidthOf(byName['Temperature · iSpindel 2 · FermZilla B'])).toBe(1.5)
    // pH is a spot check: markers, even when filed under a fermenter.
    expect(lineWidthOf(byName['pH · iSpindel 2 · FermZilla B'])).toBe(0)
    expect(byName['pH · iSpindel 2 · FermZilla B'].showSymbol).toBe(true)
    expect(byName['pH · iSpindel 2 · FermZilla B'].symbol).toBe('rect')
    // Hand readings are points, not a line -- not even on hover.
    expect(lineWidthOf(byName['Gravity · Manual'])).toBe(0)
    expect(byName['Gravity · Manual'].showSymbol).toBe(true)
    expect(byName['Gravity · Manual'].emphasis.lineStyle.width).toBe(0)
    expect(byName['Gravity · iSpindel 1 · FermZilla A'].showSymbol).toBe(false)
    // Axes: gravity left, temperature and pH right.
    // By id: an axis is only there with data, so its index moves.
    expect(byName['pH · Manual'].yAxisId).toBe('ph-axis')
    expect(options.yAxis.map((a: any) => a.id)).toEqual(['gravity-axis', 'temperature-axis', 'ph-axis'])
    expect(options.yAxis[0].axisLabel.formatter(1.05)).toBe('1.050')
    expect(options.yAxis.map((a: any) => a.position)).toEqual(['left', 'right', 'right'])
    expect(options.xAxis.type).toBe('time')
    expect(options.tooltip.axisPointer).toMatchObject({ snap: true })
    expect(options.tooltip.trigger).toBe('axis')
  })

  it('a third fermenter gets the third colour', () => {
    const options = buildFermentationChartOptions(
      groupBySource(
        chartData([
          ['2026-12-06T09:00:00Z', 1, 1.06, null, null],
          ['2026-12-06T09:00:00Z', 2, 1.06, null, null],
          ['2026-12-06T09:00:00Z', 3, 1.06, null, null],
        ])
      )
    )
    expect(options.series.filter((s: any) => s.id !== 'marks').map(colorOf)).toEqual([...SOURCE_COLORS.light.devices])
  })

  it('uses the dark steps of the same palette in dark mode', () => {
    const sources = groupBySource(
      chartData([
        ['2026-12-06T09:00:00Z', 1, 1.06, null, null],
        ['2026-12-06T09:00:00Z', 2, 1.06, null, null],
      ])
    )
    const options = buildFermentationChartOptions(sources, {}, null, Date.now(), { dark: true })
    expect(options.series.filter((s: any) => s.id !== 'marks').map(colorOf)).toEqual(SOURCE_COLORS.dark.devices.slice(0, 2))
  })

  it('hiding a fermenter does not repaint the other', () => {
    const sources = groupBySource(
      chartData(
        [
          ['2026-12-06T09:00:00Z', 1, 1.06, 19, null],
          ['2026-12-06T09:00:00Z', 2, 1.06, 19, null],
        ],
        DEVICES
      )
    )
    const options = buildFermentationChartOptions(sources, {}, null, Date.now(), {
      hiddenSources: ['device-1'],
    })
    expect(seriesNames(options)).toEqual([
      'Gravity · iSpindel 2 · FermZilla B',
      'Temperature · iSpindel 2 · FermZilla B',
    ])
    expect(options.series.filter((s: any) => s.id !== 'marks').every((s: any) => colorOf(s) === SOURCE_COLORS.light.devices[1])).toBe(true)
  })

  it('hides switched-off metrics and keeps the axes', () => {
    const sources = groupBySource(
      chartData(
        [
          ['2026-12-06T09:00:00Z', 1, 1.06, 19, null],
          ['2026-12-06T09:00:00Z', 2, 1.06, 19, 4.5],
        ],
        DEVICES
      )
    )
    const options = buildFermentationChartOptions(sources, {}, null, Date.now(), {
      hiddenMetrics: ['temperature', 'ph'],
    })
    expect(seriesNames(options)).toEqual([
      'Gravity · iSpindel 1 · FermZilla A',
      'Gravity · iSpindel 2 · FermZilla B',
    ])
    // The switched-off metrics keep their axes (nothing else moves); with
    // no line left on them they hide themselves.
    expect(options.yAxis).toHaveLength(3)
    expect(options.yAxis.map((a: any) => a.show)).toEqual([true, false, false])
  })

  it('sets the visible window and wires point clicks and zoom', () => {
    const clicked: number[] = []
    const zooms: any[] = []
    const options = buildFermentationChartOptions(
      groupBySource(chartData([['2026-12-06T09:00:00Z', 1, 1.06, 19, null]])),
      {},
      null,
      Date.now(),
      {
        xMin: 100,
        xMax: 200,
        onPointClick: (id) => clicked.push(id),
        onZoom: (r) => zooms.push(r),
      }
    )
    expect(windowOf(options)).toEqual({ min: 100, max: 200 })
    // The slider shows the same window over the whole batch.
    expect(options.dataZoom[1]).toMatchObject({ type: 'slider', startValue: 100, endValue: 200 })
    // Each point carries its reading id.
    expect(options.series[0].encode).toEqual({ x: 0, y: 1 })
    expect(options.series[0].data[0][2]).toBe(1)
    expect(options.handlers.click(readingClick(options, 1), fakeChart())).toBe(true)
    expect(clicked).toEqual([1])
    options.handlers.select({ min: 5, max: 9 }, fakeChart())
    options.handlers.select({ min: NaN, max: 9 }, fakeChart())
    expect(zooms).toEqual([{ min: 5, max: 9 }, null])
  })

  it('fits each value axis to the visible window, round at both ends', () => {
    const sources = groupBySource(
      chartData([
        ['2026-12-06T09:00:00Z', 1, 1.06, 19, null],
        ['2026-12-07T09:00:00Z', 1, 1.03, 21, null],
        ['2026-12-08T09:00:00Z', 1, 1.012, 18, null],
      ])
    )
    const whole = buildFermentationChartOptions(sources)
    expect(whole.yAxis[0]).toMatchObject({ min: 1.01, max: 1.06 })
    const lastDay = buildFermentationChartOptions(sources, {}, null, Date.now(), {
      xMin: Date.parse('2026-12-07T12:00:00Z'),
      xMax: Date.parse('2026-12-08T12:00:00Z'),
    })
    // Only the last reading in the window: a little room around 1.012.
    expect(lastDay.yAxis[0].min).toBeLessThanOrEqual(1.012)
    expect(lastDay.yAxis[0].max).toBeGreaterThanOrEqual(1.012)
    expect(lastDay.yAxis[0].max - lastDay.yAxis[0].min).toBeLessThan(0.01)
  })

  it('labels days as "8 Dec" and hours as "12:00", and keys each line by its stroke alone', () => {
    const options = buildFermentationChartOptions(
      groupBySource(chartData([['2026-12-06T09:00:00Z', 1, 1.06, 19, null]]))
    )
    expect(options.xAxis.axisLabel.formatter).toMatchObject({ day: '{d} {MMM}', hour: '{HH}:{mm}' })
    expect(options.xAxis.splitNumber).toBe(8)
    // The legend draws the line's dash, not its point marker.
    expect(options.legend.itemStyle).toEqual({ opacity: 0 })
  })

  it("puts the temperature axis's ticks on the gravity axis's grid lines", () => {
    const sources = groupBySource(
      chartData([
        ['2026-12-06T09:00:00Z', 1, 1.06, 19, null],
        ['2026-12-07T09:00:00Z', 1, 1.03, 21, null],
        ['2026-12-08T09:00:00Z', 1, 1.012, 18, null],
      ])
    )
    const [gravity, temperature] = buildFermentationChartOptions(sources).yAxis
    const steps = (a: { min: number; max: number; interval: number }) =>
      Math.round((a.max - a.min) / a.interval)
    expect(steps(temperature)).toBe(steps(gravity))
    expect(temperature.min).toBeLessThanOrEqual(18)
    expect(temperature.max).toBeGreaterThanOrEqual(21)
  })

  it('with a single source, names the series after the metric alone', () => {
    const options = buildFermentationChartOptions(
      groupBySource(
        chartData(
          [
            ['2026-12-06T09:00:00Z', 1, 1.06, 19.0, null],
            ['2026-12-06T10:00:00Z', 1, 1.058, 19.1, null],
          ],
          DEVICES
        )
      )
    )
    expect(seriesNames(options)).toEqual(['Gravity', 'Temperature'])
    expect(options.series[0].data).toEqual([
      [Date.parse('2026-12-06T09:00:00Z'), 1.06, 1],
      [Date.parse('2026-12-06T10:00:00Z'), 1.058, 2],
    ])
    // Nothing to tell apart but the metric: colour goes back to the metric.
    expect(colorOf(options.series[0])).toBe(METRIC_COLORS.gravity)
    expect(colorOf(options.series[1])).toBe(METRIC_COLORS.temperature)
  })
})

describe('sourceColors', () => {
  it('gives devices the device slots in order and Manual its own', () => {
    const sources = groupBySource(
      chartData([
        ['2026-12-06T09:00:00Z', null, null, null, 4.4],
        ['2026-12-06T09:00:00Z', 2, 1.06, null, null],
        ['2026-12-06T09:00:00Z', 1, 1.06, null, null],
      ])
    )
    expect(Object.fromEntries(sourceColors(sources))).toEqual({
      'device-1': SOURCE_COLORS.light.devices[0],
      'device-2': SOURCE_COLORS.light.devices[1],
      manual: SOURCE_COLORS.light.manual,
    })
  })
})

describe('rangeForPreset', () => {
  const NOW = Date.parse('2026-12-10T12:00:00Z')
  it('counts back from now', () => {
    // Up to now, not to the end of the plan's target line weeks ahead.
    expect(rangeForPreset('24h', NOW)).toEqual({ min: NOW - 24 * 3600e3, max: NOW })
    expect(rangeForPreset('7d', NOW).max).toBe(NOW)
    expect(rangeForPreset('3d', NOW).min).toBe(NOW - 72 * 3600e3)
    expect(rangeForPreset('7d', NOW).min).toBe(NOW - 168 * 3600e3)
    expect(rangeForPreset('all', NOW)).toEqual({ min: null, max: null })
  })
  it('starts at the pitch, or shows everything without one', () => {
    expect(rangeForPreset('pitch', NOW, '2026-12-07T17:45:00Z').min).toBe(
      Date.parse('2026-12-07T17:45:00Z')
    )
    expect(rangeForPreset('pitch', NOW, null).min).toBeNull()
  })
})

describe('chart filters in localStorage', () => {
  const store = () => {
    const data: Record<string, string> = {}
    return {
      data,
      getItem: (k: string) => (k in data ? data[k] : null),
      setItem: (k: string, v: string) => {
        data[k] = v
      },
    }
  }

  it('round-trips per batch', () => {
    const s = store()
    saveChartFilters(34, { preset: '3d', hiddenMetrics: ['ph'], hiddenSources: ['device-2'] }, s)
    expect(Object.keys(s.data)).toEqual(['hoppybrew.fermentationChart.34'])
    expect(loadChartFilters(34, s)).toEqual({
      preset: '3d',
      hiddenMetrics: ['ph'],
      hiddenSources: ['device-2'],
    })
    expect(loadChartFilters(35, s)).toEqual(DEFAULT_CHART_FILTERS)
  })

  it('ignores what it cannot trust', () => {
    const s = store()
    s.setItem('hoppybrew.fermentationChart.34', '{not json')
    expect(loadChartFilters(34, s)).toEqual(DEFAULT_CHART_FILTERS)
    s.setItem(
      'hoppybrew.fermentationChart.34',
      JSON.stringify({ preset: 'forever', hiddenMetrics: ['abv', 'ph', 3], hiddenSources: 'x' })
    )
    expect(loadChartFilters(34, s)).toEqual({ preset: 'all', hiddenMetrics: ['ph'], hiddenSources: [] })
  })
})
