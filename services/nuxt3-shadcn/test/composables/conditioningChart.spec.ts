/**
 * The conditioning page's trend (`fermentationSeries/conditioning`): the
 * readings typed in since packaging as the chart's data, the targets as a
 * plan with no steps, and the carbonation estimate merged in as a curve on
 * its own axis. Nothing of the fermentation.
 */
import { describe, expect, it } from 'vitest'
import {
  CO2_AHEAD_SERIES_ID,
  CO2_AXIS_ID,
  CO2_SERIES_ID,
  CO2_SERIES_NAME,
  CONDITIONING_MIN_SPAN,
  carbonationAt,
  carbonationColour,
  carbonationCurveKey,
  carbonationLines,
  conditioningChartData,
  conditioningPlan,
  conditioningSpan,
  withCarbonation,
  withMarkerLegend,
} from '@/composables/fermentationSeries/conditioning'
import { buildFermentationChartOptions, groupBySource } from '@/composables/useFermentationSeries'
import {
  BOTTLE_ESTIMATE,
  EQUAL_KEGS_ESTIMATE,
  KEGS_ESTIMATE,
  KEG_ESTIMATE,
  NO_RECORD_ESTIMATE,
} from '../utils/carbonationEstimates'

const NOW = Date.parse('2026-12-21T12:00:00Z')
const START = Date.parse('2026-12-14T00:00:00Z')

const READINGS = [
  { id: 2, timestamp: '2026-12-18T08:00:00Z', temperature: 3.2, pressure_bar: 0.76, gravity: 1.011, ph: 4.3 },
  { id: 1, timestamp: '2026-12-15T08:00:00Z', temperature: 3.1, pressure_bar: 0.75 },
  { id: 3, timestamp: '2026-12-19T08:00:00Z', temperature: 9, pressure_bar: 0.2, excluded: true },
]

const options = (estimate = KEG_ESTIMATE, view = {}) => {
  const span = conditioningSpan({ start: START, estimate, readings: [], now: NOW, current: true })
  const base = buildFermentationChartOptions(
    groupBySource(conditioningChartData(READINGS, { pressure: estimate.method !== 'bottles' })),
    {},
    conditioningPlan(estimate, span, NOW),
    NOW,
    {}
  ) as Record<string, any>
  return { base, merged: withCarbonation(base, estimate, view) as Record<string, any> }
}

describe('conditioningChartData', () => {
  it('is the readings in time order, as one hand-read source', () => {
    const data = conditioningChartData(READINGS)
    expect(data.reading_id).toEqual([1, 2])
    expect(data.temperature).toEqual([3.1, 3.2])
    expect(data.pressure_bar).toEqual([0.75, 0.76])
    const sources = groupBySource(data)
    expect(sources.map((s) => s.key)).toEqual(['manual'])
  })

  it('leaves gravity and pH to the table', () => {
    const data = conditioningChartData(READINGS)
    expect(data.gravity).toEqual([null, null])
    expect(data.ph).toEqual([null, null])
    expect(data.attenuation).toEqual([null, null])
  })

  it('lists the hidden readings instead of charting them', () => {
    expect(conditioningChartData(READINGS).excluded_reading_id).toEqual([3])
  })

  it('has no pressure for bottles', () => {
    expect(conditioningChartData(READINGS, { pressure: false }).pressure_bar).toEqual([null, null])
  })
})

describe('conditioningSpan', () => {
  it('runs from the start day to the end of the estimated curve', () => {
    const span = conditioningSpan({ start: START, estimate: KEG_ESTIMATE, readings: [], now: START + 3600e3, current: true })
    expect(span).toEqual({ start: START, end: Date.parse('2026-12-22T01:00:00Z') })
  })

  it('reaches now while the beer is conditioning, and no further for a finished batch', () => {
    const late = Date.parse('2026-12-30T00:00:00Z')
    const input = { start: START, estimate: KEG_ESTIMATE, readings: [], now: late }
    expect(conditioningSpan({ ...input, current: true })!.end).toBe(late)
    expect(conditioningSpan({ ...input, current: false })!.end).toBe(Date.parse('2026-12-22T01:00:00Z'))
  })

  it('starts at the first reading when nothing else dates it, a day wide at least', () => {
    const first = Date.parse('2026-12-15T08:00:00Z')
    const span = conditioningSpan({ start: null, estimate: null, readings: [first], now: NOW, current: false })
    expect(span).toEqual({ start: first, end: first + 24 * 3600e3 })
  })

  it('is null when nothing dates the chart', () => {
    expect(conditioningSpan({ start: null, estimate: NO_RECORD_ESTIMATE, readings: [], now: NOW, current: true })).toBeNull()
  })
})

describe('conditioningPlan', () => {
  const span = { start: START, end: NOW }

  it('holds the keg temperature and the regulator pressure across the span', () => {
    const plan = conditioningPlan(KEG_ESTIMATE, span, NOW)!
    expect(plan.steps).toEqual([])
    expect(plan.target.map((p) => Date.parse(p.time))).toEqual([START, NOW])
    expect(plan.target[0]).toMatchObject({ temperature_c: 3, pressure_bar: 0.754, temperature_max_c: null })
  })

  it('is the 18-22 °C range, and no pressure, for bottles', () => {
    const plan = conditioningPlan(BOTTLE_ESTIMATE, span, NOW)!
    expect(plan.target[0]).toMatchObject({ temperature_c: 18, temperature_max_c: 22, pressure_bar: null })
  })

  it('still has the targets when there is no packaging record', () => {
    expect(conditioningPlan(NO_RECORD_ESTIMATE, span, NOW)!.target[0].temperature_c).toBe(3)
  })

  it('is null without an estimate or a span', () => {
    expect(conditioningPlan(null, span, NOW)).toBeNull()
    expect(conditioningPlan(KEG_ESTIMATE, null, NOW)).toBeNull()
  })
})

describe('the chart the page draws', () => {
  it('has the hand readings and the targets, and nothing from the fermenter', () => {
    const { base } = options()
    const ids = base.series.map((s: any) => s.id)
    expect(ids).toEqual(['temperature:manual', 'pressure:manual', 'target-temperature', 'target-pressure', 'marks'])
    expect(base.yAxis.map((a: any) => a.id)).toEqual(['temperature-axis', 'pressure-axis'])
  })

  it('draws no plan steps and no "now" of the plan', () => {
    const marks = options().base.series.find((s: any) => s.id === 'marks')
    expect(marks.markArea?.data ?? []).toEqual([])
    expect(marks.markLine?.data ?? []).toEqual([])
  })

  it('names the two ends of the bottles\' temperature range', () => {
    const names = options(BOTTLE_ESTIMATE).base.series.map((s: any) => s.name)
    expect(names).toContain('Target temperature, lowest')
    expect(names).toContain('Target temperature, highest')
    expect(names).not.toContain('Target pressure')
    expect(names).not.toContain('Pressure')
  })
})

describe('withCarbonation', () => {
  it('adds the curve on an axis of its own: solid so far, dashed ahead', () => {
    const { merged } = options()
    const axis = merged.yAxis.find((a: any) => a.id === CO2_AXIS_ID)
    expect(axis).toMatchObject({ position: 'left', name: 'CO2 (volumes, estimate)' })
    const past = merged.series.find((s: any) => s.id === CO2_SERIES_ID)
    const ahead = merged.series.find((s: any) => s.id === CO2_AHEAD_SERIES_ID)
    expect(past.yAxisId).toBe(CO2_AXIS_ID)
    expect(past.lineStyle.type).toBe('solid')
    expect(ahead.lineStyle.type).not.toBe('solid')
    // They meet at the estimate's "as of" moment.
    expect(past.data.at(-1)[0]).toBe(NOW)
    expect(ahead.data[0]).toEqual(past.data.at(-1))
    expect(ahead.data.at(-1)).toEqual([Date.parse('2026-12-22T01:00:00Z'), 2.4])
  })

  it('draws the target volumes as a horizontal line', () => {
    const past = options().merged.series.find((s: any) => s.id === CO2_SERIES_ID)
    expect(past.markLine.data[0]).toMatchObject({ yAxis: 2.5, name: 'Target carbonation' })
  })

  it('names itself an estimate in the legend and the tooltip', () => {
    const { merged } = options()
    expect(merged.legend.data).toContain(CO2_SERIES_NAME)
    expect(CO2_SERIES_NAME).toContain('estimate')
    const html = merged.tooltip.formatter([{ axisValue: Date.parse('2026-12-16T14:00:00Z') }])
    expect(html).toContain('Carbonation: <b>≈ 1.87 vol</b> of 2.5 (estimate)')
  })

  it('never fits the temperature axis tighter than two degrees', () => {
    // A keg in a fridge: every reading the same, and on the target.
    const flat = [
      { id: 1, timestamp: '2026-12-15T08:00:00Z', temperature: 3, pressure_bar: 0.75 },
      { id: 2, timestamp: '2026-12-18T08:00:00Z', temperature: 3, pressure_bar: 0.75 },
    ]
    const span = conditioningSpan({ start: START, estimate: KEG_ESTIMATE, readings: [], now: NOW, current: true })
    const build = (view: Record<string, unknown>) => {
      const built = buildFermentationChartOptions(
        groupBySource(conditioningChartData(flat, { pressure: true })),
        {},
        conditioningPlan(KEG_ESTIMATE, span, NOW),
        NOW,
        view
      ) as Record<string, any>
      return built.yAxis.find((a: any) => a.id === 'temperature-axis')
    }
    const fitted = build({ minSpan: CONDITIONING_MIN_SPAN })
    expect(fitted.max - fitted.min).toBeGreaterThanOrEqual(2)
    expect(fitted.min).toBeLessThanOrEqual(2)
    expect(fitted.max).toBeGreaterThanOrEqual(4)
    // Without it (the fermentation page), the fit is as tight as before.
    const tight = build({})
    expect(tight.max - tight.min).toBeLessThan(0.5)
  })

  it('gives the spot checks their markers in the legend, and leaves lines as they were', () => {
    const { base, merged } = options()
    const legend = (withMarkerLegend(merged).legend as Record<string, any>).data
    // Temperature and pressure are markers only: without this the legend
    // (which hides markers) would show their names beside nothing.
    expect(legend).toContainEqual({ name: 'Temperature', itemStyle: { opacity: 1 } })
    expect(legend).toContainEqual({ name: 'Pressure', itemStyle: { opacity: 1 } })
    expect(legend).toContain(CO2_SERIES_NAME)
    expect(legend).toContain('Target temperature')
    // Pure: the options that came in keep their plain names.
    expect(base.legend.data).toContain('Temperature')
  })

  it('keeps the marks series last, so the notes still ride on it', () => {
    const { merged } = options()
    expect(merged.series.at(-1).id).toBe('marks')
  })

  it('does not change the options it was given', () => {
    const { base, merged } = options()
    expect(merged).not.toBe(base)
    expect(base.series.some((s: any) => s.id === CO2_SERIES_ID)).toBe(false)
    expect(base.yAxis.some((a: any) => a.id === CO2_AXIS_ID)).toBe(false)
  })

  it('returns the chart as it came when switched off, or with nothing to draw', () => {
    const { base } = options()
    expect(withCarbonation(base, KEG_ESTIMATE, { hidden: true })).toBe(base)
    expect(withCarbonation(base, NO_RECORD_ESTIMATE)).toBe(base)
    expect(withCarbonation(base, null)).toBe(base)
  })

  it('has no axis title on a phone: the unit is in the tick label', () => {
    const axis = options(KEG_ESTIMATE, { compact: true }).merged.yAxis.find((a: any) => a.id === CO2_AXIS_ID)
    expect(axis.name).toBe('')
    expect(axis.axisLabel.formatter(2)).toBe('2 vol')
  })

  it('draws a finished curve whole, with no projection', () => {
    const done = { ...KEG_ESTIMATE, as_of: '2026-12-22T01:00:00Z', outcome: 'ready' as const }
    const { merged } = options(done)
    expect(merged.series.some((s: any) => s.id === CO2_SERIES_ID)).toBe(true)
    expect(merged.series.some((s: any) => s.id === CO2_AHEAD_SERIES_ID)).toBe(false)
  })
})

describe('withCarbonation, for kegs that are not equally full', () => {
  const AS_OF = Date.parse('2026-12-17T12:00:00Z')
  const curves = (merged: Record<string, any>) =>
    merged.series.filter((s: any) => String(s.id).startsWith(CO2_SERIES_ID))

  it('draws one curve per fill level, each named by its litres', () => {
    const { merged } = options(KEGS_ESTIMATE)
    expect(curves(merged).map((s: any) => [s.id, s.name])).toEqual([
      [CO2_SERIES_ID, 'Carbonation, 2 × 19 L (estimate)'],
      [CO2_AHEAD_SERIES_ID, 'Carbonation, 2 × 19 L (estimate)'],
      [`${CO2_SERIES_ID}-1`, 'Carbonation, 9.5 L (estimate)'],
      [`${CO2_AHEAD_SERIES_ID}-1`, 'Carbonation, 9.5 L (estimate)'],
    ])
    expect(merged.legend.data).toEqual(
      expect.arrayContaining(['Carbonation, 2 × 19 L (estimate)', 'Carbonation, 9.5 L (estimate)'])
    )
    expect(merged.legend.data).not.toContain(CO2_SERIES_NAME)
    // One axis and one target line for all of them.
    expect(merged.yAxis.filter((a: any) => a.id === CO2_AXIS_ID)).toHaveLength(1)
    expect(curves(merged).filter((s: any) => s.markLine)).toHaveLength(1)
  })

  it('tells the curves apart by shade, and splits each at the same moment', () => {
    const { merged } = options(KEGS_ESTIMATE)
    const [full, , half, halfAhead] = curves(merged)
    expect(full.lineStyle.color).toBe(carbonationColour(false, 0))
    expect(half.lineStyle.color).toBe(carbonationColour(false, 1))
    expect(half.lineStyle.color).not.toBe(full.lineStyle.color)
    expect(full.data.at(-1)[0]).toBe(AS_OF)
    expect(half.data.at(-1)[0]).toBe(AS_OF)
    // The half-full keg is ahead of the full ones at every moment.
    expect(half.data.at(-1)[1]).toBeGreaterThan(full.data.at(-1)[1])
    expect(halfAhead.lineStyle.type).not.toBe('solid')
  })

  it('says which curve is which, for the key under the chart', () => {
    expect(carbonationCurveKey(KEGS_ESTIMATE)).toEqual([
      { litres: '2 × 19 L', colour: carbonationColour(false, 0) },
      { litres: '9.5 L', colour: carbonationColour(false, 1) },
    ])
    expect(carbonationCurveKey(KEGS_ESTIMATE, true)[1]!.colour).toBe(carbonationColour(true, 1))
    expect(carbonationCurveKey(EQUAL_KEGS_ESTIMATE)).toEqual([])
    expect(carbonationCurveKey(KEG_ESTIMATE)).toEqual([])
    expect(carbonationCurveKey(null)).toEqual([])
  })

  it('has a tooltip row per curve', () => {
    const html = options(KEGS_ESTIMATE).merged.tooltip.formatter([
      { axisValue: Date.parse('2026-12-16T14:00:00Z') },
    ])
    expect(html).toContain('Carbonation, 2 × 19 L: <b>≈ 1.87 vol</b> of 2.5 (estimate)')
    expect(html).toContain('Carbonation, 9.5 L: <b>≈ 2.18 vol</b> of 2.5 (estimate)')
  })

  it('draws equal kegs as the one curve it always was', () => {
    const { merged } = options(EQUAL_KEGS_ESTIMATE)
    expect(curves(merged).map((s: any) => [s.id, s.name])).toEqual([
      [CO2_SERIES_ID, CO2_SERIES_NAME],
      [CO2_AHEAD_SERIES_ID, CO2_SERIES_NAME],
    ])
  })

  it('marks when each fill level is ready, the quicker one first', () => {
    const lines = carbonationLines(KEGS_ESTIMATE, { now: AS_OF, current: true })
    expect(lines.map((l) => [l.id, l.label?.text, l.value])).toEqual([
      ['now', 'now', AS_OF],
      ['carbonation-ready', '2 × 19 L ready (estimate)', Date.parse('2026-12-21T22:50:00Z')],
      ['carbonation-ready-1', '9.5 L ready (estimate)', Date.parse('2026-12-18T06:24:00Z')],
    ])
    // Once the half-full keg is there, only the full ones are still ahead.
    const later = Date.parse('2026-12-19T00:00:00Z')
    expect(carbonationLines(KEGS_ESTIMATE, { now: later, current: true }).map((l) => l.id)).toEqual([
      'now',
      'carbonation-ready',
    ])
    // Equal kegs: the one line, unnamed.
    expect(carbonationLines(EQUAL_KEGS_ESTIMATE, { now: AS_OF, current: true })[1]).toMatchObject({
      id: 'carbonation-ready',
      label: { text: 'ready (estimate)' },
    })
  })
})

describe('carbonationAt', () => {
  const points: [number, number][] = [[0, 1], [10, 2], [20, 2.5]]
  it('reads the curve between its points, and nothing outside it', () => {
    expect(carbonationAt(points, 5)).toBe(1.5)
    expect(carbonationAt(points, 20)).toBe(2.5)
    expect(carbonationAt(points, -1)).toBeNull()
    expect(carbonationAt(points, 21)).toBeNull()
  })
})

describe('carbonationLines', () => {
  it('marks now and the estimated ready date while conditioning', () => {
    const lines = carbonationLines(KEG_ESTIMATE, { now: NOW, current: true })
    expect(lines.map((l) => l.id)).toEqual(['now', 'carbonation-ready'])
    expect(lines[1]).toMatchObject({ value: Date.parse('2026-12-22T01:00:00Z'), label: { text: 'ready (estimate)' } })
  })

  it('leaves out a ready date already behind', () => {
    const later = Date.parse('2026-12-23T00:00:00Z')
    expect(carbonationLines(KEG_ESTIMATE, { now: later, current: true }).map((l) => l.id)).toEqual(['now'])
  })

  it('has no "now" for a finished batch, but keeps when it was ready', () => {
    expect(carbonationLines(BOTTLE_ESTIMATE, { now: NOW, current: false }).map((l) => l.id)).toEqual([
      'carbonation-ready',
    ])
  })

  it('has only "now" without an estimate', () => {
    expect(carbonationLines(NO_RECORD_ESTIMATE, { now: NOW, current: true }).map((l) => l.id)).toEqual(['now'])
  })
})
