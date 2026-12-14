/**
 * Hovering and moving around the trend (owner, 7 Dec 2026, on #474 live:
 * "when i hover over the trend, i dont see any trace lines or context
 * readings. and when i zoom, i need to be able to scroll left, right").
 *
 * In the browser every hover threw in Highcharts' Series.setState (the chart
 * library then), because the line series carried `states: undefined`, so
 * neither the crosshair nor the tooltip was ever drawn. The unit tests mock
 * the library, so they could not see it; these pin the options that matter
 * (now ECharts'), and the tooltip's own lookup.
 */
import { describe, expect, it } from 'vitest'

import {
  buildFermentationChartOptions,
  fermentationTooltip,
  groupBySource,
  nearestReading,
  stepAt,
  targetAt,
  tooltipRows,
  windowFromExtremes,
  type ChartData,
} from '@/composables/useFermentationSeries'
import { batch34Plan, NOW_ON_PITCH_EVENING } from '../components/fermentationPlanFixture'
import { bandsOf, fakeChart, tooltipAt } from './chartOptionReaders'

// Batch 34's pitch evening: the two iSpindels report seconds apart, never at
// the same instant, plus one hand reading.
const READINGS: ChartData = {
  timestamps: ['2026-12-07T19:00:00Z', '2026-12-07T19:00:40Z', '2026-12-07T19:30:00Z', '2026-12-07T19:30:25Z', '2026-12-07T19:40:00Z'],
  device_id: [1, 2, 1, 2, null],
  reading_id: [11, 12, 13, 14, 15],
  gravity: [1.065, 1.061, 1.0648, 1.0606, 1.062],
  temperature: [16.5, 15.7, 16.6, 15.8, null],
  ph: [null, null, null, null, null],
  abv: [0, 0, 0, 0, 0],
  attenuation: [0, 0, 0, 0, 0],
  devices: { '1': 'iSpindel 1 · FermZilla A', '2': 'iSpindel 2 · FermZilla B' },
}

const at = (iso: string) => Date.parse(iso)

const build = (view = {}) =>
  buildFermentationChartOptions(groupBySource(READINGS), {}, batch34Plan(), NOW_ON_PITCH_EVENING, view)


describe('hovering the trend', () => {
  it('leaves no option undefined (an explicit undefined broke every hover once)', () => {
    for (const s of build().series) {
      for (const value of Object.values(s)) expect(value).not.toBeUndefined()
    }
  })

  it('draws a crosshair that snaps to the nearest reading', () => {
    const { tooltip } = build()
    expect(tooltip.trigger).toBe('axis')
    expect(tooltip.axisPointer).toMatchObject({ type: 'line', snap: true, lineStyle: { width: 1, type: 'dashed' } })
    // And no line fades while the tooltip reads them all: nothing asks for
    // the library's focus-and-blur.
    for (const s of build().series) expect(s.emphasis?.focus).toBeUndefined()
  })

  it('leaves the step bands without pointer events, so they cannot block the hover', () => {
    const options = build({ onZoom: () => {}, onPointClick: () => {} })
    expect(bandsOf(options)).toHaveLength(5)
    const marks = options.series.find((s: any) => s.id === 'marks')
    expect(marks.silent).toBe(true)
    expect(marks.markArea.silent).toBe(true)
    expect(marks.markLine.silent).toBe(true)
  })

  it('shares one tooltip listing every fermenter, the hand reading and the target', () => {
    const options = build()
    const x = at('2026-12-07T19:30:00Z')
    const html = tooltipAt(options, x)
    // The time, in the browser's own zone (UTC in the specs).
    expect(html).toContain('7 Dec 2026, 19:30')
    // The plan step at that time, with the start of its notes.
    expect(html).toContain('Step: <b>Primary</b>')
    expect(html).toContain('Yeast eats most of the sugar.')
    // Both iSpindels, though B reported 25 s later (the same moment: no time
    // of its own).
    expect(html).toContain('Gravity · iSpindel 1 · FermZilla A: <b>1.065</b>')
    expect(html).toContain('Gravity · iSpindel 2 · FermZilla B: <b>1.061</b>')
    expect(html).not.toContain('(19:30)')
    expect(html).toContain('Temperature · iSpindel 1 · FermZilla A: <b>16.6 °C</b>')
    // The hand reading ten minutes later still counts, with its own time.
    expect(html).toContain('Gravity · Manual: <b>1.062</b>')
    expect(html).toContain('(19:40)')
    // The target there: 18 °C, 0.69 bar.
    expect(html).toContain('Target temperature: <b>18.0 °C</b>')
    expect(html).toContain('Target pressure: <b>10 psi (0.69 bar)</b>')
    // Nothing from the scenery series.
    expect(html).not.toContain('marks')
  })

  it('leaves out series switched off in the legend', () => {
    const options = build()
    const chart = fakeChart()
    options.handlers.legendselectchanged(
      { 'Gravity · iSpindel 2 · FermZilla B': false, 'Target pressure': false, 'Gravity · Manual': true },
      chart
    )
    const html = tooltipAt(options, at('2026-12-07T19:30:00Z'))
    expect(html).not.toContain('FermZilla B: <b>1.06')
    expect(html).not.toContain('Target pressure')
    expect(html).toContain('Gravity · iSpindel 1 · FermZilla A')
    // The axes refit to what is left.
    expect(chart.calls.setOption).toHaveLength(1)
    expect(chart.calls.setOption[0].yAxis.map((a: any) => a.id)).toEqual(['gravity-axis', 'temperature-axis', 'pressure-axis'])
  })

  it('escapes names and notes, which the brewer typed', () => {
    const plan = batch34Plan()
    plan.steps[0].notes = '<img src=x onerror=alert(1)> & stir'
    const html = fermentationTooltip(at('2026-12-07T19:30:00Z'), [], plan, (_f, t) => String(t))
    expect(html).not.toContain('<img')
    expect(html).toContain('&lt;img src=x onerror=alert(1)&gt; &amp; stir')
  })
})

describe('the tooltip lookup', () => {
  it('takes the nearest reading within two hours, and nothing further away', () => {
    const data = [[1000, 1.05], [5000, 1.04], [9000, null]]
    expect(nearestReading(data, 4000)).toEqual([5000, 1.04])
    expect(nearestReading(data, 9000)).toEqual([5000, 1.04])
    expect(nearestReading([[0, 1]], 3 * 3600e3)).toBeNull()
  })

  it('interpolates a ramp and holds a stepped target, with no value outside the plan', () => {
    const ramp = [[0, 18], [100, 20], [200, 20]]
    expect(targetAt(ramp, 50)).toBe(19)
    expect(targetAt(ramp, 200)).toBe(20)
    expect(targetAt(ramp, 300)).toBeNull()
    expect(targetAt(ramp, -1)).toBeNull()
    expect(targetAt([[0, 0.7], [100, 0.8]], 50, true)).toBe(0.7)
    // A gap in the plan stays a gap.
    expect(targetAt([[0, 18], [100, null]], 50)).toBeNull()
  })

  it('names the step whose span holds the time', () => {
    const plan = batch34Plan()
    expect(stepAt(plan, Date.parse(plan.steps[1].start!) + 1)?.name).toBe('Free rise / clean-up')
    expect(stepAt(plan, Date.parse(plan.ends_at!) + 1)).toBeNull()
    expect(stepAt(null, 0)).toBeNull()
  })

  it('rounds each value as its series says', () => {
    const rows = tooltipRows(
      [{ id: 'gravity:device-1', name: 'Gravity', data: [[0, 1.0612]], decimals: 3 }],
      0
    )
    expect(rows).toEqual([{ name: 'Gravity', color: undefined, value: 1.0612, text: '1.061', at: undefined }])
  })
})

describe('moving a zoomed window', () => {
  it("pans with Shift+drag, pinches, and has a time slider; the wheel is the page's", () => {
    const { dataZoom } = build()
    const inside = dataZoom.find((z: any) => z.type === 'inside')
    const slider = dataZoom.find((z: any) => z.type === 'slider')
    expect(inside).toMatchObject({ xAxisIndex: 0, moveOnMouseMove: 'shift', filterMode: 'none' })
    // No plain wheel zoom: it would stop the page from scrolling over the
    // chart. Ctrl+wheel is a trackpad's pinch.
    expect(inside.zoomOnMouseWheel).toBe('ctrl')
    expect(inside.moveOnMouseWheel).toBe(false)
    // A finger on the chart scrolls the page.
    expect(inside.preventDefaultMouseMove).toBe(false)
    expect(slider).toMatchObject({ xAxisIndex: 0, filterMode: 'none' })
    // The chart fills the page's box rather than a fixed size.
    expect(build().height).toBeUndefined()
  })

  it('reports a pan, a pinch or a slider move to the page, and refits the axes', () => {
    const moves: any[] = []
    const { handlers } = build({ onWindowMove: (range: any, all: boolean) => moves.push([range, all]) })
    const chart = fakeChart()
    handlers.datazoom({ min: at('2026-12-07T19:00:00Z'), max: at('2026-12-07T19:35:00Z'), start: 10, end: 20 }, chart)
    handlers.datazoom({ min: 0, max: 100, start: 0, end: 100 }, chart)
    expect(moves).toEqual([
      [{ min: at('2026-12-07T19:00:00Z'), max: at('2026-12-07T19:35:00Z') }, false],
      [{ min: 0, max: 100 }, true],
    ])
    // Zoomed in to half an hour, gravity's axis spans that half hour's readings.
    const gravity = chart.calls.setOption[0].yAxis.find((a: any) => a.id === 'gravity-axis')
    expect(gravity.min).toBeLessThanOrEqual(1.0606)
    expect(gravity.max).toBeGreaterThanOrEqual(1.065)
    expect(gravity.max - gravity.min).toBeLessThan(0.01)
  })

  it('ignores the chart setting itself up, and needs no listener', () => {
    expect(windowFromExtremes({ min: 1, max: 2 })).toBeNull()
    expect(windowFromExtremes({ trigger: 'navigator', min: NaN, max: 1 })).toBeNull()
    expect(() => build().handlers.datazoom({ min: 1, max: 2, start: 5, end: 6 }, fakeChart())).not.toThrow()
  })
})
