/**
 * The fermentation tracker with two fermenters (batch 34, 2026-12-06).
 *
 * - One combined chart, one series per metric and fermenter (the chart library is
 *   mocked; the options handed to it are what is checked).
 * - Stat cards show the latest value per fermenter.
 * - A reading the iSpindel sent lying flat stays in the history; its gravity
 *   is neither charted nor "latest", its temperature is (chart-data, as the
 *   backend returns it, already blanks the gravity and lists it as flat).
 * - A hand reading has to say which fermenter it came from.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import { axisTitles, colorOf, dataSeries, seriesNamed, seriesNames } from '../composables/chartOptionReaders'
import { specGlobals } from '../utils/specGlobals'

const { chartSpy } = vi.hoisted(() => ({
  chartSpy: vi.fn((_el: HTMLElement, _options: any) => ({ destroy: vi.fn(), setOption: vi.fn() })),
}))
vi.mock('@/lib/echarts', () => ({ drawChart: chartSpy }))
// The dialog renders in place (no portal, no radix context), so the form can be
// read and filled like the rest of the page.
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
  { id: 11, source: 'device', device_id: 1, timestamp: '2026-12-06T09:00:00Z', gravity: 1.06, temperature: 19.0, ph: null as number | null },
  { id: 12, source: 'device', device_id: 2, timestamp: '2026-12-06T09:05:00Z', gravity: 1.061, temperature: 19.4, ph: null },
  // Lying flat on the bench: kept, gravity not charted.
  { id: 13, source: 'device', device_id: 2, timestamp: '2026-12-06T10:00:00Z', gravity: 1.142, temperature: 21.0, ph: null },
  { id: 14, source: 'manual', device_id: 2, timestamp: '2026-12-06T11:00:00Z', gravity: null, temperature: null, ph: 4.4 },
]

const TWO_FERMENTERS = {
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
  devices: { '1': DEVICES[0].name, '2': DEVICES[1].name },
}

// Batch 34's first evening: both iSpindels charging on the table.
const ONLY_FLAT = {
  timestamps: ['2026-12-06T18:01:12Z', '2026-12-06T18:03:35Z', '2026-12-06T18:15:42Z'],
  gravity: [null, null, null] as (number | null)[],
  temperature: [21.875, 21.375, 21.625],
  ph: [null, null, null] as (number | null)[],
  abv: [null, null, null] as (number | null)[],
  attenuation: [null, null, null] as (number | null)[],
  device_id: [2, 1, 2],
  reading_id: [3, 4, 5],
  flat_reading_id: [3, 4, 5],
  devices: { '1': DEVICES[0].name, '2': DEVICES[1].name },
}

const ONE_DEVICE = {
  timestamps: ['2026-12-06T09:00:00Z', '2026-12-06T10:00:00Z'],
  gravity: [1.06, 1.055],
  temperature: [19.0, 19.2],
  ph: [null, null] as (number | null)[],
  abv: [0, 0.66],
  attenuation: [0, 8],
  device_id: [1, 1],
  reading_id: [11, 12],
  devices: { '1': DEVICES[0].name },
}

let fetchMock: ReturnType<typeof vi.fn>

const respond = (body: unknown, ok = true) =>
  Promise.resolve({ ok, status: ok ? 200 : 422, json: () => Promise.resolve(body) })

const mountTracker = async ({
  chartData = TWO_FERMENTERS as any,
  readings = READINGS as any[],
  devices = DEVICES as any[],
} = {}) => {
  fetchMock = vi.fn((url: string, init?: RequestInit) => {
    if (init?.method === 'POST') return respond({ id: 99 })
    if (url.includes('/chart-data')) return respond(chartData)
    if (url.includes('/fermentation/readings')) return respond(readings)
    if (url.includes('/devices')) return respond(devices)
    return respond([])
  })
  specGlobals.fetch = fetchMock
  const wrapper = mount(FermentationTracker, {
    props: { batchId: 34 },
    global: {
      stubs: { Icon: true },
    },
    attachTo: document.body,
  })
  await flushPromises()
  return wrapper
}

const lastOptions = () => chartSpy.mock.calls.at(-1)![1] as any
const lastElement = () => chartSpy.mock.calls.at(-1)![0]

describe('FermentationTracker with two fermenters', () => {
  beforeEach(() => {
    chartSpy.mockClear()
    // The chosen view and chart filters are remembered per batch.
    localStorage.clear()
  })
  afterEach(() => {
    document.body.innerHTML = ''
    vi.restoreAllMocks()
  })

  it('draws one combined chart with a series per metric and fermenter', async () => {
    const wrapper = await mountTracker()
    expect(chartSpy).toHaveBeenCalledTimes(1)
    const options = lastOptions()
    expect(lastElement()).toBeInstanceOf(HTMLElement)
    expect(seriesNames(options)).toEqual([
      'Gravity · iSpindel 1 · FermZilla A',
      'Gravity · iSpindel 2 · FermZilla B',
      'Temperature · iSpindel 1 · FermZilla A',
      'Temperature · iSpindel 2 · FermZilla B',
      'pH · iSpindel 2 · FermZilla B',
    ])
    expect(axisTitles(options)).toEqual([
      'Gravity (SG)',
      'Temperature (°C)',
      'pH',
    ])
    // ABV and attenuation are in the cards, not on the chart.
    expect(dataSeries(options).some((s: any) => /ABV|Attenuation/.test(s.name))).toBe(false)
    // The flat 1.142 is nowhere on the chart.
    const gravities = dataSeries(options)
      .filter((s: any) => s.name.startsWith('Gravity'))
      .flatMap((s: any) => s.data.map((p: number[]) => p[1]))
    expect(gravities).not.toContain(1.142)
    // FermZilla A and B are two colours, not two shades of amber.
    const color = (name: string) => colorOf(seriesNamed(options, name))
    expect(color('Gravity · iSpindel 1 · FermZilla A')).not.toBe(
      color('Gravity · iSpindel 2 · FermZilla B')
    )
    wrapper.unmount()
  })

  it('shows the latest values per fermenter, never the flat reading', async () => {
    const wrapper = await mountTracker()
    // In the status strip above the chart, one entry per fermenter...
    const a = wrapper.get('[data-testid="strip-source-device-1"]').text()
    const b = wrapper.get('[data-testid="strip-source-device-2"]').text()
    expect(a).toContain('iSpindel 1 · FermZilla A')
    expect(a).toContain('1.060')
    expect(b).toContain('iSpindel 2 · FermZilla B')
    expect(b).toContain('1.061')
    expect(wrapper.find('[data-testid="flat-readings-note"]').text()).toContain(
      'Gravity left out for 1 reading'
    )
    // ...and in the Stats view, a card per fermenter.
    await wrapper.get('[data-testid="view-stats"]').trigger('click')
    const gravity = wrapper.findAll('[data-stat="gravity"]')
    expect(gravity).toHaveLength(2)
    expect(wrapper.get('[data-testid="stats-device-1"]').text()).toContain('iSpindel 1 · FermZilla A')
    expect(gravity[0].text()).toContain('1.060')
    expect(gravity[1].text()).toContain('1.061')
    expect(wrapper.findAll('[data-stat="ph"]')[1].text()).toContain('4.4')
    // Still listed in Readings, flagged as lying flat.
    await wrapper.get('[data-testid="view-readings"]').trigger('click')
    const row = wrapper.find('tr[data-reading-id="13"]')
    expect(row.text()).toContain('1.142')
    expect(row.text()).toContain('lying flat')
    wrapper.unmount()
  })

  it('charts the temperatures of flat readings and says why gravity is missing', async () => {
    const flatReadings = [
      { id: 3, source: 'device', device_id: 2, timestamp: '2026-12-06T18:01:12Z', gravity: 1.1447, temperature: 21.875, ph: null as number | null },
      { id: 4, source: 'device', device_id: 1, timestamp: '2026-12-06T18:03:35Z', gravity: 1.1445, temperature: 21.375, ph: null },
      { id: 5, source: 'device', device_id: 2, timestamp: '2026-12-06T18:15:42Z', gravity: 1.1454, temperature: 21.625, ph: null },
    ]
    const wrapper = await mountTracker({ chartData: ONLY_FLAT, readings: flatReadings })
    expect(seriesNames(lastOptions())).toEqual([
      'Temperature · iSpindel 1 · FermZilla A',
      'Temperature · iSpindel 2 · FermZilla B',
    ])
    expect(wrapper.find('[data-testid="flat-readings-note"]').text()).toContain(
      'Gravity left out for 3 readings'
    )
    wrapper.unmount()
  })

  it('a single device gets one line per metric and one value per card', async () => {
    const wrapper = await mountTracker({ chartData: ONE_DEVICE, devices: [DEVICES[0]] })
    expect(seriesNames(lastOptions())).toEqual(['Gravity', 'Temperature'])
    expect(wrapper.findAll('[data-testid^="strip-source-"]')).toHaveLength(1)
    await wrapper.get('[data-testid="view-stats"]').trigger('click')
    const gravity = wrapper.findAll('[data-stat="gravity"]')
    expect(gravity).toHaveLength(1)
    expect(gravity[0].find('dd').text()).toBe('1.055')
    wrapper.unmount()
  })
})

describe('Add Reading asks which fermenter', () => {
  beforeEach(() => {
    chartSpy.mockClear()
    // The chosen view and chart filters are remembered per batch.
    localStorage.clear()
  })
  afterEach(() => {
    document.body.innerHTML = ''
    vi.restoreAllMocks()
  })

  const openDialog = async (wrapper: any) => {
    await wrapper.get('[data-testid="add-reading"]').trigger('click')
    await flushPromises()
  }
  const posts = () => fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST')
  const save = (wrapper: any) =>
    wrapper.findAll('button').find((b: any) => b.text() === 'Save').trigger('click')

  it('lists the feeding devices and refuses to save without a choice', async () => {
    const alertSpy = vi.spyOn(window, 'alert').mockImplementation(() => {})
    const wrapper = await mountTracker()
    await openDialog(wrapper)
    const select = wrapper.find('select#reading-fermenter')
    expect(select.exists()).toBe(true)
    expect(select.attributes('required')).toBeDefined()
    expect(select.findAll('option:not([disabled])').map((o: any) => o.text())).toEqual([
      'iSpindel 1 · FermZilla A',
      'iSpindel 2 · FermZilla B',
    ])
    await save(wrapper)
    await flushPromises()
    expect(alertSpy).toHaveBeenCalledWith('Choose the fermenter this reading was taken from.')
    expect(posts()).toHaveLength(0)
    wrapper.unmount()
  })

  it('sends the chosen fermenter as the reading device_id', async () => {
    const wrapper = await mountTracker()
    await openDialog(wrapper)
    await wrapper.find('select#reading-fermenter').setValue('2')
    await save(wrapper)
    await flushPromises()
    expect(posts()).toHaveLength(1)
    const body = JSON.parse(posts()[0][1].body)
    expect(body.device_id).toBe(2)
    expect(body.source).toBeUndefined()
    wrapper.unmount()
  })

  it('has no fermenter select when no device feeds the batch', async () => {
    const wrapper = await mountTracker({ devices: [] })
    await openDialog(wrapper)
    expect(wrapper.find('select#reading-fermenter').exists()).toBe(false)
    await save(wrapper)
    await flushPromises()
    expect(posts()).toHaveLength(1)
    expect(JSON.parse(posts()[0][1].body).device_id).toBeUndefined()
    wrapper.unmount()
  })
})
