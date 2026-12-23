/**
 * The conditioning page's Setup view: the packaging record (or the prompt
 * for one), the carbonation guide or the bottles' priming record, where the
 * estimate starts, and the dates and notes.
 *
 * Through the real `useApi`, with the network stubbed: what is checked is
 * what the brewer reads and the body `PUT /batches/{id}` saves for "CO2 in
 * the beer at packaging".
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ConditioningSetupView from '@/components/batch/conditioning/ConditioningSetupView.vue'
import type { EstimateFormat } from '@/lib/carbonationEstimate'
import { specGlobals } from '../utils/specGlobals'
import { BOTTLE_ESTIMATE, KEGS_ESTIMATE, KEG_ESTIMATE, NO_RECORD_ESTIMATE } from '../utils/carbonationEstimates'

const format: EstimateFormat = {
  date: (iso) => iso.slice(0, 10),
  temperature: (c) => `${c} °C`,
  pressure: (psi) => `${psi} psi`,
}

const KEGGED = {
  id: 41,
  status: 'conditioning',
  packaging_date: '2026-12-14',
  package_type: 'keg',
  packaged_volume_l: 19,
  carbonation_method: 'forced',
  conditioning_start_date: '2026-12-14',
  conditioning_temp_c: 3,
}

let puts: { url: string; body: any }[] = []
const respond = (body: unknown, status = 200) =>
  Promise.resolve({ ok: status < 400, status, statusText: status < 400 ? 'OK' : 'Error', json: () => Promise.resolve(body) })

const mountSetup = (props: Record<string, unknown> = {}, { refuse = false, tastings = [] as unknown[] } = {}) => {
  puts = []
  specGlobals.fetch = vi.fn((url: string, init: RequestInit = {}) => {
    if (init.method === 'PUT') {
      const body = JSON.parse(String(init.body))
      puts.push({ url: String(url), body })
      return refuse ? respond({ detail: 'Input should be less than or equal to 6' }, 422) : respond({ ...KEGGED, ...body })
    }
    if (String(url).endsWith('/tastings')) return respond(tastings)
    return respond({ psi: 10.94, bar: 0.754 })
  })
  return mount(ConditioningSetupView, {
    props: { batch: KEGGED as any, estimate: KEG_ESTIMATE, format, canAct: true, ...props },
    global: {
      stubs: {
        Icon: true,
        BatchCarbonationGuide: { props: ['batch'], template: '<div data-testid="guide-stub" />' },
      },
    },
  })
}

const rows = (wrapper: any, id: string) =>
  wrapper
    .get(`[data-testid="${id}"]`)
    .findAll('div')
    .map((row: any) => `${row.find('dt').text()}: ${row.find('dd').text()}`)

describe('ConditioningSetupView', () => {
  beforeEach(() => {
    specGlobals.clearNuxtState?.()
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '/api',
      normalizePath: (path: string) => (path.startsWith('/api') ? path.slice(4) : path),
      buildUrl: (path: string) => `/api${path}`,
      checkHealth: vi.fn().mockResolvedValue(true),
      logConfig: vi.fn(),
    }))
  })
  afterEach(() => {
    vi.restoreAllMocks()
  })

  describe('tastings', () => {
    it('is only a button until there is something to show', async () => {
      const wrapper = mountSetup()
      await flushPromises()
      expect(wrapper.get('[data-testid="add-tasting"]').text()).toContain('Add a tasting')
      expect(wrapper.find('[aria-label="Tastings"]').exists()).toBe(false)
      expect(wrapper.get('[data-testid="batch-tastings"]').text()).toBe('Add a tasting')
    })

    it('lists them, also for somebody who cannot change them', async () => {
      const wrapper = mountSetup({ canAct: false }, { tastings: [{ id: 5, tasted_at: '2026-12-20T00:00:00Z', rating: 60, notes: 'From this glass.', flavours: [{ key: 'soapy', strength: 1 }] }] })
      await flushPromises()
      const text = wrapper.get('[data-testid="batch-tastings"]').text()
      for (const part of ['20 Dec 2026', 'Soap', 'hint', '60 / 100', 'From this glass.']) expect(text).toContain(part)
      expect(wrapper.find('[data-testid="add-tasting"]').exists()).toBe(false)
      expect(wrapper.find('[data-testid="edit-tasting"]').exists()).toBe(false)
    })
  })

  describe('packaging', () => {
    it('reads an empty record as "not recorded", never as 0', () => {
      const wrapper = mountSetup({ batch: { ...KEGGED, package_type: undefined, carbonation_method: undefined, packaged_volume_l: undefined } })
      expect(rows(wrapper, 'packaging-record')).toEqual([
        'Packaged into: not recorded',
        'Packaged on: 14 Dec 2026',
        'Carbonation: not recorded',
      ])
    })

    it('lists the kegs of a record that has them, and says whose date it shows', () => {
      const wrapper = mountSetup({
        batch: {
          ...KEGGED,
          packaged_volume_l: 47.5,
          kegs: [
            { id: 1, position: 1, size_l: 19, volume_l: 19 },
            { id: 2, position: 2, size_l: 19, volume_l: 19 },
            { id: 3, position: 3, size_l: 19, volume_l: 9.5 },
          ],
        },
        estimate: KEGS_ESTIMATE,
      })
      expect(rows(wrapper, 'packaging-record').slice(0, 2)).toEqual([
        'Packaged into: 3 kegs, 47.5 L',
        'Kegs: 2 × 19 L, 9.5 L in a 19 L keg',
      ])
      expect(rows(wrapper, 'conditioning-record').some((row: string) => row.startsWith('All kegs carbonated (estimate): ~'))).toBe(true)
      // A record that is one total has no such row.
      expect(rows(mountSetup(), 'packaging-record').some((row: string) => row.startsWith('Kegs:'))).toBe(false)
    })

    it('asks how it was packaged when there is no record, and shows the guide', () => {
      const wrapper = mountSetup({ batch: { id: 34, status: 'conditioning' }, estimate: NO_RECORD_ESTIMATE })
      expect(wrapper.find('[data-testid="packaging-prompt"]').text()).toContain('How did you package it?')
      expect(wrapper.find('[data-testid="packaging-record"]').exists()).toBe(false)
      expect(wrapper.find('[data-testid="guide-stub"]').exists()).toBe(true)
      // Nothing to start an estimate from yet.
      expect(wrapper.find('[data-testid="setup-start-co2"]').exists()).toBe(false)
    })

    it('shows the keg guide for kegs and the priming record for bottles', () => {
      expect(mountSetup().find('[data-testid="guide-stub"]').exists()).toBe(true)
      const bottled = mountSetup({
        batch: { ...KEGGED, package_type: 'bottles', carbonation_method: 'priming', priming_sugar_type: 'table', priming_sugar_g: 110, conditioning_temp_c: 20 },
        estimate: BOTTLE_ESTIMATE,
      })
      expect(bottled.find('[data-testid="guide-stub"]').exists()).toBe(false)
      expect(rows(bottled, 'priming-record')).toEqual([
        'Priming sugar: Table sugar (sucrose)',
        'Amount: 110 g',
        'Target carbonation: not recorded',
      ])
      // Bottles have no guide to show their temperature, so the record does.
      expect(rows(bottled, 'conditioning-record')).toContain('Temperature: 20 °C')
      expect(rows(mountSetup(), 'conditioning-record').some((row: string) => row.startsWith('Temperature'))).toBe(false)
    })
  })

  describe('CO2 in the beer at packaging', () => {
    it('shows the estimate\'s figure and what it is made from', () => {
      const wrapper = mountSetup()
      expect((wrapper.get('[data-testid="start-co2"]').element as HTMLInputElement).value).toBe('1.27')
      expect(wrapper.get('[data-testid="start-co2-hint"]').text()).toBe(
        'Estimated: what the beer held at 22.7 °C with 10 psi on the fermenter. Enter your own if you know better (after spunding, for example).'
      )
      expect(wrapper.get('[data-testid="start-co2-save"]').attributes('disabled')).toBeDefined()
      expect(wrapper.find('[data-testid="start-co2-reset"]').exists()).toBe(false)
    })

    it("saves the brewer's own figure", async () => {
      const wrapper = mountSetup()
      await wrapper.get('[data-testid="start-co2"]').setValue('1.6')
      await wrapper.get('[data-testid="start-co2-save"]').trigger('click')
      await flushPromises()
      expect(puts).toEqual([{ url: '/api/batches/41', body: { packaged_co2_volumes: 1.6 } }])
    })

    it('shows that figure, the estimate beside it, and hands it back', async () => {
      const wrapper = mountSetup({
        batch: { ...KEGGED, packaged_co2_volumes: 1.6 },
        estimate: { ...KEG_ESTIMATE, start: { ...KEG_ESTIMATE.start!, source: 'override', volumes: 1.6 } },
      })
      expect((wrapper.get('[data-testid="start-co2"]').element as HTMLInputElement).value).toBe('1.6')
      expect(wrapper.get('[data-testid="start-co2-hint"]').text()).toContain('Your figure. The estimate would be 1.27 vol')
      await wrapper.get('[data-testid="start-co2-reset"]').trigger('click')
      await flushPromises()
      expect(puts).toEqual([{ url: '/api/batches/41', body: { packaged_co2_volumes: null } }])
    })

    it('does not offer to save something that is not a carbonation', async () => {
      const wrapper = mountSetup()
      for (const typed of ['', '-1', '9']) {
        await wrapper.get('[data-testid="start-co2"]').setValue(typed)
        expect(wrapper.get('[data-testid="start-co2-save"]').attributes('disabled'), typed).toBeDefined()
      }
    })

    it("shows the server's sentence when the save is refused", async () => {
      const wrapper = mountSetup({}, { refuse: true })
      await wrapper.get('[data-testid="start-co2"]').setValue('1.6')
      await wrapper.get('[data-testid="start-co2-save"]').trigger('click')
      await flushPromises()
      expect(wrapper.get('[data-testid="start-co2-error"]').text()).not.toBe('')
    })
  })

  it('offers nothing to change when looking back or as a viewer', () => {
    const wrapper = mountSetup({ canAct: false, batch: { ...KEGGED, status: 'complete' } })
    for (const id of ['edit-packaging', 'open-conditioning-sheet', 'start-co2-save', 'packaging-prompt', 'guide-stub']) {
      expect(wrapper.find(`[data-testid="${id}"]`).exists(), id).toBe(false)
    }
    expect(wrapper.get('[data-testid="start-co2"]').attributes('disabled')).toBeDefined()
  })
})
