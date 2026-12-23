/**
 * What the conditioning page remembers and offers
 * (`fermentationSeries/preferences`): its own views, kept apart from the
 * fermentation page's choice for the same batch, and its time windows.
 */
import { describe, expect, it } from 'vitest'
import {
  CONDITIONING_RANGE_PRESETS,
  CONDITIONING_VIEWS,
  conditioningViewKey,
  fermentationViewKey,
  loadChartFilters,
  loadConditioningView,
  saveConditioningView,
} from '@/composables/fermentationSeries/preferences'
import { toTooltipSeries } from '@/composables/fermentationSeries/tooltip'

const storage = () => {
  const map = new Map<string, string>()
  return {
    getItem: (key: string) => map.get(key) ?? null,
    setItem: (key: string, value: string) => {
      map.set(key, value)
    },
  }
}

describe('the conditioning page’s views', () => {
  it('are Trend, Readings, Notes, Flavour and Setup', () => {
    expect(CONDITIONING_VIEWS.map((v) => v.label)).toEqual(['Trend', 'Readings', 'Notes', 'Flavour', 'Setup'])
  })

  it('open on Trend until one is chosen', () => {
    expect(loadConditioningView(41, storage())).toBe('trend')
    expect(loadConditioningView(41, null)).toBe('trend')
  })

  it('are remembered per batch, apart from the fermentation page’s', () => {
    const store = storage()
    saveConditioningView(41, 'setup', store)
    expect(loadConditioningView(41, store)).toBe('setup')
    expect(loadConditioningView(42, store)).toBe('trend')
    expect(conditioningViewKey(41)).not.toBe(fermentationViewKey(41))
    expect(store.getItem(fermentationViewKey(41))).toBeNull()
  })

  it('ignore a view the page does not have', () => {
    const store = storage()
    store.setItem(conditioningViewKey(41), 'plan')
    expect(loadConditioningView(41, store)).toBe('trend')
  })

  it('survive a storage that throws', () => {
    const broken = {
      getItem: () => {
        throw new Error('denied')
      },
      setItem: () => {
        throw new Error('denied')
      },
    }
    expect(loadConditioningView(41, broken)).toBe('trend')
    expect(() => saveConditioningView(41, 'notes', broken)).not.toThrow()
  })
})

describe('the conditioning chart’s windows and switches', () => {
  it('have no "Since pitch"', () => {
    expect(CONDITIONING_RANGE_PRESETS.map((p) => p.key)).toEqual(['24h', '3d', '7d', 'all'])
  })

  it('remember the carbonation curve switched off', () => {
    const store = storage()
    store.setItem(
      'hoppybrew.fermentationChart.41.conditioning',
      JSON.stringify({ preset: '7d', hiddenMetrics: ['carbonation', 'nonsense'], hiddenSources: [] })
    )
    expect(loadChartFilters('41.conditioning', store)).toEqual({
      preset: '7d',
      hiddenMetrics: ['carbonation'],
      hiddenSources: [],
    })
  })
})

describe('the tooltip', () => {
  it('reads the top of a target temperature range in degrees', () => {
    const top = toTooltipSeries({ id: 'target-temperature-max', name: 'Target temperature, highest', data: [] })
    expect(top).toMatchObject({ decimals: 1, suffix: ' °C' })
  })
})
