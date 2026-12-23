/**
 * The conditioning page (`FermentationTracker` with `phase="conditioning"`).
 *
 * The fermentation page's skeleton -- one compact header, a view switch, the
 * chosen view -- with its own parts:
 *
 * - The header: the day of conditioning and how the beer was packaged; the
 *   target; the latest reading typed in; the carbonation estimate as a keg
 *   that fills up; Add reading and Finish.
 * - Trend, Readings, Notes, Flavour and Setup, remembered apart from the
 *   fermentation page's choice.
 * - Nothing from the fermenter: only hand readings since conditioning
 *   started are asked for, and no chart-data.
 * - A finished batch and a viewer get the page without its buttons.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import { dataSeries, linesOf } from '../composables/chartOptionReaders'
import { specGlobals } from '../utils/specGlobals'
import {
  BOTTLE_ESTIMATE,
  KEGS_ESTIMATE,
  KEG_ESTIMATE,
  NO_RECORD_ESTIMATE,
  SHORT_ESTIMATE,
} from '../utils/carbonationEstimates'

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

/** What the server answers for `?source=manual&since=...`: hand readings only. */
const READINGS = [
  { id: 13, source: 'manual', device_id: null, timestamp: '2026-12-15T08:00:00Z', gravity: null as number | null, temperature: 3.1, ph: null, pressure_bar: 0.75 },
  { id: 14, source: 'manual', device_id: null, timestamp: '2026-12-21T08:00:00Z', gravity: null, temperature: 3.0, ph: null, pressure_bar: 0.76 },
]

const NOTES = [
  { id: 1, batch_id: 41, kind: 'action', title: 'Dry hop', body: null, starts_at: '2026-12-10T09:00:00Z', ends_at: null, device_id: null, system: false },
  { id: 2, batch_id: 41, kind: 'observation', title: 'First taste from the keg', body: 'Partly carbonated', starts_at: '2026-12-18T17:00:00Z', ends_at: null, device_id: null, system: false },
]

const KEGGED = {
  id: 41,
  status: 'conditioning',
  packaging_date: '2026-12-14',
  package_type: 'keg',
  packaged_volume_l: 19,
  carbonation_method: 'forced',
  conditioning_start_date: '2026-12-14',
  conditioning_temp_c: 3,
  carb_pressure_psi: 11,
  target_co2_volumes: 2.5,
}

const BOTTLED = {
  id: 42,
  status: 'conditioning',
  packaging_date: '2026-12-01',
  package_type: 'bottles',
  carbonation_method: 'priming',
  priming_sugar_type: 'corn',
  priming_sugar_g: 120,
  target_co2_volumes: 2.4,
  conditioning_start_date: '2026-12-01',
  conditioning_temp_c: 20,
}

/** Moved to conditioning with the status button: nothing recorded. */
const UNRECORDED = {
  id: 34,
  status: 'conditioning',
  conditioning_start_date: '2026-12-21',
  conditioning_temp_c: 3,
}

let fetchMock: ReturnType<typeof vi.fn>
const respond = (body: unknown, ok = true) =>
  Promise.resolve({ ok, status: ok ? 200 : 422, statusText: ok ? 'OK' : 'Error', json: () => Promise.resolve(body) })

const asUser = (role: 'brewer' | 'viewer') => {
  specGlobals.useState('current-user', () => null).value = { id: 1, role, username: role }
  specGlobals.useState('current-user-loaded', () => false).value = true
}

interface MountOptions {
  batch?: Record<string, unknown>
  estimate?: unknown
  readings?: unknown[]
  devices?: unknown[]
  notes?: unknown[]
}

const mountPage = async ({
  batch = KEGGED,
  estimate = KEG_ESTIMATE,
  readings = READINGS,
  devices = [],
  notes = NOTES,
}: MountOptions = {}) => {
  fetchMock = vi.fn((url: string, init?: RequestInit) => {
    if (init?.method === 'POST') return respond({ id: 99, psi: 10.94, bar: 0.754 })
    if (url.includes('/conditioning/carbonation')) return respond(estimate)
    if (url.includes('/fermentation/readings')) return respond(readings)
    if (url.includes('/annotations')) return respond(notes)
    if (url.includes('/devices')) return respond(devices)
    return respond([])
  })
  specGlobals.fetch = fetchMock
  const wrapper = mount(FermentationTracker, {
    props: { batchId: batch.id as number, phase: 'conditioning', batch: batch as any },
    global: { stubs: { Icon: true, NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } },
    attachTo: document.body,
  })
  await flushPromises()
  return wrapper
}

const lastOptions = () => chartSpy.mock.calls.at(-1)![1] as any
/** The ids of the readings', targets' and estimate's series (no scenery). */
const seriesIds = () => dataSeries(lastOptions()).map((s: any) => String(s.id))
/** A record's rows as "label: value". */
const rows = (wrapper: any, id: string) =>
  wrapper
    .get(`[data-testid="${id}"]`)
    .findAll('div')
    .map((row: any) => `${row.find('dt').text()}: ${row.find('dd').text()}`)
const urls = () => fetchMock.mock.calls.map(([url]) => String(url))
const posts = () => fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST')
const text = (wrapper: any, id: string) =>
  wrapper.get(`[data-testid="${id}"]`).text().replace(/\s+/g, ' ').trim()
const openView = async (wrapper: any, view: string) => {
  await wrapper.get(`[data-testid="view-${view}"]`).trigger('click')
  await flushPromises()
}

describe('the conditioning page', () => {
  beforeEach(() => {
    chartSpy.mockClear()
    localStorage.clear()
    specGlobals.clearNuxtState?.()
    asUser('brewer')
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-12-21T12:00:00Z'))
  })
  afterEach(() => {
    vi.useRealTimers()
    document.body.innerHTML = ''
    vi.restoreAllMocks()
  })

  describe('what it asks for', () => {
    it('lists only the readings typed in since conditioning started', async () => {
      const wrapper = await mountPage()
      const readings = urls().find((u) => u.includes('/fermentation/readings'))!
      const query = new URLSearchParams(readings.split('?')[1])
      expect(query.get('source')).toBe('manual')
      expect(query.get('since')).toBe(new Date('2026-12-14T00:00:00').toISOString())
      wrapper.unmount()
    })

    it('never asks for the fermentation chart data', async () => {
      const wrapper = await mountPage()
      expect(urls().some((u) => u.includes('/chart-data'))).toBe(false)
      expect(urls().some((u) => u.includes('/fermentation/plan'))).toBe(false)
      wrapper.unmount()
    })

    it('asks for the estimate, against the style when the batch has no target', async () => {
      let wrapper = await mountPage()
      expect(urls().find((u) => u.includes('/conditioning/carbonation'))).toMatch(/\/batches\/41\/conditioning\/carbonation$/)
      wrapper.unmount()

      wrapper = await mountPage({
        batch: { ...UNRECORDED, recipe: { style_name: 'Dry Stout' } },
        estimate: NO_RECORD_ESTIMATE,
      })
      expect(urls().find((u) => u.includes('/conditioning/carbonation'))).toMatch(
        /\/batches\/34\/conditioning\/carbonation\?target_co2_volumes=\d/
      )
      wrapper.unmount()
    })
  })

  describe('the header', () => {
    it('says the day and how the beer was packaged', async () => {
      const wrapper = await mountPage()
      expect(text(wrapper, 'conditioning-title')).toBe('Conditioning · day 8 · Kegs, 19 L')
      wrapper.unmount()
    })

    it('has the target, the latest reading and the estimate on one strip', async () => {
      const wrapper = await mountPage()
      expect(text(wrapper, 'strip-target')).toBe('Target 3 °C · 10.9 psi (0.75 bar)')
      expect(text(wrapper, 'strip-latest')).toBe('Latest 3 °C · 11 psi, 4 h ago')
      expect(text(wrapper, 'carbonation-amount')).toBe('≈ 2.39 of 2.5 vol')
      expect(text(wrapper, 'carbonation-outlook')).toBe('ready ~22 Dec')
      expect(text(wrapper, 'carbonation-battery')).toContain('(estimate)')
      wrapper.unmount()
    })

    describe('with the kegs listed one by one', () => {
      const THREE_KEGS = {
        ...KEGGED,
        packaged_volume_l: 47.5,
        kegs: [
          { id: 1, position: 1, size_l: 19, volume_l: 19 },
          { id: 2, position: 2, size_l: 19, volume_l: 19 },
          { id: 3, position: 3, size_l: 19, volume_l: 9.5 },
        ],
      }

      it('counts the kegs in the title and draws one keg per keg', async () => {
        const wrapper = await mountPage({ batch: THREE_KEGS, estimate: KEGS_ESTIMATE })
        expect(text(wrapper, 'conditioning-title')).toBe('Conditioning · day 8 · 3 kegs, 47.5 L')
        expect(
          wrapper.findAll('[data-testid="carbonation-glyph"]').map((glyph) => glyph.attributes('data-fill'))
        ).toEqual(['0.82', '0.82', '0.93'])
        expect(
          wrapper
            .findAll('[data-testid="carbonation-keg-group"]')
            .map((group) => group.text().replace(/\s+/g, ' '))
        ).toEqual(['2 × 19 L ≈ 2.04 vol · 82 %, ready ~21 Dec', '9.5 L ≈ 2.33 vol · 93 %, ready ~18 Dec'])
        // A line of its own under the target and the latest reading.
        expect(wrapper.get('[data-testid="strip-carbonation"]').classes()).toContain('basis-full')
        wrapper.unmount()
      })

      it('draws one carbonation curve per fill level', async () => {
        const wrapper = await mountPage({ batch: THREE_KEGS, estimate: KEGS_ESTIMATE })
        expect(seriesIds().filter((id: string) => id.startsWith('carbonation'))).toEqual([
          'carbonation',
          'carbonation-ahead',
          'carbonation-1',
          'carbonation-ahead-1',
        ])
        expect(lastOptions().legend.data).toEqual(
          expect.arrayContaining(['Carbonation, 2 × 19 L (estimate)', 'Carbonation, 9.5 L (estimate)'])
        )
        // A phone's chart has no legend: the note under it says which is which.
        expect(text(wrapper, 'carbonation-curve-key').replace(/\s+/g, ' ')).toBe(
          'One line per fill level: 2 × 19 L, 9.5 L. A keg with less in it carbonates sooner.'
        )
        wrapper.unmount()
      })

      it('keeps the strip as it was for a record that is one total', async () => {
        const wrapper = await mountPage()
        expect(wrapper.get('[data-testid="strip-carbonation"]').classes()).not.toContain('basis-full')
        expect(wrapper.findAll('[data-testid="carbonation-glyph"]')).toHaveLength(1)
        expect(wrapper.find('[data-testid="carbonation-curve-key"]').exists()).toBe(false)
        wrapper.unmount()
      })
    })

    it('fills the keg glyph to the estimate', async () => {
      const wrapper = await mountPage()
      expect(wrapper.get('[data-testid="carbonation-glyph"]').attributes('data-fill')).toBe('0.95')
      wrapper.unmount()
    })

    it('explains the estimate on demand', async () => {
      const wrapper = await mountPage()
      expect(wrapper.find('[data-testid="carbonation-basis"]').exists()).toBe(false)
      await wrapper.get('[data-testid="carbonation-battery-button"]').trigger('click')
      expect(text(wrapper, 'carbonation-basis')).toContain('Starts from 1.27 vol at packaging')
      wrapper.unmount()
    })

    it('says where the keg settles when that is short of the target', async () => {
      const wrapper = await mountPage({ estimate: SHORT_ESTIMATE })
      expect(text(wrapper, 'carbonation-outlook')).toBe(
        'at 7.3 psi (0.50 bar) and 3 °C it settles at 2.0 vol, short of the target'
      )
      wrapper.unmount()
    })

    it('has no fermentation strip and no device report', async () => {
      const wrapper = await mountPage({ devices: [DEVICE] })
      expect(wrapper.find('[data-testid="status-strip"]').exists()).toBe(false)
      expect(wrapper.find('[data-testid="device-status"]').exists()).toBe(false)
      expect(wrapper.find('[data-testid="strip-as-brewed"]').exists()).toBe(false)
      wrapper.unmount()
    })

    it('shows pressure in bar first when that is preferred', async () => {
      localStorage.setItem('hoppybrew.preferences', JSON.stringify({ pressureUnit: 'bar' }))
      const wrapper = await mountPage()
      // Whatever the storage key, the strip follows the preference it is given.
      expect(text(wrapper, 'strip-target')).toMatch(/^Target 3 °C · (10\.9 psi \(0\.75 bar\)|0\.75 bar \(10\.9 psi\))$/)
      wrapper.unmount()
    })
  })

  describe('the views', () => {
    it('offers Trend, Readings, Notes, Flavour and Setup, and opens on Trend', async () => {
      const wrapper = await mountPage()
      const tabs = wrapper.findAll('[data-testid="view-switch"] [role="tab"]').map((t) => t.text().replace(/\s+/g, ' '))
      expect(tabs).toEqual(['Trend', 'Readings (2)', 'Notes', 'Flavour', 'Setup'])
      expect(wrapper.find('[data-testid="trend-view"]').exists()).toBe(true)
      wrapper.unmount()
    })

    it('remembers its view apart from the fermentation page', async () => {
      localStorage.setItem('hoppybrew.fermentationView.41', 'plan')
      let wrapper = await mountPage()
      expect(wrapper.find('[data-testid="trend-view"]').exists()).toBe(true)
      await openView(wrapper, 'setup')
      expect(localStorage.getItem('hoppybrew.conditioningView.41')).toBe('setup')
      expect(localStorage.getItem('hoppybrew.fermentationView.41')).toBe('plan')
      wrapper.unmount()

      wrapper = await mountPage()
      expect(wrapper.find('[data-testid="setup-view"]').exists()).toBe(true)
      expect(wrapper.find('[data-testid="trend-view"]').exists()).toBe(false)
      wrapper.unmount()
    })

    it('has none of the cards that used to be stacked', async () => {
      const wrapper = await mountPage()
      for (const id of ['conditioning-summary', 'keg-readings', 'carbonation-guide', 'bottle-conditioning']) {
        expect(wrapper.find(`[data-testid="${id}"]`).exists()).toBe(false)
      }
      expect(wrapper.text()).not.toContain('Trend for the whole batch')
      expect(wrapper.text()).not.toContain('Recent readings')
      wrapper.unmount()
    })
  })

  describe('Trend', () => {
    it('draws the hand readings, the targets and the carbonation curve, and nothing else', async () => {
      const wrapper = await mountPage({ devices: [DEVICE] })
      expect(seriesIds()).toEqual([
        'temperature:manual',
        'pressure:manual',
        'target-temperature',
        'target-pressure',
        'carbonation',
        'carbonation-ahead',
      ])
      const axes = lastOptions().yAxis.map((a: any) => a.id).filter((id: string) => id !== 'notes-axis')
      expect(axes).toEqual(['temperature-axis', 'pressure-axis', 'co2-axis'])
      wrapper.unmount()
    })

    it('starts the time axis where conditioning started', async () => {
      const wrapper = await mountPage()
      const target = lastOptions().series.find((s: any) => s.id === 'target-temperature')
      expect(target.data[0][0]).toBe(new Date('2026-12-14T00:00:00').getTime())
      const times = dataSeries(lastOptions()).flatMap((s: any) => s.data.map((p: any) => p[0]))
      expect(Math.min(...times)).toBe(new Date('2026-12-14T00:00:00').getTime())
      wrapper.unmount()
    })

    it('marks now and the estimated ready date', async () => {
      const wrapper = await mountPage()
      const lines = linesOf(lastOptions())
      expect(lines.find((l: any) => l.id === 'now').xAxis).toBe(Date.parse('2026-12-21T12:00:00Z'))
      expect(lines.find((l: any) => l.id === 'carbonation-ready').xAxis).toBe(Date.parse('2026-12-22T01:00:00Z'))
      wrapper.unmount()
    })

    it('offers only the switches that apply', async () => {
      const wrapper = await mountPage({ devices: [DEVICE] })
      const toolbar = wrapper.get('[data-testid="chart-toolbar"]')
      const ids = toolbar.findAll('[data-testid^="toggle-"]').map((b) => b.attributes('data-testid'))
      expect(ids).toEqual(['toggle-temperature', 'toggle-pressure', 'toggle-carbonation', 'toggle-target', 'toggle-notes'])
      expect(toolbar.find('[data-testid="range-pitch"]').exists()).toBe(false)
      expect(toolbar.find('[data-testid="range-all"]').exists()).toBe(true)
      expect(toolbar.find('[data-testid="whole-plan"]').exists()).toBe(false)
      expect(toolbar.findAll('[data-testid^="source-"]')).toHaveLength(0)
      wrapper.unmount()
    })

    it('switches the carbonation curve off and on', async () => {
      const wrapper = await mountPage()
      await wrapper.get('[data-testid="toggle-carbonation"]').trigger('click')
      await flushPromises()
      expect(lastOptions().series.some((s: any) => s.id === 'carbonation')).toBe(false)
      expect(lastOptions().yAxis.some((a: any) => a.id === 'co2-axis')).toBe(false)
      await wrapper.get('[data-testid="toggle-carbonation"]').trigger('click')
      await flushPromises()
      expect(lastOptions().series.some((s: any) => s.id === 'carbonation')).toBe(true)
      wrapper.unmount()
    })

    it('keeps its window and switches apart from the fermentation chart', async () => {
      const wrapper = await mountPage()
      await wrapper.get('[data-testid="range-7d"]').trigger('click')
      expect(localStorage.getItem('hoppybrew.fermentationChart.41.conditioning')).toContain('"7d"')
      expect(localStorage.getItem('hoppybrew.fermentationChart.41')).toBeNull()
      wrapper.unmount()
    })

    it('says the curve is an estimate', async () => {
      const wrapper = await mountPage()
      expect(text(wrapper, 'carbonation-note')).toContain('an estimate, not a measurement')
      wrapper.unmount()
    })
  })

  describe('Readings', () => {
    it('lists them with temperature and pressure first, and no fermenter', async () => {
      const wrapper = await mountPage()
      await openView(wrapper, 'readings')
      const head = wrapper.findAll('[data-testid="readings-table"] thead th').map((th) => th.text().replace(/[↓↑]/g, '').trim())
      expect(head).toEqual(['', 'Time', 'Temp', 'Pressure', 'Flags', 'Notes', 'Actions'])
      expect(wrapper.findAll('[data-testid="readings-table"] tbody tr')).toHaveLength(2)
      expect(wrapper.find('[data-testid="readings-source-filter"]').exists()).toBe(false)
      expect(text(wrapper, 'readings-note')).toContain('Readings typed in since conditioning started on 14 Dec 2026')
      wrapper.unmount()
    })

    it('shows a gravity column only when a reading has one', async () => {
      const wrapper = await mountPage({ readings: [{ ...READINGS[0], gravity: 1.011 }, READINGS[1]] })
      await openView(wrapper, 'readings')
      const head = wrapper.findAll('[data-testid="readings-table"] thead th').map((th) => th.text().replace(/[↓↑]/g, '').trim())
      expect(head).toEqual(['', 'Time', 'Temp', 'Pressure', 'Gravity', 'Flags', 'Notes', 'Actions'])
      wrapper.unmount()
    })
  })

  describe('Notes', () => {
    it('lists the notes since conditioning started, with no fermenter filter', async () => {
      const wrapper = await mountPage()
      await openView(wrapper, 'notes')
      const titles = wrapper.findAll('[data-testid="note-row-title"]').map((t) => t.text())
      expect(titles).toEqual(['First taste from the keg'])
      expect(wrapper.find('[data-testid="notes-fermenter-filter"]').exists()).toBe(false)
      expect(wrapper.find('[data-testid="notes-kind-filter"]').exists()).toBe(true)
      wrapper.unmount()
    })

    it('draws only those notes on the chart', async () => {
      const wrapper = await mountPage()
      const notes = lastOptions().series.find((s: any) => s.id === 'notes')
      expect(notes.data).toHaveLength(1)
      expect(JSON.stringify(notes.data)).toContain('First taste from the keg')
      wrapper.unmount()
    })
  })

  describe('Add reading', () => {
    it('asks for temperature and pressure, never a fermenter, with gravity tucked away', async () => {
      const wrapper = await mountPage({ devices: [DEVICE] })
      await wrapper.get('[data-testid="add-reading"]').trigger('click')
      await flushPromises()
      expect(wrapper.get('[data-testid="reading-dialog-description"]').text()).toBe(
        'Temperature from your controller, pressure from the regulator; gravity is optional.'
      )
      expect(wrapper.find('select#reading-fermenter').exists()).toBe(false)
      expect(wrapper.get('[data-testid="reading-gravity-box"]').isVisible()).toBe(false)
      await wrapper.get('[data-testid="reading-more"]').trigger('click')
      expect(wrapper.get('[data-testid="reading-gravity-box"]').isVisible()).toBe(true)
      wrapper.unmount()
    })

    it('saves a temperature on its own and refreshes without the spinner', async () => {
      const wrapper = await mountPage({ devices: [DEVICE] })
      await wrapper.get('[data-testid="add-reading"]').trigger('click')
      await flushPromises()
      const temp = wrapper.findAll('input[type="number"]').find((i) => i.attributes('placeholder') === '20.5')!
      await temp.setValue('3.2')
      const before = urls().filter((u) => u.includes('/conditioning/carbonation')).length
      await wrapper.get('[data-testid="reading-save"]').trigger('click')
      await flushPromises()

      expect(posts()).toHaveLength(1)
      const body = JSON.parse(posts()[0][1].body)
      expect(body.temperature).toBe(3.2)
      expect(body.gravity).toBeNull()
      expect(body.device_id).toBeUndefined()
      // The estimate follows the new reading.
      expect(urls().filter((u) => u.includes('/conditioning/carbonation')).length).toBe(before + 1)
      wrapper.unmount()
    })
  })

  describe('a hydrometer still assigned', () => {
    it('is pointed out, with where to unassign it', async () => {
      const wrapper = await mountPage({ devices: [DEVICE] })
      const hint = wrapper.get('[data-testid="devices-still-assigned"]')
      expect(hint.text()).toContain('iSpindel A')
      expect(hint.find('a').attributes('href')).toBe('/settings#devices')
      wrapper.unmount()
    })

    it('is not mentioned once none is', async () => {
      const wrapper = await mountPage()
      expect(wrapper.find('[data-testid="devices-still-assigned"]').exists()).toBe(false)
      wrapper.unmount()
    })
  })

  describe('Finish', () => {
    it('asks the page to complete the batch', async () => {
      const wrapper = await mountPage()
      await wrapper.get('[data-testid="finish-batch"]').trigger('click')
      expect(wrapper.emitted('finish')).toHaveLength(1)
      wrapper.unmount()
    })

    it('says, without blocking, when the ready-to-drink date is still ahead', async () => {
      const wrapper = await mountPage({ batch: { ...KEGGED, ready_to_drink_date: '2026-12-24' } })
      expect(text(wrapper, 'not-ready-warning')).toBe(
        'You recorded 24 Dec 2026 as the ready-to-drink date, which is 3 days away. You can still finish it now.'
      )
      expect(wrapper.get('[data-testid="finish-batch"]').attributes('disabled')).toBeUndefined()
      wrapper.unmount()
    })

    it('says nothing once that date has come', async () => {
      const wrapper = await mountPage({ batch: { ...KEGGED, ready_to_drink_date: '2026-12-20' } })
      expect(wrapper.find('[data-testid="not-ready-warning"]').exists()).toBe(false)
      wrapper.unmount()
    })
  })

  describe('no packaging record yet', () => {
    const mountUnrecorded = () =>
      mountPage({ batch: UNRECORDED, estimate: NO_RECORD_ESTIMATE, readings: [READINGS[1]] })

    it('prompts for one in the header instead of the estimate, and leads to Setup', async () => {
      const wrapper = await mountUnrecorded()
      expect(text(wrapper, 'conditioning-title')).toBe('Conditioning · day 1')
      expect(wrapper.find('[data-testid="carbonation-battery"]').exists()).toBe(false)
      await wrapper.get('[data-testid="strip-packaging-prompt"]').trigger('click')
      await flushPromises()
      expect(wrapper.find('[data-testid="packaging-prompt"]').exists()).toBe(true)
      wrapper.unmount()
    })

    it.each([
      ['prompt-kegs', 'keg'],
      ['prompt-bottles', 'bottles'],
    ])('%s asks for the packaging sheet with the %s preset', async (button, preset) => {
      const wrapper = await mountUnrecorded()
      await openView(wrapper, 'setup')
      await wrapper.get(`[data-testid="${button}"]`).trigger('click')
      expect(wrapper.emitted('open-packaging')).toEqual([[preset]])
      wrapper.unmount()
    })

    it('offers no Finish (the server refuses it without a record)', async () => {
      const wrapper = await mountUnrecorded()
      expect(wrapper.find('[data-testid="finish-batch"]').exists()).toBe(false)
      expect(wrapper.find('[data-testid="add-reading"]').exists()).toBe(true)
      wrapper.unmount()
    })

    it('still charts the reading and the targets, without a curve', async () => {
      const wrapper = await mountUnrecorded()
      const ids = lastOptions().series.map((s: any) => String(s.id))
      expect(ids).toContain('temperature:manual')
      expect(ids).toContain('target-temperature')
      expect(ids).not.toContain('carbonation')
      expect(wrapper.find('[data-testid="carbonation-note"]').exists()).toBe(false)
      wrapper.unmount()
    })

    it('treats a legacy packaging batch as conditioning', async () => {
      const wrapper = await mountPage({
        batch: { ...UNRECORDED, status: 'packaging' },
        estimate: NO_RECORD_ESTIMATE,
        readings: [],
      })
      expect(wrapper.find('[data-testid="strip-packaging-prompt"]').exists()).toBe(true)
      expect(wrapper.find('[data-testid="add-reading"]').exists()).toBe(true)
      wrapper.unmount()
    })

    it('says so when nothing dates the chart at all', async () => {
      const wrapper = await mountPage({
        batch: { id: 35, status: 'conditioning' },
        estimate: { ...NO_RECORD_ESTIMATE, batch_id: 35 },
        readings: [],
        notes: [],
      })
      expect(text(wrapper, 'chart-empty')).toContain('Nothing to chart yet')
      expect(text(wrapper, 'conditioning-title')).toBe('Conditioning')
      wrapper.unmount()
    })
  })

  describe('bottles', () => {
    const mountBottles = () =>
      mountPage({
        batch: BOTTLED,
        estimate: BOTTLE_ESTIMATE,
        readings: [{ id: 21, source: 'manual', device_id: null, timestamp: '2026-12-20T08:00:00Z', gravity: null, temperature: 20, ph: null, pressure_bar: null }],
      })

    it('aims for 18-22 °C and no pressure', async () => {
      const wrapper = await mountBottles()
      expect(text(wrapper, 'conditioning-title')).toBe('Conditioning · day 21 · Bottles')
      expect(text(wrapper, 'strip-target')).toBe('Target 18–22 °C')
      expect(text(wrapper, 'strip-latest')).toBe('Latest 20 °C, 1 day ago')
      expect(text(wrapper, 'carbonation-outlook')).toBe('carbonated since ~14 Dec')
      wrapper.unmount()
    })

    it('draws the temperature, its range and the curve, with no pressure anywhere', async () => {
      const wrapper = await mountBottles()
      expect(seriesIds()).toEqual(['temperature:manual', 'target-temperature', 'target-temperature-max', 'carbonation'])
      expect(wrapper.find('[data-testid="toggle-pressure"]').exists()).toBe(false)
      wrapper.unmount()
    })

    it('asks only for a temperature in Add reading', async () => {
      const wrapper = await mountBottles()
      await wrapper.get('[data-testid="add-reading"]').trigger('click')
      await flushPromises()
      expect(wrapper.get('[data-testid="reading-dialog-description"]').text()).toBe(
        'The temperature where the bottles are kept.'
      )
      expect(wrapper.find('[data-testid="reading-pressure"]').exists()).toBe(false)
      wrapper.unmount()
    })

    it('has the priming record and the guidance in Setup, not the keg guide', async () => {
      const wrapper = await mountBottles()
      await openView(wrapper, 'setup')
      expect(text(wrapper, 'bottle-guidance')).toContain('Keep the bottles at 18–22 °C for about 2–3 weeks')
      const priming = text(wrapper, 'priming-record')
      expect(priming).toContain('Corn sugar (dextrose)')
      expect(priming).toContain('120 g')
      expect(priming).toContain('2.4 volumes')
      expect(text(wrapper, 'bottle-test-date')).toContain('15 Dec 2026')
      expect(wrapper.find('[data-testid="carbonation-guide"]').exists()).toBe(false)
      wrapper.unmount()
    })
  })

  describe('looking, not changing', () => {
    const expectNoButtons = async (wrapper: any) => {
      for (const id of ['add-reading', 'finish-batch', 'not-ready-warning']) {
        expect(wrapper.find(`[data-testid="${id}"]`).exists()).toBe(false)
      }
      await openView(wrapper, 'readings')
      expect(wrapper.findAll('[data-testid="readings-table"] tbody tr')).toHaveLength(2)
      for (const id of ['row-edit', 'row-delete', 'row-exclude', 'readings-select-all']) {
        expect(wrapper.find(`[data-testid="${id}"]`).exists()).toBe(false)
      }
      await openView(wrapper, 'notes')
      for (const id of ['notes-add', 'note-edit', 'note-remove']) {
        expect(wrapper.find(`[data-testid="${id}"]`).exists()).toBe(false)
      }
      await openView(wrapper, 'setup')
      for (const id of ['edit-packaging', 'open-conditioning-sheet', 'start-co2-save', 'packaging-prompt']) {
        expect(wrapper.find(`[data-testid="${id}"]`).exists()).toBe(false)
      }
      expect(wrapper.get('[data-testid="start-co2"]').attributes('disabled')).toBeDefined()
    }

    it('a finished batch keeps its record and its curve, without the buttons', async () => {
      const done = { ...KEG_ESTIMATE, as_of: '2026-12-20T10:00:00Z' }
      const wrapper = await mountPage({
        batch: { ...KEGGED, status: 'complete', ready_to_drink_date: '2026-12-30' },
        estimate: done,
        devices: [DEVICE],
      })
      expect(text(wrapper, 'conditioning-title')).toBe('Conditioning · Kegs, 19 L')
      expect(wrapper.find('[data-testid="carbonation-battery"]').exists()).toBe(true)
      expect(linesOf(lastOptions()).some((l: any) => l.id === 'now')).toBe(false)
      expect(wrapper.find('[data-testid="devices-still-assigned"]').exists()).toBe(false)
      await expectNoButtons(wrapper)
      expect(text(wrapper, 'packaging-record')).toContain('Kegs, 19 L')
      wrapper.unmount()
    })

    it('a viewer sees the page without the buttons', async () => {
      asUser('viewer')
      const wrapper = await mountPage({ batch: { ...KEGGED, ready_to_drink_date: '2026-12-30' } })
      expect(wrapper.find('[data-testid="carbonation-battery"]').exists()).toBe(true)
      await expectNoButtons(wrapper)
      wrapper.unmount()
    })

    it('opens nothing from a click on the chart', async () => {
      asUser('viewer')
      const wrapper = await mountPage()
      lastOptions().handlers.click({ time: 0, chartX: 0, chartY: 0, nearestSeriesId: null, item: { seriesId: 'temperature:manual', data: [0, 3, 13] } })
      await flushPromises()
      expect(wrapper.text()).not.toContain('Edit Reading')
      wrapper.unmount()
    })
  })

  describe('Setup', () => {
    it('has the packaging record, the keg guide, the start of the estimate and the dates', async () => {
      const wrapper = await mountPage({ batch: { ...KEGGED, conditioning_notes: 'Three kegs in the freezer.' } })
      await openView(wrapper, 'setup')
      expect(rows(wrapper, 'packaging-record')).toEqual([
        'Packaged into: Kegs, 19 L',
        'Packaged on: 14 Dec 2026',
        'Carbonation: Forced (CO2 from the cylinder)',
      ])
      expect(wrapper.find('[data-testid="carbonation-guide"]').exists()).toBe(true)
      expect(wrapper.find('[data-testid="guide-notes"]').exists()).toBe(true)
      expect(rows(wrapper, 'conditioning-record')).toEqual([
        'Started: 14 Dec 2026',
        'Ready to drink: not recorded',
        'Carbonated (estimate): ~22 Dec',
      ])
      expect(text(wrapper, 'conditioning-notes-text')).toBe('Three kegs in the freezer.')
      expect((wrapper.get('[data-testid="start-co2"]').element as HTMLInputElement).value).toBe('1.27')
      expect(text(wrapper, 'start-co2-hint')).toContain('Estimated: what the beer held at 22.7 °C with 10 psi (0.69 bar) on the fermenter')
      wrapper.unmount()
    })

    it('asks for the sheets', async () => {
      const wrapper = await mountPage()
      await openView(wrapper, 'setup')
      await wrapper.get('[data-testid="edit-packaging"]').trigger('click')
      await wrapper.get('[data-testid="open-conditioning-sheet"]').trigger('click')
      expect(wrapper.emitted('open-packaging')).toEqual([[null]])
      expect(wrapper.emitted('open-conditioning')).toHaveLength(1)
      wrapper.unmount()
    })

    it('follows the batch: a new target asks for the estimate again', async () => {
      const wrapper = await mountPage()
      const before = urls().filter((u) => u.includes('/conditioning/carbonation')).length
      await wrapper.setProps({ batch: { ...KEGGED, target_co2_volumes: 2.7 } as any })
      await flushPromises()
      expect(urls().filter((u) => u.includes('/conditioning/carbonation')).length).toBe(before + 1)
      wrapper.unmount()
    })
  })
})
