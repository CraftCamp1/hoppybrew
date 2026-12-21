/**
 * The trend chart's toolbar on its own (#66): it shows the filters it is
 * given and turns every button into an event for the tracker.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import FermentationChartToolbar from '@/components/batch/fermentation/FermentationChartToolbar.vue'
import type { ReadingSource, SeriesPoint } from '@/composables/fermentationSeries/sources'

const global = { stubs: { Icon: true } }

const props = (over: Record<string, unknown> = {}) => ({
  filters: { preset: 'all' as const, hiddenMetrics: ['ph' as const], hiddenSources: [] as string[] },
  zoomed: false,
  pitchedAt: null as string | null,
  showWholePlanToggle: false,
  wholePlanOn: false,
  metricToggles: [
    { key: 'gravity' as const, label: 'Gravity' },
    { key: 'ph' as const, label: 'pH' },
  ],
  compact: false,
  multiSource: false,
  sources: [] as ReadingSource[],
  colors: {},
  ...over,
})

describe('FermentationChartToolbar', () => {
  it('marks the hidden metrics and passes each click up', async () => {
    const wrapper = mount(FermentationChartToolbar, { props: props(), global })
    expect(wrapper.get('[data-testid="toggle-gravity"]').attributes('aria-pressed')).toBe('true')
    expect(wrapper.get('[data-testid="toggle-ph"]').attributes('aria-pressed')).toBe('false')
    expect(wrapper.get('[data-testid="toggle-ph"]').classes()).toContain('line-through')
    await wrapper.get('[data-testid="toggle-ph"]').trigger('click')
    expect(wrapper.emitted('toggle-metric')).toEqual([['ph']])
    await wrapper.get('[data-testid="range-all"]').trigger('click')
    expect(wrapper.emitted('set-preset')).toEqual([['all']])
    // No swatches without the phone layout, no fermenter row with one source.
    expect(wrapper.find('[data-testid="swatch-gravity"]').exists()).toBe(false)
    expect(wrapper.find('[aria-label="Fermenters"]').exists()).toBe(false)
  })

  it('keeps Reset zoom laid out but hidden until there is a zoom', async () => {
    const wrapper = mount(FermentationChartToolbar, { props: props(), global })
    const reset = () => wrapper.get('[data-testid="reset-zoom"]')
    expect(reset().classes()).toContain('invisible')
    expect(reset().attributes('aria-hidden')).toBe('true')
    await wrapper.setProps({ zoomed: true })
    expect(reset().classes()).not.toContain('invisible')
    await reset().trigger('click')
    expect(wrapper.emitted('reset-zoom')).toHaveLength(1)
  })

  it('disables "Since pitch" until the plan has a pitch time', async () => {
    const wrapper = mount(FermentationChartToolbar, { props: props(), global })
    expect(wrapper.get('[data-testid="range-pitch"]').attributes('disabled')).toBeDefined()
    await wrapper.setProps({ pitchedAt: '2026-12-01T10:00:00Z' })
    expect(wrapper.get('[data-testid="range-pitch"]').attributes('disabled')).toBeUndefined()
  })

  it('on a phone shows the whole-plan switch and a swatch per metric', async () => {
    const wrapper = mount(FermentationChartToolbar, {
      props: props({ compact: true, showWholePlanToggle: true }),
      global,
    })
    expect(wrapper.find('[data-testid="swatch-gravity"]').exists()).toBe(true)
    const whole = wrapper.get('[data-testid="whole-plan"]')
    expect(whole.text()).toContain('Show whole plan')
    await whole.trigger('click')
    expect(wrapper.emitted('toggle-whole-plan')).toHaveLength(1)
  })

  it('draws a spot-check metric as its marker, and the others as before', () => {
    const toggles = [
      { key: 'temperature' as const, label: 'Temperature' },
      { key: 'carbonation' as const, label: 'Carbonation' },
    ]
    // The fermentation page: temperature is a dashed line.
    const line = mount(FermentationChartToolbar, {
      props: props({ compact: true, metricToggles: toggles }),
      global,
    })
    expect(line.find('[data-testid="swatch-temperature"] line').exists()).toBe(true)
    // The conditioning page: read by hand, so a marker and no line.
    const marker = mount(FermentationChartToolbar, {
      props: props({ compact: true, metricToggles: toggles, spotChecks: ['temperature'] }),
      global,
    })
    expect(marker.find('[data-testid="swatch-temperature"] line').exists()).toBe(false)
    expect(marker.find('[data-testid="swatch-temperature"] path').exists()).toBe(true)
    expect(marker.find('[data-testid="swatch-carbonation"] line').exists()).toBe(true)
  })

  it('lists the fermenters when there is more than one', async () => {
    const sources = [
      { key: 'device-1', deviceId: 1, name: 'iSpindel', points: [] as SeriesPoint[] },
      { key: 'manual', deviceId: null, name: 'Manual', points: [] },
    ]
    const wrapper = mount(FermentationChartToolbar, {
      props: props({ multiSource: true, sources, colors: { 'device-1': '#123456', manual: '#654321' } }),
      global,
    })
    await wrapper.get('[data-testid="source-manual"]').trigger('click')
    expect(wrapper.emitted('toggle-source')).toEqual([['manual']])
    expect(wrapper.get('[data-testid="source-device-1"]').text()).toContain('iSpindel')
  })
})
