/**
 * `composables/useFermentationSeries` after its split into
 * `composables/fermentationSeries/` (#66).
 *
 * The facade must keep exporting exactly what it did -- Nuxt auto-imports
 * every one of those names, and a dozen files import them -- and nothing of
 * the modules' internals. The internals themselves get their own tests here.
 */
import { describe, it, expect } from 'vitest'
import * as facade from '@/composables/useFermentationSeries'
import { ms, num } from '@/composables/fermentationSeries/shared'
import { METRIC_COLORS, METRIC_COLORS_DARK } from '@/composables/fermentationSeries/palette'
import * as sources from '@/composables/fermentationSeries/sources'
import * as palette from '@/composables/fermentationSeries/palette'
import * as plan from '@/composables/fermentationSeries/plan'
import * as layout from '@/composables/fermentationSeries/layout'
import * as tooltip from '@/composables/fermentationSeries/tooltip'
import * as chartOptions from '@/composables/fermentationSeries/chartOptions'
import * as preferences from '@/composables/fermentationSeries/preferences'

/** The runtime exports of useFermentationSeries.ts: as before the split, and
 * the dark palettes. */
const PUBLIC_NAMES = [
  'AXIS_IDS',
  'COMPACT_CHART_WIDTH',
  'COMPACT_LOOKAHEAD_MS',
  'COMPACT_LOOKBEHIND_MS',
  'DEFAULT_CHART_FILTERS',
  'FERMENTATION_VIEWS',
  'MANUAL_SOURCE_NAME',
  'METRIC_COLORS',
  'METRIC_COLORS_DARK',
  'RANGE_PRESETS',
  'SOURCE_COLORS',
  'TARGET_COLORS',
  'TARGET_COLORS_DARK',
  'TOOLTIP_READING_WINDOW_MS',
  'buildFermentationChartOptions',
  'chartAxes',
  'chartExtent',
  'chartFiltersKey',
  'compactRange',
  'fermentationTooltip',
  'fermentationViewKey',
  'groupBySource',
  'isCompactChart',
  'latestPerSource',
  'loadChartFilters',
  'loadFermentationView',
  'nearestReading',
  'planOverlay',
  'psiToBar',
  'rangeForPreset',
  'saveChartFilters',
  'saveFermentationView',
  'sourceColors',
  'stepAt',
  'targetAt',
  'tooltipRows',
  'windowFromExtremes',
]

describe('useFermentationSeries facade', () => {
  it('exports the same names as before the split, and no internals', () => {
    expect(Object.keys(facade).sort()).toEqual([...PUBLIC_NAMES].sort())
  })

  it('re-exports the modules’ own values, not copies', () => {
    const modules = [sources, palette, plan, layout, tooltip, chartOptions, preferences] as Record<string, unknown>[]
    for (const name of PUBLIC_NAMES) {
      const owner = modules.find((m) => name in m)
      expect(owner, name).toBeDefined()
      expect((facade as Record<string, unknown>)[name], name).toBe(owner![name])
    }
  })
})

describe('shared conversions', () => {
  it('num keeps finite numbers only', () => {
    expect(num(1.05)).toBe(1.05)
    expect(num(0)).toBe(0)
    expect(num(NaN)).toBeNull()
    expect(num(Infinity)).toBeNull()
    expect(num('1.05')).toBeNull()
    expect(num(null)).toBeNull()
  })

  it('ms reads an ISO time and refuses anything else', () => {
    expect(ms('2026-12-11T12:00:00Z')).toBe(Date.UTC(2026, 11, 11, 12))
    expect(ms('')).toBeNull()
    expect(ms(null)).toBeNull()
    expect(ms(undefined)).toBeNull()
    expect(ms('not a time')).toBeNull()
  })
})

describe('dark metric colours', () => {
  it('has a dark shade for every metric', () => {
    expect(Object.keys(METRIC_COLORS_DARK).sort()).toEqual(Object.keys(METRIC_COLORS).sort())
    for (const key of Object.keys(METRIC_COLORS) as (keyof typeof METRIC_COLORS)[]) {
      expect(METRIC_COLORS_DARK[key]).not.toBe(METRIC_COLORS[key])
    }
  })

  it('is what a lone source is drawn in on the dark surface', () => {
    const lone = facade.groupBySource({
      timestamps: ['2026-12-11T10:00:00Z'],
      gravity: [1.05],
      temperature: [19],
      ph: [null],
      abv: [null],
      attenuation: [null],
      device_id: [3],
    })
    const opts = facade.buildFermentationChartOptions(lone, {}, null, 0, { dark: true })
    const colours = Object.fromEntries(opts.series.map((s: any) => [s.id, s.itemStyle?.color]))
    expect(colours['gravity:device-3']).toBe(METRIC_COLORS_DARK.gravity)
    expect(colours['temperature:device-3']).toBe(METRIC_COLORS_DARK.temperature)
  })
})

describe('tooltip internals', () => {
  it('escapeHtml escapes the five HTML characters', () => {
    expect(tooltip.escapeHtml(`<b a="1">'x' & y</b>`)).toBe(
      '&lt;b a=&quot;1&quot;&gt;&#39;x&#39; &amp; y&lt;/b&gt;'
    )
  })

  it('wrapLines breaks on words and ends a cut note with an ellipsis', () => {
    expect(tooltip.wrapLines('one two three', 7)).toEqual(['one two', 'three'])
    expect(tooltip.wrapLines('  spaced   out  ', 60)).toEqual(['spaced out'])
    expect(tooltip.wrapLines('a b c d e f', 1, 3)).toEqual(['a', 'b', 'c …'])
    expect(tooltip.wrapLines('', 10)).toEqual([])
  })

  it('toTooltipSeries reduces a chart series option to what the rows read', () => {
    expect(
      tooltip.toTooltipSeries({
        id: 'gravity:manual',
        name: 'Gravity',
        itemStyle: { color: '#257de0' },
        data: [[1, 2]],
      })
    ).toEqual({
      id: 'gravity:manual',
      name: 'Gravity',
      color: '#257de0',
      visible: true,
      data: [[1, 2]],
      step: undefined,
      decimals: 3,
      suffix: '',
    })
    // Decimals and unit follow the metric, a target's too; the legend says
    // whether it is shown.
    expect(
      tooltip.toTooltipSeries({ id: 'target-pressure', name: 'Target pressure', data: [], step: 'end' }, false)
    ).toMatchObject({ visible: false, step: 'end', decimals: 2, suffix: ' bar' })
    expect(tooltip.toTooltipSeries({ id: 'temperature:device-1' })).toMatchObject({ decimals: 1, suffix: ' °C' })
    expect(tooltip.toTooltipSeries({ itemStyle: { color: { type: 'linear' } } }, false)).toEqual({
      id: undefined,
      name: '',
      color: undefined,
      visible: false,
      data: [],
      step: undefined,
      decimals: undefined,
      suffix: undefined,
    })
  })
})
