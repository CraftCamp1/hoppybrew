/**
 * The fermentation plan drawn behind the readings (batch 34, 7 Dec 2026):
 * a target temperature that ramps where the profile ramps, a target pressure
 * on its own axis, one band per step and a "now" line.
 */
import { PALETTE } from '@/lib/palette'
import { describe, expect, it } from 'vitest'

import {
  buildFermentationChartOptions,
  groupBySource,
  planOverlay,
  psiToBar,
  type ChartData,
} from '@/composables/useFermentationSeries'
import { batch34Plan, NOW_ON_PITCH_EVENING } from '../components/fermentationPlanFixture'
import { axisTitles, bandsOf, linesOf, seriesNames } from './chartOptionReaders'

const READINGS = {
  timestamps: ['2026-12-07T18:00:00Z', '2026-12-07T18:15:00Z'],
  gravity: [1.06, 1.06],
  temperature: [17.0, 17.4],
  ph: [null, null],
  abv: [0, 0],
  attenuation: [0, 0],
  device_id: [1, 2],
  reading_id: [1, 2],
  devices: { '1': 'iSpindel 1 · FermZilla A', '2': 'iSpindel 2 · FermZilla B' },
} as ChartData

describe('planOverlay', () => {
  it('is empty without a plan, or before a plan has dates', () => {
    expect(planOverlay(null).series).toEqual([])
    const undated = batch34Plan({ target: [], status: 'not_started', started_at: null })
    const overlay = planOverlay(undated, NOW_ON_PITCH_EVENING)
    expect(overlay.series).toEqual([])
    expect(overlay.plotBands).toEqual([])
  })

  it('draws the target temperature with its ramps on the temperature axis', () => {
    const { series } = planOverlay(batch34Plan(), NOW_ON_PITCH_EVENING)
    const temperature = series.find((s) => s.id === 'target-temperature')!
    expect(temperature.name).toBe('Target temperature')
    expect(temperature.yAxisId).toBe('temperature-axis')
    // Long dashes, neutral, no points: behind the readings.
    expect(temperature.lineStyle).toMatchObject({ color: PALETTE.light.mutedForeground, width: 2, type: [16, 6] })
    expect(temperature.showSymbol).toBe(false)
    const values = temperature.data.map((p: [number, number]) => p[1])
    // 18 held, ramp up to 20, held, ramp down to 2, step up to 3.
    expect(values.slice(0, 4)).toEqual([18, 18, 18, 20])
    expect(values).toContain(2)
    expect(values.at(-1)).toBe(3)
    // The free rise ramps over a day: 18 at its start, 20 a day later.
    const day = 86_400_000
    const rampStart = temperature.data[2][0]
    expect(temperature.data[3][0] - rampStart).toBe(day)
  })

  it('draws both ends of a temperature range, named apart', () => {
    const range = batch34Plan({
      steps: [],
      target: [
        { time: '2026-12-01T00:00:00Z', temperature_c: 18, temperature_max_c: 22, pressure_psi: null, pressure_bar: null, step_index: 0 },
        { time: '2026-12-15T00:00:00Z', temperature_c: 18, temperature_max_c: 22, pressure_psi: null, pressure_bar: null, step_index: 0 },
      ],
    })
    const { series, hasPressure } = planOverlay(range, NOW_ON_PITCH_EVENING)
    expect(series.map((s) => [s.id, s.name])).toEqual([
      ['target-temperature', 'Target temperature, lowest'],
      ['target-temperature-max', 'Target temperature, highest'],
    ])
    expect(series[1].data.map((p: [number, number]) => p[1])).toEqual([22, 22])
    expect(series[1].yAxisId).toBe('temperature-axis')
    expect(hasPressure).toBe(false)
  })

  it('adds a stepped target pressure, in bar, when the profile has pressure', () => {
    const overlay = planOverlay(batch34Plan(), NOW_ON_PITCH_EVENING)
    expect(overlay.hasPressure).toBe(true)
    const pressure = overlay.series.find((s) => s.id === 'target-pressure')!
    // Held until the next point (Highcharts called it 'left').
    expect(pressure.step).toBe('end')
    expect(pressure.yAxisId).toBe('pressure-axis')
    expect(pressure.data[0][1]).toBeCloseTo(0.69, 2)
  })

  it('leaves pressure out when no step has one', () => {
    const plan = batch34Plan()
    plan.target = plan.target.map((p) => ({ ...p, pressure_psi: null as number | null, pressure_bar: null as number | null }))
    const overlay = planOverlay(plan, NOW_ON_PITCH_EVENING)
    expect(overlay.hasPressure).toBe(false)
    expect(overlay.series.map((s) => s.id)).toEqual(['target-temperature'])
  })

  it('names one band per step and marks now while the plan runs', () => {
    const overlay = planOverlay(batch34Plan(), NOW_ON_PITCH_EVENING)
    expect(overlay.plotBands.map((b) => b.label.text)).toEqual([
      'Primary',
      'Free rise / clean-up',
      'Dry hop',
      'Cold crash',
      'Keg & carbonate',
    ])
    expect(overlay.plotLines).toHaveLength(1)
    expect(overlay.plotLines[0]).toMatchObject({ value: NOW_ON_PITCH_EVENING, color: PALETTE.light.here, dash: 'dash' })
    expect(overlay.plotLines[0].label?.text).toBe('now')
  })

  it('draws no now line after the plan has ended', () => {
    const later = Date.parse('2027-02-01T00:00:00Z')
    expect(planOverlay(batch34Plan(), later).plotLines).toEqual([])
  })
})

describe('buildFermentationChartOptions with a plan', () => {
  it('keeps one series per metric and fermenter, then adds the targets', () => {
    const options = buildFermentationChartOptions(
      groupBySource(READINGS),
      {},
      batch34Plan(),
      NOW_ON_PITCH_EVENING
    )
    expect(seriesNames(options)).toEqual([
      'Gravity · iSpindel 1 · FermZilla A',
      'Gravity · iSpindel 2 · FermZilla B',
      'Temperature · iSpindel 1 · FermZilla A',
      'Temperature · iSpindel 2 · FermZilla B',
      'Target temperature',
      'Target pressure',
    ])
    // No pH axis: nobody took a pH (on the owner's phone it was an empty
    // title taking a sixth of the width).
    expect(axisTitles(options)).toEqual([
      'Gravity (SG)',
      'Temperature (°C)',
      'Pressure (bar / psi)',
    ])
    // The bands with their step names, and the "now" line, as mark areas
    // and a mark line on the scenery series.
    expect(bandsOf(options).map((b: any) => b.name)).toEqual([
      'Primary',
      'Free rise / clean-up',
      'Dry hop',
      'Cold crash',
      'Keg & carbonate',
    ])
    expect(linesOf(options)).toHaveLength(1)
    expect(linesOf(options)[0]).toMatchObject({ xAxis: NOW_ON_PITCH_EVENING, label: { formatter: 'now' } })
    // In the legend: the readings and the targets, not the scenery.
    expect(options.legend.data).toEqual(seriesNames(options))
  })

  it('without a plan, pressure or pH, the chart has gravity and temperature axes only', () => {
    const options = buildFermentationChartOptions(groupBySource(READINGS))
    expect(options.yAxis.map((a: any) => a.id)).toEqual(['gravity-axis', 'temperature-axis'])
    expect(bandsOf(options)).toEqual([])
    expect(seriesNames(options).some((name: string) => name.startsWith('Target'))).toBe(false)
  })

  it('charts a hand-read pressure as markers on the pressure axis', () => {
    const withPressure = {
      ...READINGS,
      timestamps: [...READINGS.timestamps, '2026-12-08T08:00:00Z'],
      gravity: [...READINGS.gravity, null],
      temperature: [...READINGS.temperature, null],
      ph: [...READINGS.ph, null],
      abv: [...READINGS.abv, null],
      attenuation: [...READINGS.attenuation, null],
      device_id: [...READINGS.device_id!, 1],
      reading_id: [1, 2, 3],
      pressure_bar: [null, null, 0.7],
    } as ChartData
    const options = buildFermentationChartOptions(groupBySource(withPressure))
    const pressure = options.series.find((s: any) => s.name.startsWith('Pressure'))
    expect(pressure.yAxisId).toBe('pressure-axis')
    expect(pressure.showSymbol).toBe(true)
    expect(pressure.lineStyle.width).toBe(0)
    expect(pressure.data).toEqual([[Date.parse('2026-12-08T08:00:00Z'), 0.7, 3]])
    expect(pressure.symbol).toBe('diamond')
    // Pressure starts at 0 on its axis.
    expect(options.yAxis.find((a: any) => a.id === 'pressure-axis').min).toBe(0)
    expect(options.yAxis.map((a: any) => a.id)).toEqual([
      'gravity-axis',
      'temperature-axis',
      'pressure-axis',
    ])
  })
})

describe('psiToBar', () => {
  it('converts and rounds', () => {
    expect(psiToBar(10)).toBe(0.69)
    expect(psiToBar(null)).toBeNull()
  })
})
