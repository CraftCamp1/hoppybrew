/**
 * The trend on a phone (owner, 8 Dec 2026: "this graph is very good on pc, but
 * not so good on mobile"). On a 412 px Samsung, batch 34 a day after pitch:
 * three right-hand axes with titles took half the width (pH had no data,
 * pressure only the plan's target), the window was the whole three-week plan
 * with the day of readings in a sliver at its left edge, and there were two
 * legends. These pin the decisions, which are plain functions of the chart's
 * width, the data and the plan.
 */
import { describe, expect, it } from 'vitest'

import {
  buildFermentationChartOptions,
  chartAxes,
  chartExtent,
  compactRange,
  fermentationTooltip,
  groupBySource,
  isCompactChart,
  rangeForPreset,
  COMPACT_CHART_WIDTH,
  COMPACT_LOOKAHEAD_MS,
  COMPACT_LOOKBEHIND_MS,
  type ChartData,
} from '@/composables/useFermentationSeries'
import { batch34Plan, NOW_ON_PITCH_EVENING } from '../components/fermentationPlanFixture'
import { axisTitles, bandsOf, seriesNames } from './chartOptionReaders'

const HOUR = 3600 * 1000
const PITCH = Date.parse('2026-12-07T17:45:00Z')

// The two iSpindels' first readings after the pitch.
const READINGS: ChartData = {
  timestamps: ['2026-12-07T17:47:31Z', '2026-12-07T17:47:45Z', '2026-12-07T19:30:00Z', '2026-12-07T19:30:25Z'],
  device_id: [2, 1, 1, 2],
  reading_id: [1, 2, 3, 4],
  gravity: [1.061, 1.065, 1.0648, 1.0606],
  temperature: [15.7, 16.5, 16.6, 15.8],
  ph: [null, null, null, null],
  abv: [0, 0, 0, 0],
  attenuation: [0, 0, 0, 0],
  devices: { '1': 'iSpindel 1 · FermZilla A', '2': 'iSpindel 2 · FermZilla B' },
}

/** READINGS plus one hand reading with the given extra metric. */
const withHandReading = (extra: Partial<Record<'ph' | 'pressure_bar', number>>): ChartData => ({
  ...READINGS,
  timestamps: [...READINGS.timestamps, '2026-12-07T19:40:00Z'],
  device_id: [...READINGS.device_id!, 1],
  reading_id: [...READINGS.reading_id!, 5],
  gravity: [...READINGS.gravity, null],
  temperature: [...READINGS.temperature, null],
  ph: [...READINGS.ph, extra.ph ?? null],
  abv: [...READINGS.abv, null],
  attenuation: [...READINGS.attenuation, null],
  pressure_bar: [null, null, null, null, extra.pressure_bar ?? null],
})

const sources = groupBySource(READINGS)

const build = (compact: boolean, data: ChartData = READINGS) =>
  buildFermentationChartOptions(groupBySource(data), {}, batch34Plan(), NOW_ON_PITCH_EVENING, { compact })

describe('isCompactChart', () => {
  it('is a phone below 640 px of chart, whatever the device', () => {
    expect(COMPACT_CHART_WIDTH).toBe(640)
    for (const width of [294, 346, 360, 412, 639]) expect(isCompactChart(width)).toBe(true)
    for (const width of [640, 768, 958, 1280]) expect(isCompactChart(width)).toBe(false)
  })

  it('takes "not laid out yet" for a desktop, not a phone', () => {
    expect(isCompactChart(0)).toBe(false)
    expect(isCompactChart(null)).toBe(false)
    expect(isCompactChart(undefined)).toBe(false)
    expect(isCompactChart(Number.NaN)).toBe(false)
  })
})

describe('chartAxes: only axes with something to draw', () => {
  it('has no pH axis without a pH reading, on any width', () => {
    expect(chartAxes(sources, batch34Plan()).ph).toBe(false)
    expect(chartAxes(sources, batch34Plan(), true).ph).toBe(false)
    expect(chartAxes(groupBySource(withHandReading({ ph: 4.4 })), null, true).ph).toBe(true)
  })

  it("keeps the pressure axis for a plan's target on a desktop, not on a phone", () => {
    expect(chartAxes(sources, batch34Plan())).toEqual({
      gravity: true,
      temperature: true,
      ph: false,
      pressure: true,
    })
    expect(chartAxes(sources, batch34Plan(), true).pressure).toBe(false)
    // A gauge reading brings it back on a phone.
    expect(chartAxes(groupBySource(withHandReading({ pressure_bar: 0.7 })), batch34Plan(), true).pressure).toBe(true)
  })

  it('has a temperature axis for the target alone, and gravity when there is nothing', () => {
    expect(chartAxes([], batch34Plan(), true)).toMatchObject({ temperature: true, gravity: false })
    expect(chartAxes([], null)).toEqual({ gravity: true, temperature: false, ph: false, pressure: false })
  })
})

describe('compactRange: a phone opens on the readings, not the whole plan', () => {
  const extent = chartExtent(sources, batch34Plan())
  const now = NOW_ON_PITCH_EVENING

  it('reads the pitch, the readings and the end of the plan', () => {
    expect(extent).toEqual({
      pitchedAt: PITCH,
      firstReading: Date.parse('2026-12-07T17:47:31Z'),
      lastReading: Date.parse('2026-12-07T19:30:25Z'),
      planEnd: PITCH + 21 * 24 * HOUR,
    })
  })

  it('shows "All" from just before the pitch to a little after now', () => {
    const range = compactRange(rangeForPreset('all', now), extent, now)
    expect(range).toEqual({ min: PITCH - COMPACT_LOOKBEHIND_MS, max: now + COMPACT_LOOKAHEAD_MS })
    // About a day: the readings fill the width instead of a sliver of three weeks.
    expect((range.max! - range.min!) / HOUR).toBeCloseTo(22.25)
  })

  it('ends "Since pitch" a little after now too, from the pitch itself', () => {
    expect(compactRange(rangeForPreset('pitch', now, batch34Plan().started_at), extent, now)).toEqual({
      min: PITCH,
      max: now + COMPACT_LOOKAHEAD_MS,
    })
  })

  it('leaves the windows that already end now alone', () => {
    for (const preset of ['24h', '3d', '7d'] as const) {
      const range = rangeForPreset(preset, now)
      expect(compactRange(range, extent, now)).toEqual(range)
    }
  })

  it('reaches past a newest reading that is later than now (a clock ahead)', () => {
    const ahead = { ...extent, lastReading: now + 2 * HOUR }
    expect(compactRange({ min: null, max: null }, ahead, now).max).toBe(now + 2 * HOUR + COMPACT_LOOKAHEAD_MS)
  })

  it('cuts nothing off the end once the plan is over, or without a plan', () => {
    const later = PITCH + 30 * 24 * HOUR
    expect(compactRange({ min: null, max: null }, extent, later).max).toBeNull()
    const noPlan = chartExtent(sources, null)
    expect(compactRange({ min: null, max: null }, noPlan, now)).toEqual({
      min: Date.parse('2026-12-07T17:47:31Z') - COMPACT_LOOKBEHIND_MS,
      max: null,
    })
  })

  it('starts at the first reading when the pitch time is after every reading', () => {
    const typo = { ...extent, pitchedAt: now + 5 * HOUR }
    expect(compactRange({ min: null, max: null }, typo, now).min).toBe(
      Date.parse('2026-12-07T17:47:31Z') - COMPACT_LOOKBEHIND_MS
    )
  })

  it('fits the data when there is nothing at all', () => {
    const empty = chartExtent([], null)
    expect(compactRange({ min: null, max: null }, empty, now)).toEqual({ min: null, max: null })
  })
})

describe('buildFermentationChartOptions on a phone', () => {
  it('puts gravity left and temperature right, with the unit in short labels and no titles', () => {
    const { yAxis } = build(true)
    expect(yAxis.map((a: any) => a.id)).toEqual(['gravity-axis', 'temperature-axis'])
    expect(yAxis[0].position).toBe('left')
    expect(yAxis[1].position).toBe('right')
    expect(yAxis[0].axisLabel.formatter(1.05)).toBe('1.050')
    expect(yAxis[1].axisLabel.formatter(18)).toBe('18°')
    for (const axis of yAxis) {
      expect(axis.name).toBe('')
      // 12 px at least (#695: they were 10 px), close in to the plot.
      expect(axis.axisLabel.fontSize).toBe(12)
      expect(axis.axisLabel.margin).toBe(4)
    }
  })

  it("leaves the plan's target pressure off until there is a gauge reading", () => {
    expect(seriesNames(build(true))).not.toContain('Target pressure')
    expect(seriesNames(build(true))).toContain('Target temperature')
    const gauged = build(true, withHandReading({ pressure_bar: 0.7 }))
    expect(seriesNames(gauged)).toContain('Target pressure')
    expect(gauged.yAxis.find((a: any) => a.id === 'pressure-axis').axisLabel.formatter(0.7)).toBe('0.7 bar')
  })

  it('has one legend, the toolbar, and gives the plot the width', () => {
    const options = build(true)
    const { grid, legend, dataZoom, yAxis, series } = options
    expect(legend.show).toBe(false)
    expect(grid).toMatchObject({ left: 0, right: 2, top: 8 })
    // Gravity alone draws the grid; temperature's ticks sit on its lines.
    expect(yAxis.map((a: any) => a.splitLine.show)).toEqual([true, false])
    // Three time labels across a phone, so the days are not crowded out.
    expect(options.xAxis.splitNumber).toBe(3)
    expect(dataZoom.find((z: any) => z.type === 'slider')).toBeTruthy()
    // Everything else is as on a desktop: pinch, pan, the plan's bands.
    expect(dataZoom.find((z: any) => z.type === 'inside')).toMatchObject({ moveOnMouseMove: 'shift' })
    expect(bandsOf(options)).toHaveLength(5)
    expect(series.length).toBeGreaterThan(0)
  })

  it('wraps a step note narrower in the tooltip', () => {
    const plan = batch34Plan()
    plan.steps[0].notes =
      'Keep the heat belt on FermZilla A until the krausen drops, then let it free rise a degree.'
    const fmt = (_f: string, t: number) => String(t)
    const lines = (width?: number) =>
      fermentationTooltip(PITCH + HOUR, [], plan, fmt, width).split('<br/>').length
    expect(lines(36)).toBeGreaterThan(lines())
  })
})

describe('buildFermentationChartOptions on a desktop is what it was', () => {
  it('keeps the titles, the legend, one grid and the target pressure axis', () => {
    const options = build(false)
    const { yAxis, legend, grid } = options
    expect(axisTitles(options)).toEqual(['Gravity (SG)', 'Temperature (°C)', 'Pressure (bar / psi)'])
    expect(yAxis[1].axisLabel.formatter).toBeUndefined()
    // Temperature and pressure side by side on the right, outward.
    expect(yAxis.map((a: any) => a.position)).toEqual(['left', 'right', 'right'])
    expect(yAxis[1].offset).toBe(0)
    expect(yAxis[2].offset).toBeGreaterThan(0)
    expect(yAxis.map((a: any) => a.splitLine.show)).toEqual([true, false, false])
    expect(legend.show).toBe(true)
    expect(grid).toMatchObject({ left: 10, right: 10 })
    expect(seriesNames(options)).toContain('Target pressure')
  })
})
