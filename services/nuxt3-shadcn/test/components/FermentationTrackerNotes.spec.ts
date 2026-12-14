/**
 * Timeline notes on the fermentation page (0076, batch 34, 7 Dec 2026).
 *
 * - The notes come from GET /batches/{id}/annotations and are drawn on the
 *   chart: a marker per note, in its fermenter's colour.
 * - "Notes" is one of the chart toggles, remembered per batch like the rest.
 * - A click on the chart offers "Add note here", with the time and the
 *   fermenter under the pointer filled in.
 * - The Notes view lists them; the readings table can hide readings and add a
 *   note in one go.
 *
 * The chart library is mocked; the options handed to it are what is checked.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import { fakeChart, linesOf, plotClick } from '../composables/chartOptionReaders'
import { SOURCE_COLORS } from '@/composables/useFermentationSeries'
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
  { id: 11, source: 'device', device_id: 1, timestamp: '2026-12-07T17:00:00Z', gravity: 1.06, temperature: 19.0, ph: null as number | null, excluded: false },
  { id: 12, source: 'device', device_id: 2, timestamp: '2026-12-07T17:05:00Z', gravity: 1.061, temperature: 19.4, ph: null, excluded: false },
  { id: 13, source: 'device', device_id: 1, timestamp: '2026-12-07T20:00:00Z', gravity: 1.058, temperature: 19.8, ph: null, excluded: false },
  { id: 14, source: 'device', device_id: 2, timestamp: '2026-12-07T20:05:00Z', gravity: 1.059, temperature: 18.9, ph: null, excluded: false },
]

const CHART = {
  timestamps: READINGS.map((r) => r.timestamp),
  gravity: READINGS.map((r) => r.gravity),
  temperature: READINGS.map((r) => r.temperature),
  ph: [null, null, null, null] as (number | null)[],
  abv: [0, 0, 0, 0],
  attenuation: [0, 0, 0, 0],
  device_id: READINGS.map((r) => r.device_id),
  reading_id: READINGS.map((r) => r.id),
  devices: { '1': DEVICES[0].name, '2': DEVICES[1].name },
}

const NOTES = [
  { id: 1, batch_id: 34, starts_at: '2026-12-07T17:45:00Z', ends_at: null as string | null, device_id: null as number | null, device_name: null as string | null, kind: 'auto', title: 'Pitched', body: null as string | null, source: 'system', system_key: 'pitch' },
  { id: 2, batch_id: 34, starts_at: '2026-12-07T18:45:00Z', ends_at: null, device_id: 1, device_name: DEVICES[0].name, kind: 'setup', title: 'Heat belt on', body: 'A at 17.4 °C', source: 'user', system_key: null },
]

let fetchMock: ReturnType<typeof vi.fn>

const respond = (body: unknown, ok = true, status = ok ? 200 : 422) =>
  Promise.resolve({ ok, status, json: () => Promise.resolve(body) })

const mountTracker = async () => {
  fetchMock = vi.fn((url: string, init?: RequestInit) => {
    if (url.includes('/readings/exclude')) return respond({ count: 2, reading_ids: [11, 13], annotation_ids: [3] })
    if (url.includes('/annotations') && init?.method === 'POST')
      return respond({ ...JSON.parse(String(init.body)), id: 9, batch_id: 34, source: 'user' }, true, 201)
    if (url.includes('/annotations')) return respond(NOTES)
    if (url.includes('/chart-data')) return respond(CHART)
    if (url.includes('/fermentation/readings')) return respond(READINGS)
    if (url.includes('/devices')) return respond(DEVICES)
    return respond([])
  })
  specGlobals.fetch = fetchMock
  const wrapper = mount(FermentationTracker, {
    props: { batchId: 34 },
    global: { stubs: { Icon: true } },
    attachTo: document.body,
  })
  await flushPromises()
  return wrapper
}

const lastOptions = () => chartSpy.mock.calls.at(-1)![1] as any
const notesSeries = () => lastOptions().series.find((s: any) => s.id === 'notes')
const lineIds = () => linesOf(lastOptions()).map((l: any) => String(l.id))
const postsTo = (part: string) =>
  fetchMock.mock.calls.filter(([url, init]) => init?.method === 'POST' && String(url).includes(part))

beforeEach(() => {
  chartSpy.mockClear()
  localStorage.clear()
})
afterEach(() => {
  document.body.innerHTML = ''
  localStorage.clear()
  vi.restoreAllMocks()
})

describe('notes on the chart', () => {
  it('draws a marker per note, in the fermenter colour or neutral', async () => {
    const wrapper = await mountTracker()
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith('/batches/34/annotations'))).toBe(true)
    const markers = notesSeries().data
    expect(markers.map((m: any) => m.title)).toEqual(['Pitched', 'Heat belt on'])
    expect(markers[1].color).toBe(SOURCE_COLORS.light.devices[0])
    expect(markers[0].color).not.toBe(markers[1].color)
    expect(lineIds()).toContain('note-2')
    wrapper.unmount()
  })

  it('switches the notes off with the Notes toggle, and remembers it', async () => {
    const wrapper = await mountTracker()
    await wrapper.get('[data-testid="toggle-notes"]').trigger('click')
    expect(notesSeries()).toBeUndefined()
    expect(lineIds().some((id) => id.startsWith('note-'))).toBe(false)
    expect(JSON.parse(localStorage.getItem('hoppybrew.fermentationChart.34')!).hiddenMetrics).toEqual(['notes'])
    wrapper.unmount()

    chartSpy.mockClear()
    const again = await mountTracker()
    expect(notesSeries()).toBeUndefined()
    again.unmount()
  })

  it('a click on the chart offers "Add note here" with the time and fermenter filled in', async () => {
    const wrapper = await mountTracker()
    const clicked = Date.parse('2026-12-07T19:45:00Z')
    lastOptions().handlers.click(
      plotClick({ time: clicked, chartX: 200, chartY: 120, nearestSeriesId: 'temperature:device-1' }),
      fakeChart()
    )
    await flushPromises()
    const offer = wrapper.get('[data-testid="chart-add-note"]')
    expect(offer.text()).toContain('FermZilla A')

    await wrapper.get('[data-testid="chart-add-note-button"]').trigger('click')
    await flushPromises()
    expect((wrapper.get('[data-testid="note-fermenter"]').element as HTMLSelectElement).value).toBe('1')
    const start = (wrapper.get('[data-testid="note-start"]').element as HTMLInputElement).value
    expect(new Date(start).getTime()).toBe(clicked)

    await wrapper.get('[data-testid="note-title"]').setValue('Heat belt on')
    await wrapper.get('[data-testid="note-kind"]').setValue('setup')
    await wrapper.get('[data-testid="note-form"]').trigger('submit')
    await flushPromises()

    const [[url, init]] = postsTo('/annotations')
    expect(String(url)).toContain('/batches/34/annotations')
    expect(JSON.parse(String(init.body))).toMatchObject({
      title: 'Heat belt on',
      kind: 'setup',
      device_id: 1,
      starts_at: new Date(clicked).toISOString(),
      ends_at: null,
    })
    wrapper.unmount()
  })

  it('a note without a title is not sent', async () => {
    const wrapper = await mountTracker()
    lastOptions().handlers.click(plotClick({ time: Date.now(), chartX: 1, chartY: 1 }), fakeChart())
    await flushPromises()
    await wrapper.get('[data-testid="chart-add-note-button"]').trigger('click')
    await wrapper.get('[data-testid="note-form"]').trigger('submit')
    await flushPromises()
    expect(postsTo('/annotations')).toHaveLength(0)
    expect(wrapper.get('[data-testid="note-error"]').text()).toContain('title')
    wrapper.unmount()
  })
})

describe('the Notes view', () => {
  it('lists the notes', async () => {
    const wrapper = await mountTracker()
    await wrapper.get('[data-testid="view-notes"]').trigger('click')
    expect(wrapper.get('[data-testid="notes-list"]').text()).toContain('Heat belt on')
    expect(wrapper.get('[data-testid="notes-list"]').text()).toContain('Pitched')
    wrapper.unmount()
  })
})

describe('hide readings and add a note', () => {
  it('sends the window, the fermenter and the note in one request', async () => {
    const wrapper = await mountTracker()
    await wrapper.get('[data-testid="view-readings"]').trigger('click')
    await wrapper.get('[data-testid="readings-source-filter"]').setValue('device-1')
    await wrapper.get('[data-testid="readings-from"]').setValue('2026-12-07T18:00')
    await wrapper.get('[data-testid="readings-to"]').setValue('2026-12-07T18:40')
    await wrapper.get('[data-testid="readings-exclude-window-note"]').trigger('click')
    await flushPromises()

    expect(wrapper.find('[data-testid="note-hide-hint"]').exists()).toBe(true)
    await wrapper.get('[data-testid="note-title"]').setValue('iSpindel lifted out')
    await wrapper.get('[data-testid="note-body"]').setValue('Checked the krausen')
    await wrapper.get('[data-testid="note-form"]').trigger('submit')
    await flushPromises()

    const [[, init]] = postsTo('/readings/exclude')
    expect(JSON.parse(String(init.body))).toMatchObject({
      start: new Date('2026-12-07T18:00').toISOString(),
      end: new Date('2026-12-07T18:40').toISOString(),
      device_id: 1,
      excluded: true,
      note_title: 'iSpindel lifted out',
      note_body: 'Checked the krausen',
      note_kind: 'action',
    })
    // A plain note is not also created.
    expect(postsTo('/annotations')).toHaveLength(0)
    wrapper.unmount()
  })
})
