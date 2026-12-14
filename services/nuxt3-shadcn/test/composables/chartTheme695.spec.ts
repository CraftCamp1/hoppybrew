/**
 * The charts in dark mode and on a phone (#695, found by the #180 audit).
 *
 *   - The tooltip stayed white in dark mode, and the plot was #1f2937 on a
 *     #1a1d23 card. The plot is transparent now (the card shows through) and
 *     a dark tooltip is the popover's colour; light mode keeps the chart
 *     library's own tooltip and time slider, as before.
 *   - A phone's axis labels were 10 px; they are 12 px.
 *
 * The same for the profile temperature chart (mash and fermentation
 * profiles, the brew day's mash graph).
 */
import { describe, expect, it } from 'vitest'

import {
  buildFermentationChartOptions,
  fermentationTooltip,
  groupBySource,
  type ChartData,
} from '@/composables/useFermentationSeries'
import { isShortChart, SHORT_CHART_HEIGHT } from '@/composables/fermentationSeries/layout'
import { chartTheme } from '@/composables/fermentationTracker'
import { DARK_SURFACE } from '@/composables/chartSurface'
import { axisTitles } from './chartOptionReaders'
import {
  profileChartBoxHeight,
  profileProgressUpdate,
  profileTemperatureChartOptions,
} from '@/composables/profileTemperatureChart'
import { annotationOverlay, withAnnotations } from '@/composables/batchAnnotations'
import { batch34Plan, NOW_ON_PITCH_EVENING } from '../components/fermentationPlanFixture'

const READINGS: ChartData = {
  timestamps: ['2026-12-07T17:47:31Z', '2026-12-07T17:47:45Z', '2026-12-07T19:30:00Z', '2026-12-07T19:30:25Z'],
  device_id: [2, 1, 1, 2],
  reading_id: [1, 2, 3, 4],
  gravity: [1.061, 1.065, 1.0648, 1.0606],
  temperature: [15.7, 16.5, 16.6, 15.8],
  ph: [null, null, null, null],
  abv: [0, 0, 0, 0],
  attenuation: [0, 0, 0, 0],
}

const build = (dark: boolean, compact: boolean): any =>
  buildFermentationChartOptions(groupBySource(READINGS), chartTheme(dark), batch34Plan(), NOW_ON_PITCH_EVENING, {
    dark,
    compact,
  })

const VIEWS = [
  { name: 'a desktop', compact: false },
  { name: 'a phone', compact: true },
]

describe('the fermentation chart per theme', () => {
  for (const { name, compact } of VIEWS) {
    it(`draws on the card, light and dark, on ${name}`, () => {
      expect(build(false, compact).backgroundColor).toBe('transparent')
      expect(build(true, compact).backgroundColor).toBe('transparent')
    })

    it(`gives a dark tooltip the popover's colours on ${name}`, () => {
      const { tooltip } = build(true, compact)
      expect(tooltip.backgroundColor).toBe(DARK_SURFACE.popover)
      expect(tooltip.borderColor).toBe(DARK_SURFACE.border)
      expect(tooltip.textStyle).toMatchObject({ color: DARK_SURFACE.popoverText, fontSize: 12 })
      // The chart's own tooltip settings are all still there.
      expect(tooltip.trigger).toBe('axis')
      expect(typeof tooltip.formatter).toBe('function')
    })

    it(`leaves the light tooltip and time slider as the library draws them on ${name}`, () => {
      const { tooltip, dataZoom } = build(false, compact)
      expect(tooltip.backgroundColor).toBeUndefined()
      expect(tooltip.textStyle).toEqual({ fontSize: 12 })
      const slider = dataZoom.find((z: any) => z.type === 'slider')
      expect(slider.fillerColor).toBeUndefined()
      expect(slider.handleStyle).toBeUndefined()
      expect(slider.showDetail).toBe(false)
    })

    it(`darkens the time slider, keeping what it does, on ${name}`, () => {
      const { dataZoom } = build(true, compact)
      const slider = dataZoom.find((z: any) => z.type === 'slider')
      expect(slider).toMatchObject({
        type: 'slider',
        xAxisIndex: 0,
        filterMode: 'none',
        borderColor: DARK_SURFACE.border,
        handleStyle: { color: '#374151', borderColor: '#9ca3af' },
      })
      expect(slider.fillerColor).toMatch(/^rgba\(148, 163, 184/)
    })
  }

  it('keeps its dark tooltip with the timeline notes merged in', () => {
    const merged = withAnnotations(
      build(true, false),
      annotationOverlay(
        [
          {
            id: 1,
            batch_id: 34,
            kind: 'action',
            title: 'Dry hop',
            body: null,
            starts_at: '2026-12-07T19:00:00Z',
            ends_at: null,
            device_id: null,
            source: 'user',
            system_key: null,
          },
        ],
        groupBySource(READINGS),
        { dark: true }
      ),
      {}
    )
    expect(merged.tooltip.backgroundColor).toBe(DARK_SURFACE.popover)
    // The ring around a note's marker is the card's colour.
    const notes = merged.series.find((s: any) => s.id === 'notes')
    expect(notes.data[0].itemStyle.borderColor).toBe(DARK_SURFACE.popover)
  })

  it("writes a dark tooltip's notes and times in a lighter grey", () => {
    const series = [{ id: 'gravity:device-1', name: 'Gravity', data: [[1000, 1.05]], decimals: 3 }]
    const dateFormat = () => '7 Dec 2026, 20:00'
    const plan = batch34Plan()
    const x = Date.parse('2026-12-07T20:00:00Z')
    const dark = fermentationTooltip(x, series, plan, dateFormat, 60, 'psi', DARK_SURFACE.muted)
    const light = fermentationTooltip(x, series, plan, dateFormat)
    expect(dark).toContain(`color:${DARK_SURFACE.muted}`)
    expect(dark).not.toContain('#64748b')
    expect(light).toContain('color:#64748b')
  })
})

describe('the fermentation chart per viewport', () => {
  it('labels both axes at 12 px on a phone, light and dark', () => {
    for (const dark of [false, true]) {
      const { xAxis, yAxis } = build(dark, true)
      expect(xAxis.axisLabel.fontSize).toBe(12)
      for (const axis of yAxis) expect(axis.axisLabel.fontSize).toBe(12)
      // The theme's label colour survives.
      expect(xAxis.axisLabel.color).toBe(dark ? '#9ca3af' : '#374151')
      expect(yAxis[0].axisLabel.color).toBe(dark ? '#9ca3af' : '#374151')
    }
  })

  it("leaves a desktop's label sizes to the library (12 px), as before", () => {
    const { xAxis, yAxis } = build(false, false)
    expect(xAxis.axisLabel.fontSize).toBeUndefined()
    for (const axis of yAxis) expect(axis.axisLabel.fontSize).toBeUndefined()
  })
})

describe('a short chart (a phone held sideways)', () => {
  it('is short below 400 px of chart, and never before it is laid out', () => {
    expect(SHORT_CHART_HEIGHT).toBe(400)
    for (const h of [260, 292, 399]) expect(isShortChart(h)).toBe(true)
    // Upright phone (60% of 844), a desktop's minimum and its 60% of 900.
    for (const h of [400, 440, 506, 540]) expect(isShortChart(h)).toBe(false)
    expect(isShortChart(0)).toBe(false)
    expect(isShortChart(null)).toBe(false)
  })

  it('has no legend, and is otherwise the desktop chart', () => {
    const short: any = buildFermentationChartOptions(
      groupBySource(READINGS),
      chartTheme(false),
      batch34Plan(),
      NOW_ON_PITCH_EVENING,
      { short: true }
    )
    const desktop = build(false, false)
    expect(short.legend.show).toBe(false)
    expect(desktop.legend.show).toBe(true)
    expect(axisTitles(short)).toEqual(axisTitles(desktop))
    const slider = (o: any) => o.dataZoom.find((z: any) => z.type === 'slider')
    expect(slider(short).height).toBe(slider(desktop).height)
    // The plot takes the legend's room.
    expect(short.grid.bottom).toBeLessThan(desktop.grid.bottom)
  })
})

describe('the profile temperature chart', () => {
  const input = {
    steps: [
      { name: 'Mash in', temperature: 66, hold: 60 },
      { name: 'Mash out', temperature: 76, hold: 10, ramp: 8 },
    ],
    color: '#ef4444',
    timeUnit: 'min',
    tempUnit: '°C',
  }
  const options = (dark: boolean): any => profileTemperatureChartOptions(input, dark)

  it('draws on the card, light and dark', () => {
    expect(options(false).backgroundColor).toBe('transparent')
    expect(options(true).backgroundColor).toBe('transparent')
  })

  it("gives a dark tooltip the popover's colours and leaves the light one alone", () => {
    expect(options(true).tooltip).toMatchObject({
      backgroundColor: DARK_SURFACE.popover,
      textStyle: { color: DARK_SURFACE.popoverText },
    })
    expect(options(false).tooltip.backgroundColor).toBeUndefined()
  })

  it('draws the steps as before: ramp, then hold', () => {
    expect(options(false).series[0].data).toEqual([
      { value: [0, 66], name: 'Mash in' },
      { value: [60, 66], name: 'Mash in' },
      { value: [68, 76], name: 'Mash out' },
      { value: [78, 76], name: 'Mash out' },
    ])
  })

  it('says the step, the temperature and the time in its tooltip, escaped', () => {
    const tip = options(false).tooltip
    expect(tip.trigger).toBe('item')
    expect(tip.formatter({ name: 'Mash <in>', value: [60, 66] })).toBe('<b>Mash &lt;in&gt;</b><br/>66 °C @ 60 min')
  })

  it('takes its height from its box, which never outgrows the screen under the bars', () => {
    expect(options(false).height).toBeUndefined()
    expect(profileChartBoxHeight(220)).toBe('min(220px, calc(100svh - var(--batch-sticky-bars, 6.125rem)))')
  })

  it('marks "now" on the planned line, and moves it without a new chart', () => {
    const live: any = profileTemperatureChartOptions({ ...input, progressMinutes: 30 }, false)
    expect(live.series[0].markLine.data).toEqual([
      expect.objectContaining({ xAxis: 30, label: expect.objectContaining({ formatter: 'now' }) }),
    ])
    expect(live.series[0].markLine.data[0].lineStyle).toMatchObject({ color: '#ef4444', width: 2 })
    expect(options(false).series[0].markLine.data).toEqual([])
    const moved: any = profileProgressUpdate(31, '#ef4444')
    expect(moved.series[0].id).toBe(live.series[0].id)
    expect(moved.series[0].markLine.data[0].xAxis).toBe(31)
    expect((profileProgressUpdate(null, '#ef4444') as any).series[0].markLine.data).toEqual([])
  })

  it('draws the as-brewed steps as a second, dashed line with a legend', () => {
    const both: any = profileTemperatureChartOptions(
      { ...input, actualSteps: [{ name: 'Mash in', temperature: 65, hold: 70 }] },
      true
    )
    expect(both.legend.show).toBe(true)
    expect(both.series.map((s: any) => s.name)).toEqual(['Planned', 'As brewed'])
    expect(both.series[1].lineStyle.type).toEqual([7.5, 2.5])
    expect(both.series[1].symbol).toBe('diamond')
    expect(options(false).legend.show).toBe(false)
  })

  it('starts the temperature axis near the data, and ends on a cap when given', () => {
    expect(options(false).yAxis.scale).toBe(true)
    expect(options(false).yAxis.max).toBeUndefined()
    const capped: any = profileTemperatureChartOptions({ ...input, maxTemp: 100 }, false)
    expect(capped.yAxis.max).toBe(100)
    // About three steps, as the chart read before: not a ruler of 3 °C ticks.
    expect(capped.yAxis.splitNumber).toBe(3)
    expect(capped.yAxis.axisLabel.formatter(70)).toBe('70 °C')
  })
})
