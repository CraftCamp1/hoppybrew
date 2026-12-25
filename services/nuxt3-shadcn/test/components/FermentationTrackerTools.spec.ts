/**
 * The fermentation page, trend first (batch 34, 7 Dec 2026).
 *
 * - Trend | Plan | Readings | Stats: the chart is the default view, the rest
 *   one click away; the choice is kept per batch in localStorage.
 * - A one-line status strip sums up the plan and the latest value per
 *   fermenter; the current step's notes open over the page, not in it.
 * - A toolbar narrows the time window (presets, drag-to-zoom with Reset zoom)
 *   and switches metrics and fermenters on and off; also kept per batch.
 * - The long list of every reading is replaced by the Readings view: a
 *   per-fermenter summary and a table where readings are edited, hidden from
 *   the chart (reversible, 0075) or deleted -- one, ticked in bulk, or a
 *   time window.
 * - A click on a chart point opens that reading.
 *
 * The chart library is mocked; the options handed to it are what is checked. The
 * edit dialog renders in place.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import { bandsOf, colorOf, fakeChart, readingClick, seriesNamed, seriesNames, windowOf } from '../composables/chartOptionReaders'
import { batch34Plan } from './fermentationPlanFixture'
import { specGlobals } from '../utils/specGlobals'

const { chartSpy } = vi.hoisted(() => ({
  chartSpy: vi.fn((_el: HTMLElement, _options: any) => ({ destroy: vi.fn(), setOption: vi.fn() })),
}))
vi.mock('@/lib/echarts', () => ({ drawChart: chartSpy }))
vi.mock('@/components/ui/dialog', () => {
  const pass = { template: '<div><slot /></div>' }
  return {
    Dialog: pass,
    DialogContent: pass,
    DialogDescription: pass,
    DialogFooter: pass,
    DialogHeader: pass,
    DialogTitle: pass,
  }
})

const DEVICES = [
  { id: 1, name: 'iSpindel 1 · FermZilla A', device_type: 'ispindel', last_seen_at: null as string | null },
  { id: 2, name: 'iSpindel 2 · FermZilla B', device_type: 'ispindel', last_seen_at: null },
]

const READINGS = [
  { id: 11, source: 'device', device_id: 1, timestamp: '2026-12-06T09:00:00Z', gravity: 1.06, temperature: 19.0, ph: null as number | null, excluded: false, raw: { angle: 61.9, gravity_received: 19.27, gravity_unit: 'plato', calibrated: true } },
  { id: 12, source: 'device', device_id: 2, timestamp: '2026-12-06T09:05:00Z', gravity: 1.061, temperature: 19.4, ph: null as number | null, excluded: false },
  { id: 13, source: 'device', device_id: 2, timestamp: '2026-12-06T10:00:00Z', gravity: 1.142, temperature: 21.0, ph: null as number | null, excluded: false, raw: { angle: 89.2 } },
  { id: 14, source: 'manual', device_id: 2, timestamp: '2026-12-06T11:00:00Z', gravity: null, temperature: null, ph: 4.4, excluded: false },
  // Taken while the iSpindel was in the brewer's hand: hidden, still listed.
  { id: 15, source: 'device', device_id: 1, timestamp: '2026-12-06T11:15:00Z', gravity: 1.031, temperature: 18.0, ph: null, excluded: true },
]

const CHART = {
  timestamps: [
    '2026-12-06T09:00:00Z',
    '2026-12-06T09:05:00Z',
    '2026-12-06T10:00:00Z',
    '2026-12-06T11:00:00Z',
  ],
  gravity: [1.06, 1.061, null, null],
  temperature: [19.0, 19.4, 21.0, null],
  ph: [null, null, null, 4.4],
  abv: [0, 0, null, 0],
  attenuation: [0, 0, null, 0],
  device_id: [1, 2, 2, 2],
  reading_id: [11, 12, 13, 14],
  flat_reading_id: [13],
  excluded_reading_id: [15],
  devices: { '1': DEVICES[0].name, '2': DEVICES[1].name },
}

let fetchMock: ReturnType<typeof vi.fn>

const respond = (body: unknown, ok = true) =>
  Promise.resolve({ ok, status: ok ? 200 : 422, json: () => Promise.resolve(body) })

const mountTracker = async (props: Record<string, unknown> = {}) => {
  fetchMock = vi.fn((url: string, init?: RequestInit) => {
    if (init?.method === 'POST') return respond({ count: 1, reading_ids: [] })
    if (init?.method === 'PUT') return respond({ id: 12 })
    if (url.includes('/chart-data')) return respond(CHART)
    if (url.includes('/fermentation/readings')) return respond(READINGS)
    if (url.includes('/devices')) return respond(DEVICES)
    return respond([])
  })
  specGlobals.fetch = fetchMock
  const wrapper = mount(FermentationTracker, {
    props: { batchId: 34, ...props },
    global: { stubs: { Icon: true } },
    attachTo: document.body,
  })
  await flushPromises()
  return wrapper
}

/** Mounted with the Readings view open. */
const mountReadings = async (props: Record<string, unknown> = {}) => {
  const wrapper = await mountTracker(props)
  await wrapper.get('[data-testid="view-readings"]').trigger('click')
  return wrapper
}

const lastOptions = () => chartSpy.mock.calls.at(-1)![1] as any
const lastElement = () => chartSpy.mock.calls.at(-1)![0]
const calls = (method: string) =>
  fetchMock.mock.calls.filter(([, init]) => init?.method === method)
const postTo = (part: string) =>
  calls('POST').find(([url]) => String(url).includes(part))

beforeEach(() => {
  chartSpy.mockClear()
  localStorage.clear()
})
afterEach(() => {
  document.body.innerHTML = ''
  localStorage.clear()
  vi.restoreAllMocks()
})

describe('chart toolbar', () => {
  it('gives each fermenter its own colour on the chart and the toolbar', async () => {
    const wrapper = await mountTracker()
    const color = (name: string) => colorOf(seriesNamed(lastOptions(), name))
    const a = color('Gravity · iSpindel 1 · FermZilla A')
    const b = color('Gravity · iSpindel 2 · FermZilla B')
    expect(a).not.toBe(b)
    // The same colour for a fermenter's temperature, told apart by dashes.
    expect(color('Temperature · iSpindel 1 · FermZilla A')).toBe(a)
    const swatch = wrapper.find('[data-testid="source-device-1"] span').attributes('style')
    expect(swatch).toContain('background-color')
    wrapper.unmount()
  })

  it('switches a metric off and remembers it for the batch', async () => {
    const wrapper = await mountTracker()
    await wrapper.find('[data-testid="toggle-temperature"]').trigger('click')
    expect(seriesNames(lastOptions()).some((name: string) => name.startsWith('Temperature'))).toBe(false)
    expect(
      JSON.parse(localStorage.getItem('hoppybrew.fermentationChart.34')!).hiddenMetrics
    ).toEqual(['temperature'])
    wrapper.unmount()

    chartSpy.mockClear()
    const again = await mountTracker()
    expect(seriesNames(lastOptions()).some((name: string) => name.startsWith('Temperature'))).toBe(false)
    again.unmount()
  })

  it('hides one fermenter', async () => {
    const wrapper = await mountTracker()
    await wrapper.find('[data-testid="source-device-1"]').trigger('click')
    const names = seriesNames(lastOptions())
    expect(names.some((n: string) => n.includes('FermZilla A'))).toBe(false)
    expect(names.some((n: string) => n.includes('FermZilla B'))).toBe(true)
    wrapper.unmount()
  })

  it('a preset sets the window, a drag zooms, and Reset zoom goes back', async () => {
    const wrapper = await mountTracker()
    const before = Date.now()
    await wrapper.find('[data-testid="range-24h"]').trigger('click')
    expect(windowOf(lastOptions()).min).toBeGreaterThanOrEqual(before - 24 * 3600e3 - 1000)
    // Laid out but hidden, so its appearing cannot re-wrap the toolbar.
    const reset = () => wrapper.get('[data-testid="reset-zoom"]')
    expect(reset().classes()).toContain('invisible')

    // A drag across the chart (lib/echarts.ts reports the span dragged over).
    lastOptions().handlers.select({ min: 1000, max: 2000 }, fakeChart())
    await flushPromises()
    expect(windowOf(lastOptions()).min).toBe(1000)
    expect(windowOf(lastOptions()).max).toBe(2000)
    expect(reset().classes()).not.toContain('invisible')

    await reset().trigger('click')
    expect(windowOf(lastOptions()).min).toBeGreaterThanOrEqual(before - 24 * 3600e3 - 1000)
    expect(reset().classes()).toContain('invisible')
    wrapper.unmount()
  })

  it('keeps a panned window through a redraw, and Reset zoom or a preset ends it', async () => {
    const wrapper = await mountTracker()
    await wrapper.find('[data-testid="range-7d"]').trigger('click')
    // Shift+drag (or the slider): the chart has moved; the page records it.
    lastOptions().handlers.datazoom({ min: 5000, max: 9000, start: 10, end: 20 }, fakeChart())
    await flushPromises()
    expect(wrapper.get('[data-testid="reset-zoom"]').classes()).not.toContain('invisible')
    // A redraw (a filter here) keeps the panned window rather than jumping back.
    chartSpy.mockClear()
    await wrapper.find('[data-testid="toggle-temperature"]').trigger('click')
    expect(windowOf(lastOptions()).min).toBe(5000)
    expect(windowOf(lastOptions()).max).toBe(9000)
    // A preset is a fresh start.
    await wrapper.find('[data-testid="range-24h"]').trigger('click')
    expect(windowOf(lastOptions()).max).toBeGreaterThan(9000)
    expect(wrapper.get('[data-testid="reset-zoom"]').classes()).toContain('invisible')

    // Under "All", scrolling back over all the data is just "All" again.
    await wrapper.find('[data-testid="range-all"]').trigger('click')
    lastOptions().handlers.datazoom({ min: 0, max: 10, start: 0, end: 100 }, fakeChart())
    await flushPromises()
    expect(wrapper.get('[data-testid="reset-zoom"]').classes()).toContain('invisible')
    wrapper.unmount()
  })

  it('"Since pitch" starts at the pitch time, and is off without one', async () => {
    const wrapper = await mountTracker()
    expect(wrapper.find('[data-testid="range-pitch"]').attributes('disabled')).toBeDefined()
    wrapper.unmount()

    chartSpy.mockClear()
    const planned = await mountTracker({
      plan: { started_at: '2026-12-07T17:45:00Z', target: [], steps: [] },
    })
    await planned.find('[data-testid="range-pitch"]').trigger('click')
    expect(windowOf(lastOptions()).min).toBe(Date.parse('2026-12-07T17:45:00Z'))
    planned.unmount()
  })
})

describe('the Readings view', () => {
  it('is one click from the chart, with a summary per fermenter', async () => {
    const wrapper = await mountTracker()
    // Not on the Trend view: no list of every reading under the chart.
    expect(wrapper.find('[data-testid="readings-table"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="excluded-readings-note"]').text()).toContain(
      'Hidden from the chart: 1 reading'
    )
    const link = wrapper.get('[data-testid="open-all-readings"]')
    expect(link.text()).toContain('All readings (5)')
    await link.trigger('click')

    const summary = wrapper.get('[data-testid="readings-summary"]').text()
    expect(summary).toContain('iSpindel 2 · FermZilla B')
    expect(summary).toContain('3 readings')
    expect(summary).toContain('1 hidden from the chart')
    expect(wrapper.findAll('[data-testid="readings-table"] tbody tr')).toHaveLength(5)
    wrapper.unmount()
  })

  it('flags each reading: lying flat, calibrated (with the device value), hidden', async () => {
    const wrapper = await mountReadings()
    expect(wrapper.find('tr[data-reading-id="13"]').text()).toContain('lying flat')
    const calibrated = wrapper.find('tr[data-reading-id="11"]')
    expect(calibrated.text()).toContain('calibrated')
    expect(calibrated.find('[data-testid="device-value"]').text()).toBe('device: 19.27 °P')
    expect(wrapper.find('tr[data-reading-id="15"] [data-testid="flag-excluded"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('filters by fermenter and sorts by time', async () => {
    const wrapper = await mountReadings()
    const ids = () =>
      wrapper.findAll('[data-testid="readings-table"] tbody tr').map((r: any) => r.attributes('data-reading-id'))
    // Newest first by default.
    expect(ids()).toEqual(['15', '14', '13', '12', '11'])
    await wrapper.find('[data-testid="sort-time"]').trigger('click')
    expect(ids()).toEqual(['11', '12', '13', '14', '15'])
    await wrapper.find('[data-testid="readings-source-filter"]').setValue('device-1')
    expect(ids()).toEqual(['11', '15'])
    await wrapper.find('[data-testid="readings-show-excluded"]').setValue(false)
    expect(ids()).toEqual(['11'])
    wrapper.unmount()
  })

  it('hides one reading from the chart, and puts a hidden one back', async () => {
    const wrapper = await mountReadings()
    await wrapper.find('tr[data-reading-id="12"] [data-testid="row-exclude"]').trigger('click')
    await flushPromises()
    expect(JSON.parse(postTo('/fermentation/readings/exclude')![1].body)).toEqual({
      reading_ids: [12],
      excluded: true,
    })
    fetchMock.mockClear()
    await wrapper.find('tr[data-reading-id="15"] [data-testid="row-exclude"]').trigger('click')
    await flushPromises()
    expect(JSON.parse(postTo('/fermentation/readings/exclude')![1].body)).toEqual({
      reading_ids: [15],
      excluded: false,
    })
    wrapper.unmount()
  })

  it('deletes ticked readings in bulk only after asking', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(false)
    const wrapper = await mountReadings()
    await wrapper.find('tr[data-reading-id="11"] input[type="checkbox"]').trigger('change')
    await wrapper.find('tr[data-reading-id="13"] input[type="checkbox"]').trigger('change')
    expect(wrapper.find('[data-testid="readings-bulk-bar"]').text()).toContain('2 selected')

    await wrapper.find('[data-testid="bulk-delete"]').trigger('click')
    await flushPromises()
    expect(postTo('/fermentation/readings/delete')).toBeUndefined()

    confirmSpy.mockReturnValue(true)
    await wrapper.find('[data-testid="bulk-delete"]').trigger('click')
    await flushPromises()
    expect(JSON.parse(postTo('/fermentation/readings/delete')![1].body).reading_ids.sort()).toEqual([11, 13])
    wrapper.unmount()
  })

  it('hides a time window for one fermenter', async () => {
    const wrapper = await mountReadings()
    await wrapper.find('[data-testid="readings-source-filter"]').setValue('device-2')
    await wrapper.find('[data-testid="readings-from"]').setValue('2026-12-06T09:30')
    await wrapper.find('[data-testid="readings-to"]').setValue('2026-12-06T10:30')
    await wrapper.find('[data-testid="readings-exclude-window"]').trigger('click')
    await flushPromises()
    const body = JSON.parse(postTo('/fermentation/readings/exclude')![1].body)
    expect(body.device_id).toBe(2)
    expect(body.excluded).toBe(true)
    expect(Date.parse(body.end) - Date.parse(body.start)).toBe(3600e3)
    wrapper.unmount()
  })
})

describe('a click on a chart point', () => {
  it('opens that reading, where it can be hidden or deleted', async () => {
    const wrapper = await mountTracker()
    lastOptions().handlers.click(readingClick(lastOptions(), 12), fakeChart())
    await flushPromises()
    expect(wrapper.text()).toContain('Edit Reading')
    expect(wrapper.find('[data-testid="reading-delete"]').exists()).toBe(true)
    await wrapper.find('[data-testid="reading-excluded"]').setValue(true)
    await wrapper.find('[data-testid="reading-save"]').trigger('click')
    await flushPromises()
    const put = calls('PUT')[0]
    expect(String(put[0])).toContain('/fermentation/readings/12')
    expect(JSON.parse(put[1].body).excluded).toBe(true)
    wrapper.unmount()
  })
})

describe('trend first', () => {
  it('opens on the chart, and remembers another view for the batch', async () => {
    const wrapper = await mountTracker()
    expect(wrapper.get('[data-testid="view-trend"]').attributes('aria-selected')).toBe('true')
    expect(wrapper.find('[data-testid="trend-view"]').exists()).toBe(true)
    expect(chartSpy).toHaveBeenCalledTimes(1)
    await wrapper.get('[data-testid="view-stats"]').trigger('click')
    expect(wrapper.find('[data-testid="trend-view"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="stats-view"]').exists()).toBe(true)
    expect(localStorage.getItem('hoppybrew.fermentationView.34')).toBe('stats')
    wrapper.unmount()

    chartSpy.mockClear()
    const again = await mountTracker()
    expect(again.find('[data-testid="stats-view"]').exists()).toBe(true)
    expect(chartSpy).not.toHaveBeenCalled()
    // Back to the chart: drawn again in its element.
    await again.get('[data-testid="view-trend"]').trigger('click')
    await flushPromises()
    expect(chartSpy).toHaveBeenCalledTimes(1)
    expect(lastElement()).toBeInstanceOf(HTMLElement)
    again.unmount()
  })

  it('ignores a remembered view it does not know', async () => {
    localStorage.setItem('hoppybrew.fermentationView.34', 'gantt')
    const wrapper = await mountTracker()
    expect(wrapper.find('[data-testid="trend-view"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('sums the plan up in one line: step, day, target, fermenters, next', async () => {
    const wrapper = await mountTracker({ plan: batch34Plan() })
    const strip = wrapper.get('[data-testid="status-strip"]')
    expect(strip.get('[data-testid="strip-step"]').text()).toContain('Primary')
    expect(strip.get('[data-testid="strip-day"]').text()).toContain('day 1 of 4')
    expect(strip.get('[data-testid="strip-target"]').text()).toContain('18 °C')
    // Both pressure units (owner, 12 Dec 2026), psi first by default.
    expect(strip.get('[data-testid="strip-target"]').text()).toContain('10 psi (0.69 bar)')
    expect(strip.get('[data-testid="strip-next"]').text()).toContain('Free rise / clean-up')
    expect(strip.get('[data-testid="strip-next"]').text()).toContain('in 4 days')
    // Each fermenter in its chart colour.
    const dot = strip.get('[data-testid="strip-source-device-2"] span').attributes('style')
    expect(dot).toContain('background-color')
    expect(strip.get('[data-testid="strip-source-device-2"]').text()).toContain('1.061')
    // No big plan or stat cards on the Trend view.
    expect(wrapper.find('[data-testid="fermentation-now"]').exists()).toBe(false)
    expect(wrapper.find('[data-stat="gravity"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it("opens the step's notes over the page on hover or tap, moving nothing", async () => {
    const wrapper = await mountTracker({ plan: batch34Plan() })
    expect(wrapper.find('[data-testid="strip-notes"]').exists()).toBe(false)
    // The chart's bands no longer drive the strip (their notes are in the
    // chart's tooltip): a band with events blocked the hover.
    const bands = lastOptions().series.find((s: any) => s.id === 'marks').markArea
    expect(bandsOf(lastOptions()).length).toBeGreaterThan(0)
    expect(bands.silent).toBe(true)

    const step = wrapper.get('[data-testid="strip-step"]')
    await step.trigger('mouseenter')
    const notes = wrapper.get('[data-testid="strip-notes"]')
    expect(notes.text()).toContain('Primary: Yeast eats most of the sugar.')
    // Absolutely placed, under the step name: out of the flow, so the cards
    // and the chart below stay where they are (owner, 7 Dec 2026).
    expect(notes.classes()).toEqual(expect.arrayContaining(['absolute', 'top-full', 'pointer-events-none']))
    expect(notes.element.parentElement!.classList.contains('relative')).toBe(true)
    await step.trigger('mouseleave')
    expect(wrapper.find('[data-testid="strip-notes"]').exists()).toBe(false)

    // A tap keeps it open (a phone has no hover); a second tap closes it.
    await step.trigger('click')
    expect(wrapper.get('[data-testid="strip-notes"]').text()).toContain('Yeast eats most of the sugar.')
    await step.trigger('click')
    expect(wrapper.find('[data-testid="strip-notes"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('keeps the plan and the pitch time in the Plan view', async () => {
    const wrapper = await mountTracker({ plan: batch34Plan(), startedAt: '2026-12-07T17:45:00Z' })
    await wrapper.get('[data-testid="view-plan"]').trigger('click')
    expect(wrapper.get('[data-testid="now-step"]').text()).toBe('Primary')
    expect(wrapper.findAll('[data-testid^="plan-step-"]')).toHaveLength(5)
    await wrapper.get('[data-testid="pitch-time"]').setValue('2026-12-08T07:10')
    await wrapper.get('[data-testid="pitch-time-save"]').trigger('click')
    const [value] = wrapper.emitted('update-pitch-time')![0] as [string]
    expect(new Date(value).getTime()).toBe(new Date('2026-12-08T07:10').getTime())
    wrapper.unmount()
  })

  it('without a plan, the strip says so and leads to the Plan view', async () => {
    const wrapper = await mountTracker()
    const step = wrapper.get('[data-testid="strip-step"]')
    expect(step.text()).toContain('No fermentation plan')
    await step.trigger('click')
    expect(wrapper.text()).toContain('No fermentation profile is linked')
    wrapper.unmount()
  })
})
