/**
 * "Where the wort went" on the batch page, and the sheet that records the
 * volumes (#457).
 *
 * The sheet goes through the real request path, as the conditioning sheet's
 * spec does: the real `createAuthFetch` in front of a stubbed network, the
 * real `useApi`/`useBatches` on top. So what is asserted is the body that goes
 * to `PUT /batches/{id}` -- including a comma typed on a phone keypad and an
 * emptied box sent as null -- and the sentence that reaches the brewer.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { asBatch } from '../utils/batchFixture'
import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { createAuthFetch } from '@/lib/authFetch'
import BatchBrewVolumes from '@/components/batch/BatchBrewVolumes.vue'
import BatchBrewVolumesSheet from '@/components/batch/BatchBrewVolumesSheet.vue'
import BatchMeasuredResults from '@/components/batch/BatchMeasuredResults.vue'
import { WORT_CARD_OPEN_KEY, type BrewLosses, type BrewLossStep } from '@/composables/brewVolumes'
import { specGlobals } from '../utils/specGlobals'

interface Recorded {
  url: string
  method: string
  body: Record<string, any> | null
}

function installFetch(handler: (r: Recorded) => { status: number; body?: unknown }) {
  const recorded: Recorded[] = []
  const baseFetch = vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const entry: Recorded = {
      url: typeof input === 'string' ? input : String(input),
      method: (init.method || 'GET').toUpperCase(),
      body: init.body ? JSON.parse(init.body as string) : null,
    }
    recorded.push(entry)
    const r = handler(entry)
    return {
      ok: r.status >= 200 && r.status < 300,
      status: r.status,
      statusText: r.status >= 400 ? 'Error' : 'OK',
      json: async () => r.body ?? {},
    } as unknown as Response
  })
  vi.stubGlobal(
    'fetch',
    createAuthFetch({
      baseFetch: baseFetch as unknown as typeof fetch,
      apiBase: '/api',
      onUnauthorized: vi.fn(),
    })
  )
  return recorded
}

const stubs = {
  Card: { template: '<div><slot /></div>' },
  CardHeader: { template: '<div><slot /></div>' },
  CardTitle: { template: '<div><slot /></div>' },
  CardDescription: { template: '<div><slot /></div>' },
  CardContent: { template: '<div><slot /></div>' },
  AlertDialog: { template: '<div><slot /></div>' },
  AlertDialogContent: { template: '<div data-testid="volumes-sheet"><slot /></div>' },
  AlertDialogHeader: { template: '<div><slot /></div>' },
  AlertDialogTitle: { template: '<h2><slot /></h2>' },
  AlertDialogDescription: { template: '<p><slot /></p>' },
  AlertDialogFooter: { template: '<div><slot /></div>' },
  Icon: true,
}

const step = (key: BrewLossStep['key'], from: string, to: string, over: Partial<BrewLossStep> = {}): BrewLossStep => ({
  key,
  label: key,
  from_volume: from,
  to_volume: to,
  status: 'not_recorded',
  loss_l: null,
  loss_pct: null,
  gain_l: null,
  missing: [],
  rate_l_per_h: null,
  rate_pct_per_h: null,
  ...over,
})

const NOTHING_YET: BrewLosses = {
  steps: [
    step('mash', 'water_in', 'pre_boil', { missing: ['water_in_volume_l', 'pre_boil_volume_l'] }),
    step('boil', 'pre_boil', 'post_boil', { missing: ['pre_boil_volume_l', 'post_boil_volume_l'] }),
    step('kettle', 'post_boil', 'fermenter', { missing: ['post_boil_volume_l', 'fermenter_volume_l'] }),
    step('ferment', 'fermenter', 'packaged', { missing: ['fermenter_volume_l', 'packaged_volume_l'] }),
  ],
  boil_minutes: 60,
  mash_efficiency: { status: 'not_recorded', pct: null, implausible_pct: null, missing: ['measured_og', 'post_boil_volume_l'] },
  brewhouse_efficiency: { status: 'not_recorded', pct: null, implausible_pct: null, missing: ['measured_og', 'fermenter_volume_l'] },
  planned_efficiency_pct: 75,
}

/** Batch 34's shape: fermenting, nothing measured on the day. */
const FERMENTING = {
  id: 34,
  status: 'fermenting',
  water_in_volume_l: null as number | null,
  pre_boil_volume_l: null as number | null,
  post_boil_volume_l: null as number | null,
  fermenter_volume_l: null as number | null,
  packaged_volume_l: null as number | null,
  brew_losses: NOTHING_YET,
}

const RECORDED = {
  ...FERMENTING,
  pre_boil_volume_l: 57.5,
  post_boil_volume_l: 52,
  fermenter_volume_l: 48,
  packaged_volume_l: 49,
  brew_losses: {
    ...NOTHING_YET,
    steps: [
      NOTHING_YET.steps[0],
      step('boil', 'pre_boil', 'post_boil', {
        status: 'recorded', loss_l: 5.5, loss_pct: 9.6, rate_l_per_h: 5.5, rate_pct_per_h: 9.6,
      }),
      step('kettle', 'post_boil', 'fermenter', { status: 'recorded', loss_l: 4, loss_pct: 7.7 }),
      step('ferment', 'fermenter', 'packaged', { status: 'inconsistent', gain_l: 1 }),
    ],
  },
}

describe('BatchBrewVolumes card', () => {
  it('is not shown on a planning batch with nothing recorded', () => {
    const wrapper = mount(BatchBrewVolumes, {
      props: { batch: { ...FERMENTING, status: 'planning' } },
      global: { stubs },
    })
    expect(wrapper.find('[data-testid="brew-volumes"]').exists()).toBe(false)
  })

  it('shows every volume and loss as not recorded, never as 0', () => {
    const wrapper = mount(BatchBrewVolumes, { props: { batch: FERMENTING }, global: { stubs } })

    const chain = wrapper.find('[data-testid="brew-volumes-chain"]').text()
    expect(chain).not.toMatch(/\b0(\.0)? L/)
    expect(wrapper.find('[data-testid="brew-volume-pre_boil_volume_l"]').text()).toBe(
      'not recorded'
    )
    for (const key of ['mash', 'boil', 'kettle', 'ferment']) {
      expect(wrapper.find(`[data-testid="brew-loss-${key}"]`).attributes('data-status')).toBe(
        'not_recorded'
      )
    }
    expect(wrapper.find('[data-testid="brew-volumes-edit"]').text()).toContain('Record volumes')
  })

  it('shows recorded losses, the evaporation rate, and warns about a gain', () => {
    const wrapper = mount(BatchBrewVolumes, { props: { batch: RECORDED }, global: { stubs } })

    expect(wrapper.find('[data-testid="brew-volume-pre_boil_volume_l"]').text()).toBe('57.5 L')
    expect(wrapper.find('[data-testid="brew-loss-boil"]').text()).toContain('5.5 L lost')
    expect(wrapper.find('[data-testid="brew-loss-evaporation-rate"]').text()).toBe(
      'Rate 5.5 L/h, 9.6 %/h over 60 min'
    )
    const ferment = wrapper.find('[data-testid="brew-loss-ferment"]')
    expect(ferment.find('[role="alert"]').text()).toContain('Packaged is 1 L more than fermenter')
    expect(ferment.text()).not.toContain('-1')
    expect(wrapper.find('[data-testid="brew-volumes-edit"]').text()).toContain('Edit volumes')
  })

  it('is rendered by the measured section of BatchMeasuredResults', () => {
    const wrapper = mount(BatchMeasuredResults, { props: { batch: asBatch(FERMENTING) }, global: { stubs } })
    expect(wrapper.find('[data-testid="brew-volumes"]').exists()).toBe(true)
  })

  describe('folded under the fermentation chart (collapsible)', () => {
    beforeEach(() => localStorage.clear())

    it('starts folded, with a one-line summary instead of the chain', () => {
      const wrapper = mount(BatchBrewVolumes, {
        props: { batch: RECORDED, collapsible: true },
        global: { stubs },
      })
      const body = wrapper.find('#brew-volumes-body')
      expect(body.attributes('style')).toContain('display: none')
      const summary = wrapper.get('[data-testid="brew-volumes-summary"]').text()
      expect(summary).toContain('48')
      expect(summary).toContain('into the fermenter')
      expect(summary).toContain('1 volume to check')
      expect(wrapper.get('[data-testid="brew-volumes-toggle"]').attributes('aria-expanded')).toBe('false')
    })

    it('opens on its header and remembers that per browser', async () => {
      const wrapper = mount(BatchBrewVolumes, {
        props: { batch: RECORDED, collapsible: true },
        global: { stubs },
      })
      await wrapper.get('[data-testid="brew-volumes-toggle"]').trigger('click')
      expect(wrapper.find('#brew-volumes-body').attributes('style') ?? '').not.toContain('display: none')
      expect(wrapper.find('[data-testid="brew-volumes-summary"]').exists()).toBe(false)
      expect(localStorage.getItem(WORT_CARD_OPEN_KEY)).toBe('1')

      const again = mount(BatchBrewVolumes, {
        props: { batch: RECORDED, collapsible: true },
        global: { stubs },
      })
      expect(again.get('[data-testid="brew-volumes-toggle"]').attributes('aria-expanded')).toBe('true')
    })

    it('says so when nothing is recorded yet', () => {
      const wrapper = mount(BatchBrewVolumes, {
        props: { batch: FERMENTING, collapsible: true },
        global: { stubs },
      })
      expect(wrapper.get('[data-testid="brew-volumes-summary"]').text()).toBe('No volumes recorded yet')
    })

    it('is open, with no toggle, when not collapsible', () => {
      const wrapper = mount(BatchBrewVolumes, { props: { batch: RECORDED }, global: { stubs } })
      expect(wrapper.find('[data-testid="brew-volumes-toggle"]').exists()).toBe(false)
      expect(wrapper.find('#brew-volumes-body').attributes('style') ?? '').not.toContain('display: none')
    })
  })

  it('is not part of the packaging section', () => {
    const wrapper = mount(BatchMeasuredResults, {
      props: { batch: asBatch(FERMENTING), section: 'packaging' },
      global: { stubs },
    })
    expect(wrapper.find('[data-testid="brew-volumes"]').exists()).toBe(false)
  })
})

describe('BatchBrewVolumesSheet', () => {
  const held: { current?: VueWrapper } = {}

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
    held.current?.unmount()
    held.current = undefined
    vi.unstubAllGlobals()
    localStorage.clear()
  })

  async function mountSheet(batch: any) {
    const wrapper = mount(BatchBrewVolumesSheet, {
      props: { open: true, batch },
      global: { stubs },
    })
    held.current = wrapper
    await flushPromises()
    return wrapper
  }

  const box = (wrapper: VueWrapper, key: string) =>
    wrapper.find(`[data-testid="volume-${key}"]`)

  it('has four phone-sized decimal boxes that accept a comma', async () => {
    installFetch(() => ({ status: 200, body: {} }))
    const wrapper = await mountSheet(FERMENTING)

    for (const key of ['water_in_volume_l', 'pre_boil_volume_l', 'post_boil_volume_l', 'fermenter_volume_l']) {
      const input = box(wrapper, key)
      expect(input.attributes('inputmode')).toBe('decimal')
      // Text, not number: a number input drops "23,5" in a point locale.
      expect(input.attributes('type')).toBe('text')
      expect(input.classes()).toContain('h-11')
      expect((input.element as HTMLInputElement).value).toBe('')
    }
  })

  it('pre-fills what is recorded', async () => {
    installFetch(() => ({ status: 200, body: {} }))
    const wrapper = await mountSheet(RECORDED)

    expect((box(wrapper, 'pre_boil_volume_l').element as HTMLInputElement).value).toBe('57.5')
    expect((box(wrapper, 'water_in_volume_l').element as HTMLInputElement).value).toBe('')
    expect(wrapper.find('[data-testid="volume-packaged-note"]').text()).toContain('49 L')
  })

  it('sends every box, a comma read as a point and an empty box as null', async () => {
    const recorded = installFetch((r) =>
      r.method === 'PUT' ? { status: 200, body: { ...FERMENTING, ...r.body } } : { status: 200, body: {} }
    )
    const wrapper = await mountSheet(FERMENTING)

    await box(wrapper, 'pre_boil_volume_l').setValue('57,5')
    await box(wrapper, 'fermenter_volume_l').setValue('48')
    await wrapper.find('[data-testid="volumes-save"]').trigger('click')
    await flushPromises()

    const puts = recorded.filter((r) => r.method === 'PUT')
    expect(puts).toHaveLength(1)
    expect(puts[0].url).toContain('/batches/34')
    // Every box, the parts and gravities too (round 6): an empty one is null.
    expect(puts[0].body).toEqual({
      water_in_volume_l: null,
      pre_boil_volume_l: 57.5,
      post_boil_volume_l: null,
      fermenter_volume_l: 48,
      kettle_left_volume_l: null,
      fermenter_left_volume_l: null,
      spilled_volume_l: null,
      spilled_step: null,
      pre_boil_gravity: null,
      measured_og: null,
    })
    expect(wrapper.emitted('saved')).toHaveLength(1)
    expect(wrapper.emitted('update:open')?.at(-1)).toEqual([false])
  })

  it('refuses a box that is not a volume under the box, and sends nothing', async () => {
    const recorded = installFetch(() => ({ status: 200, body: {} }))
    const wrapper = await mountSheet(FERMENTING)

    await box(wrapper, 'post_boil_volume_l').setValue('0')
    await wrapper.find('[data-testid="volumes-save"]').trigger('click')
    await flushPromises()

    expect(recorded.filter((r) => r.method === 'PUT')).toHaveLength(0)
    expect(wrapper.find('[data-testid="volume-error-post_boil_volume_l"]').text()).toContain('0 L')
    expect(wrapper.emitted('saved')).toBeUndefined()
  })

  it('keeps the sheet open with the server sentence on a refusal', async () => {
    installFetch((r) =>
      r.method === 'PUT'
        ? {
            status: 422,
            body: {
              detail: [
                { loc: ['body', 'fermenter_volume_l'], msg: 'Input should be less than or equal to 2000' },
              ],
            },
          }
        : { status: 200, body: {} }
    )
    const wrapper = await mountSheet(FERMENTING)

    await box(wrapper, 'fermenter_volume_l').setValue('48')
    await wrapper.find('[data-testid="volumes-save"]').trigger('click')
    await flushPromises()

    expect(wrapper.find('[data-testid="volumes-error"]').text()).toContain('2000')
    expect(wrapper.emitted('saved')).toBeUndefined()
    expect((box(wrapper, 'fermenter_volume_l').element as HTMLInputElement).value).toBe('48')
  })
})
