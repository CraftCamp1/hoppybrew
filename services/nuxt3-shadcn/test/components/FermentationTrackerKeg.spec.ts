/**
 * The tracker on the conditioning and packaged pages (`phase="conditioning"`).
 *
 * - The chart is the whole batch's, with a band where conditioning started
 *   and a line where it was packaged.
 * - No view switch: the readings are listed under the chart, from
 *   conditioning's start.
 * - The reading dialog is worded for kegs and never asks for a fermenter, so
 *   a temperature and a regulator pressure can be saved on their own.
 * - A hydrometer still assigned to the batch is pointed out, with where to
 *   unassign it.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import { bandsOf, linesOf } from '../composables/chartOptionReaders'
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

const DEVICE = { id: 1, name: 'iSpindel A', device_type: 'ispindel', last_seen_at: null as string | null }

const READINGS = [
  { id: 11, source: 'device', device_id: 1, timestamp: '2026-12-10T09:00:00Z', gravity: 1.02, temperature: 19.0, ph: null as number | null, pressure_bar: null as number | null },
  { id: 12, source: 'device', device_id: 1, timestamp: '2026-12-12T09:00:00Z', gravity: 1.012, temperature: 18.5, ph: null, pressure_bar: null },
  { id: 13, source: 'manual', device_id: null, timestamp: '2026-12-15T08:00:00Z', gravity: null, temperature: 3.1, ph: null, pressure_bar: 0.75 },
]

const CHART = {
  timestamps: READINGS.map((r) => r.timestamp),
  gravity: [1.02, 1.012, null],
  temperature: [19.0, 18.5, 3.1],
  ph: [null, null, null],
  pressure_bar: [null, null, 0.75],
  abv: [5.2, 6.3, null],
  attenuation: [66, 80, null],
  device_id: [1, 1, null],
  reading_id: [11, 12, 13],
  devices: { '1': DEVICE.name },
}

let fetchMock: ReturnType<typeof vi.fn>
const respond = (body: unknown, ok = true) =>
  Promise.resolve({ ok, status: ok ? 200 : 422, json: () => Promise.resolve(body) })

const mountKeg = async ({ devices = [DEVICE] as any[], props = {} as Record<string, unknown> } = {}) => {
  fetchMock = vi.fn((url: string, init?: RequestInit) => {
    if (init?.method === 'POST') return respond({ id: 99 })
    if (url.includes('/chart-data')) return respond(CHART)
    if (url.includes('/fermentation/readings')) return respond(READINGS)
    if (url.includes('/devices')) return respond(devices)
    return respond([])
  })
  specGlobals.fetch = fetchMock
  const wrapper = mount(FermentationTracker, {
    props: {
      batchId: 41,
      phase: 'conditioning',
      conditioningStart: '2026-12-14',
      packagedOn: '2026-12-16',
      ...props,
    },
    global: { stubs: { Icon: true, NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } },
    attachTo: document.body,
  })
  await flushPromises()
  return wrapper
}

const lastOptions = () => chartSpy.mock.calls.at(-1)![1] as any
const posts = () => fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST')

describe('FermentationTracker on the conditioning page', () => {
  beforeEach(() => {
    chartSpy.mockClear()
    localStorage.clear()
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-12-21T12:00:00'))
  })
  afterEach(() => {
    vi.useRealTimers()
    document.body.innerHTML = ''
    vi.restoreAllMocks()
  })

  it('marks where conditioning started and where it was packaged', async () => {
    const wrapper = await mountKeg()
    const bands = bandsOf(lastOptions())
    const band = bands.find((b: any) => b.id === 'phase-conditioning')
    expect(band).toBeDefined()
    expect(band.name).toBe('Conditioning')
    expect(band.xAxis).toBe(new Date('2026-12-14T00:00:00').getTime())
    const line = linesOf(lastOptions()).find((l: any) => l.id === 'phase-packaged')
    expect(line?.xAxis).toBe(new Date('2026-12-16T00:00:00').getTime())
    wrapper.unmount()
  })

  it('keeps the band when the notes are switched off', async () => {
    const wrapper = await mountKeg()
    await wrapper.get('[data-testid="toggle-notes"]').trigger('click')
    await flushPromises()
    expect(bandsOf(lastOptions()).some((b: any) => b.id === 'phase-conditioning')).toBe(true)
    wrapper.unmount()
  })

  it('draws the pressure reading', async () => {
    const wrapper = await mountKeg()
    const ids = lastOptions().series.map((s: any) => String(s.id))
    expect(ids.some((id: string) => id.startsWith('pressure'))).toBe(true)
    wrapper.unmount()
  })

  it('has no view switch and lists the readings since conditioning started', async () => {
    const wrapper = await mountKeg()
    expect(wrapper.find('[data-testid="view-switch"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="trend-view"]').exists()).toBe(true)
    const list = wrapper.get('[data-testid="keg-readings"]')
    const rows = list.findAll('[data-testid="readings-table"] tbody tr')
    expect(rows).toHaveLength(1)
    expect(list.text()).toContain('Readings since conditioning started')
    wrapper.unmount()
  })

  it('ignores a view remembered on the fermentation page', async () => {
    localStorage.setItem('hoppybrew.fermentationView.41', 'plan')
    const wrapper = await mountKeg()
    expect(wrapper.find('[data-testid="trend-view"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('words the dialog for kegs and saves a reading without a fermenter or gravity', async () => {
    const wrapper = await mountKeg()
    await wrapper.get('[data-testid="add-reading"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="reading-dialog-description"]').text()).toBe(
      'Temperature from your controller, pressure from the regulator; gravity is optional.'
    )
    // A device is still assigned, and still the dialog does not ask.
    expect(wrapper.find('select#reading-fermenter').exists()).toBe(false)

    const temp = wrapper.findAll('input[type="number"]').find((i) => i.attributes('placeholder') === '20.5')!
    await temp.setValue('3.2')
    await wrapper.findAll('button').find((b) => b.text() === 'Save')!.trigger('click')
    await flushPromises()

    expect(posts()).toHaveLength(1)
    const body = JSON.parse(posts()[0][1].body)
    expect(body.temperature).toBe(3.2)
    expect(body.gravity).toBeNull()
    expect(body.device_id).toBeUndefined()
    wrapper.unmount()
  })

  it('points out a hydrometer still assigned, with where to unassign it', async () => {
    const wrapper = await mountKeg()
    const hint = wrapper.get('[data-testid="devices-still-assigned"]')
    expect(hint.text()).toContain('iSpindel A')
    expect(hint.find('a').attributes('href')).toBe('/settings#devices')
    wrapper.unmount()
  })

  it('says nothing about devices once none is assigned', async () => {
    const wrapper = await mountKeg({ devices: [] })
    expect(wrapper.find('[data-testid="devices-still-assigned"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('draws no band without a conditioning date, and lists every reading', async () => {
    const wrapper = await mountKeg({ props: { conditioningStart: null, packagedOn: null } })
    expect(bandsOf(lastOptions()).some((b: any) => b.id === 'phase-conditioning')).toBe(false)
    expect(wrapper.findAll('[data-testid="keg-readings"] [data-testid="readings-table"] tbody tr')).toHaveLength(3)
    wrapper.unmount()
  })
})
