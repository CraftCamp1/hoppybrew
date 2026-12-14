/**
 * The time in the "Add reading" dialog is the brewer's own clock.
 *
 * The box is an `<input type="datetime-local">`, which shows and returns local
 * wall-clock time. It was pre-filled from `toISOString()`, i.e. the UTC clock:
 * in Berlin "now" read an hour early, and saving sent that wrong hour back
 * as if it were local, so the reading landed an hour before it was taken.
 * Editing had the same mix-up, so re-saving any reading moved it back an hour.
 *
 * The whole file runs in Europe/Berlin. In UTC the two clocks agree and
 * every assertion here would pass against the broken code, so the first test
 * checks that the zone really took effect rather than passing vacuously.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import { fakeChart, readingClick } from '../composables/chartOptionReaders'
import { specGlobals } from '../utils/specGlobals'

const ORIGINAL_TZ = process.env.TZ
process.env.TZ = 'Europe/Berlin'

const { chartSpy } = vi.hoisted(() => ({
  chartSpy: vi.fn((_el: HTMLElement, _options: any) => ({ destroy: vi.fn(), setOption: vi.fn() })),
}))
vi.mock('@/lib/echarts', () => ({ drawChart: chartSpy }))
// The dialog renders in place (no portal), so the form can be read and filled.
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
]

/** A device reading, with the seconds a device really sends. */
const READING = {
  id: 11,
  source: 'device',
  device_id: 1,
  timestamp: '2026-12-06T09:00:42Z',
  gravity: 1.06,
  temperature: 19.0,
  ph: null as number | null,
  excluded: false,
}

const CHART = {
  timestamps: [READING.timestamp],
  gravity: [1.06],
  temperature: [19.0],
  ph: [null] as (number | null)[],
  abv: [0],
  attenuation: [0],
  device_id: [1],
  reading_id: [11],
  devices: { '1': DEVICES[0].name },
}

let fetchMock: ReturnType<typeof vi.fn>

const respond = (body: unknown) =>
  Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) })

const mountTracker = async () => {
  fetchMock = vi.fn((url: string, init?: RequestInit) => {
    if (init?.method === 'POST' || init?.method === 'PUT') return respond({ id: 99 })
    if (url.includes('/chart-data')) return respond(CHART)
    if (url.includes('/fermentation/readings')) return respond([READING])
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

const timeBox = (wrapper: any) =>
  wrapper.get('input[type="datetime-local"]').element as HTMLInputElement
const sent = (method: string) =>
  fetchMock.mock.calls
    .filter(([, init]) => init?.method === method)
    .map(([, init]) => JSON.parse(init.body))
const lastOptions = () => chartSpy.mock.calls.at(-1)![1] as any

describe('the reading dialog keeps local time', () => {
  beforeEach(() => {
    // Only the clock is faked; the component's promises still resolve.
    vi.useFakeTimers({ toFake: ['Date'] })
    // 19:45:30 UTC on 7 December is 20:45 in Berlin (CET, UTC+1).
    vi.setSystemTime(new Date('2026-12-07T19:45:30Z'))
    chartSpy.mockClear()
    localStorage.clear()
  })
  afterEach(() => {
    document.body.innerHTML = ''
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('runs in a zone where local time and UTC differ', () => {
    expect(new Date('2026-12-07T19:45:30Z').getHours()).toBe(20)
  })

  it('pre-fills the current local time, and saves that instant', async () => {
    const wrapper = await mountTracker()
    await wrapper.get('[data-testid="add-reading"]').trigger('click')
    await flushPromises()

    expect(timeBox(wrapper).value).toBe('2026-12-07T20:45')

    await wrapper.find('select#reading-fermenter').setValue('1')
    await wrapper.find('[data-testid="reading-save"]').trigger('click')
    await flushPromises()

    // 20:45 local is 19:45 UTC: the minute the brewer saw, as an instant.
    expect(sent('POST')[0].timestamp).toBe('2026-12-07T19:45:00.000Z')
    wrapper.unmount()
  })

  it('means now when the dialog opens, not when the page loaded', async () => {
    const wrapper = await mountTracker()
    // The page stays open; the brewer comes back two hours later.
    vi.setSystemTime(new Date('2026-12-07T21:50:00Z'))
    await wrapper.get('[data-testid="add-reading"]').trigger('click')
    await flushPromises()

    expect(timeBox(wrapper).value).toBe('2026-12-07T22:50')
    wrapper.unmount()
  })

  it('shows an existing reading at its local time and does not move it on save', async () => {
    const wrapper = await mountTracker()
    lastOptions().handlers.click(readingClick(lastOptions(), 11), fakeChart())
    await flushPromises()

    // 09:00:42 UTC is 10:00 in Berlin.
    expect(timeBox(wrapper).value).toBe('2026-12-06T10:00')

    await wrapper.find('[data-testid="reading-save"]').trigger('click')
    await flushPromises()

    // Untouched time box: the reading keeps its own instant, seconds included.
    expect(sent('PUT')[0].timestamp).toBe('2026-12-06T09:00:42.000Z')
    wrapper.unmount()
  })

  it('saves a corrected time as the local time that was typed', async () => {
    const wrapper = await mountTracker()
    lastOptions().handlers.click(readingClick(lastOptions(), 11), fakeChart())
    await flushPromises()

    await wrapper.get('input[type="datetime-local"]').setValue('2026-12-06T10:30')
    await wrapper.find('[data-testid="reading-save"]').trigger('click')
    await flushPromises()

    expect(sent('PUT')[0].timestamp).toBe('2026-12-06T09:30:00.000Z')
    wrapper.unmount()
  })

  it('leaves the process zone as it found it', () => {
    if (ORIGINAL_TZ === undefined) delete process.env.TZ
    else process.env.TZ = ORIGINAL_TZ
    expect(process.env.TZ).toBe(ORIGINAL_TZ)
  })
})
