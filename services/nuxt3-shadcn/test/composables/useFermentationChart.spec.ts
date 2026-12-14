/**
 * The trend chart's state and drawing, split out of FermentationTracker.vue
 * (#66): what the toolbar remembers, when a drawing happens, and that each
 * drawing replaces the last one.
 */
import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { computed, defineComponent, h, nextTick, ref } from 'vue'

import { useFermentationChart } from '@/composables/useFermentationChart'
import { chartFiltersKey, groupBySource, type FermentationPlan } from '@/composables/useFermentationSeries'
import { windowOf } from './chartOptionReaders'

const CHART_DATA = {
  timestamps: ['2026-12-06T09:00:00Z', '2026-12-06T10:00:00Z'],
  gravity: [1.06, 1.055],
  temperature: [19.0, 19.2],
  ph: [null, null] as (number | null)[],
  abv: [0, 0.66],
  attenuation: [0, 8],
  device_id: [1, 1],
  reading_id: [11, 12],
  devices: { '1': 'iSpindel 1' },
}

const setup = (options: { plan?: FermentationPlan | null; width?: number } = {}) => {
  const charts: { el: HTMLElement; options: any; destroy: ReturnType<typeof vi.fn> }[] = []
  const beforeDraw = vi.fn()
  const chartData = ref<any>(null)
  const loading = ref(false)
  const el = document.createElement('div')
  Object.defineProperty(el, 'clientWidth', { value: options.width ?? 1000 })
  const chartEl = ref<HTMLElement | null>(null)
  let api!: ReturnType<typeof useFermentationChart>
  const Host = defineComponent({
    setup() {
      api = useFermentationChart({
        batchId: () => 7,
        plan: () => options.plan ?? null,
        chartEl,
        chartData,
        chartSources: computed(() => groupBySource(chartData.value)),
        annotations: ref([]),
        loading,
        view: ref('trend'),
        colorMode: ref('light'),
        isDark: ref(false),
        createChart: (target, o) => {
          const chart = { el: target, options: o, destroy: vi.fn() }
          charts.push(chart)
          return chart
        },
        onPointClick: vi.fn(),
        onChartClick: vi.fn(),
        onNoteClick: vi.fn(),
        beforeDraw,
      })
      return () => h('div')
    },
  })
  const wrapper = mount(Host)
  return { api: () => api, wrapper, charts, chartData, chartEl, el, loading, beforeDraw }
}

describe('useFermentationChart', () => {
  beforeEach(() => localStorage.clear())
  afterEach(() => vi.restoreAllMocks())

  it('draws nothing until the data, the element and the readings are all there', () => {
    const t = setup()
    t.api().renderCharts()
    expect(t.charts).toHaveLength(0)
    t.chartData.value = CHART_DATA
    t.api().renderCharts()
    expect(t.charts).toHaveLength(0)
    t.chartEl.value = t.el
    t.loading.value = true
    t.api().renderCharts()
    expect(t.charts).toHaveLength(0)
    t.loading.value = false
    t.api().renderCharts()
    expect(t.charts).toHaveLength(1)
    expect(t.charts[0].el).toBe(t.el)
    expect(t.beforeDraw).toHaveBeenCalledTimes(1)
  })

  it('replaces the previous chart on each drawing, and lets it go on unmount', () => {
    const t = setup()
    t.chartData.value = CHART_DATA
    t.chartEl.value = t.el
    t.api().renderCharts()
    t.api().renderCharts()
    expect(t.charts).toHaveLength(2)
    expect(t.charts[0].destroy).toHaveBeenCalledTimes(1)
    t.wrapper.unmount()
    expect(t.charts[1].destroy).toHaveBeenCalledTimes(1)
  })

  it('draws once the data is in and the element is laid out, then on a new element', async () => {
    const t = setup()
    t.chartData.value = CHART_DATA
    t.chartEl.value = t.el
    await nextTick()
    // The element alone does not draw: the data has not been announced.
    expect(t.charts).toHaveLength(0)
    await t.api().drawWhenLaidOut()
    expect(t.charts).toHaveLength(1)
    // The same element again draws nothing new; a new one (back from another
    // view) does.
    const other = document.createElement('div')
    t.chartEl.value = other
    await nextTick()
    await nextTick()
    expect(t.charts).toHaveLength(2)
    expect(t.charts[1].el).toBe(other)
  })

  it('remembers the window and the switches per batch, and redraws', () => {
    const t = setup()
    t.chartData.value = CHART_DATA
    t.chartEl.value = t.el
    t.api().setPreset('3d')
    t.api().toggleMetric('ph')
    t.api().toggleSource('device-1')
    expect(t.charts).toHaveLength(3)
    expect(JSON.parse(localStorage.getItem(chartFiltersKey(7))!)).toMatchObject({
      preset: '3d',
      hiddenMetrics: ['ph'],
      hiddenSources: ['device-1'],
    })
    t.api().toggleMetric('ph')
    expect(t.api().filters.value.hiddenMetrics).toEqual([])
  })

  it('takes a dragged zoom over the preset until Reset zoom or a new preset', () => {
    const t = setup()
    t.chartData.value = CHART_DATA
    t.chartEl.value = t.el
    t.api().renderCharts()
    // The chart reports a dragged window through the options it was built
    // with; the composable keeps it and redraws with it.
    t.charts[0].options.handlers.select({ min: 1000, max: 2000 })
    expect(t.api().zoomRange.value).toEqual({ min: 1000, max: 2000 })
    expect(t.charts).toHaveLength(2)
    expect(windowOf(t.charts[1].options)).toEqual({ min: 1000, max: 2000 })
    t.api().resetZoom()
    expect(t.api().zoomRange.value).toBeNull()
    expect(t.charts).toHaveLength(3)
    t.api().zoomRange.value = { min: 1, max: 2 }
    t.api().setPreset('all')
    expect(t.api().zoomRange.value).toBeNull()
  })

  it('offers "Show whole plan" on a phone and presses it under All with no zoom', () => {
    const plan = {
      started_at: '2026-12-06T08:00:00Z',
      steps: [],
      target: [],
      ends_at: '2026-12-30T08:00:00Z',
    } as unknown as FermentationPlan
    const t = setup({ plan, width: 390 })
    t.chartData.value = CHART_DATA
    t.chartEl.value = t.el
    t.api().renderCharts()
    expect(t.api().compact.value).toBe(true)
    t.api().toggleWholePlan()
    expect(t.api().filters.value.preset).toBe('all')
    expect(t.api().wholePlanOn.value).toBe(true)
    expect(t.api().showWholePlanToggle.value).toBe(true)
    t.api().toggleWholePlan()
    expect(t.api().wholePlanOn.value).toBe(false)
  })

  it('shows only the switches a phone needs', () => {
    const t = setup({ width: 390 })
    t.chartData.value = CHART_DATA
    t.chartEl.value = t.el
    expect(t.api().shownMetricToggles.value).toHaveLength(6)
    t.api().renderCharts()
    // Gravity and temperature only: no pH, pressure, plan or notes here.
    expect(t.api().shownMetricToggles.value.map((x) => x.key)).toEqual(['gravity', 'temperature'])
  })

  it('reloads the remembered filters for another batch and drops the zoom', () => {
    localStorage.setItem(chartFiltersKey(8), JSON.stringify({ preset: '24h', hiddenMetrics: [], hiddenSources: [] }))
    const t = setup()
    t.api().zoomRange.value = { min: 1, max: 2 }
    t.api().resetForBatch(8)
    expect(t.api().filters.value.preset).toBe('24h')
    expect(t.api().zoomRange.value).toBeNull()
  })
})
