/**
 * "After fermentation": a cider's Stabilise and Back-sweeten
 * (docs/beverage-types.md), on the Fermentation page above "Keg or bottle
 * it" and in the Conditioning page's Setup view.
 *
 * This holds what each card sends -- a stabiliser added is a batch misc row
 * with the use "Stabilise", a sweetener a batch fermentable row with the
 * stage "Back-sweeten", a step done a `POST /batches/{id}/steps` -- and what
 * the page says: the rule about sorbate, the wait, the helper's answer, and
 * the warning the server sends with the batch.
 *
 * The requests go through the real `createAuthFetch`, `useApi` and
 * `useInventory`, as in `MustWorkflow.spec.ts`, so the bodies asserted are
 * the ones that would really go out.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'

import AfterFermentation from '@/components/batch/finishing/AfterFermentation.vue'
import { createAuthFetch } from '@/lib/authFetch'
import type { BatchFinishing } from '@/lib/finishing'
import { CALCULATOR_DEBOUNCE_MS } from '@/composables/useCalculatorRequest'
import { apiPath, asResponse, contractReply } from '../utils/calculatorContract'
import { specGlobals } from '../utils/specGlobals'

interface Recorded {
  url: string
  method: string
  body: Record<string, any> | null
}

const NOW = new Date('2026-12-22T18:30:00Z')
const HOUR = 3600 * 1000
const WARNING =
  'A fermentable sweetener went in without stabilising: the yeast can start again. A keg ' +
  'carbonates further and the cider dries out; bottles must stay cold, or they can burst.'

/** A step record as the server answers it. */
function stepRow(id: number, key: string, doneAt: string, over: Record<string, unknown> = {}) {
  const waitHours = (over.wait_hours as number | null | undefined) ?? null
  return {
    id,
    batch_id: 4,
    step_key: key,
    done_at: doneAt,
    wait_hours: waitHours,
    wait_until: waitHours ? new Date(new Date(doneAt).getTime() + waitHours * HOUR).toISOString() : null,
    volume_before_l: null as number | null,
    gravity_before: null as number | null,
    gravity_after: null as number | null,
    notes: null,
    task_id: waitHours ? 31 : null,
    created_at: doneAt,
    updated_at: doneAt,
    ...over,
  }
}

/** Set to a sentence, the calculator refuses the helper's request with it (a 422). */
const refusal: { current: string | null } = { current: null }

/** The server's side of `/batches/4/steps`, kept in `rows`; a key left out of a later POST keeps what is stored. */
function installFetch(rows: Array<ReturnType<typeof stepRow>>, refuse: { status: number; detail: string } | null = null) {
  const recorded: Recorded[] = []
  const answer = (status: number, body: unknown = {}) => ({
    ok: status >= 200 && status < 300,
    status,
    statusText: status >= 400 ? 'Error' : 'OK',
    json: async () => body,
    text: async () => JSON.stringify(body),
  }) as unknown as Response
  const baseFetch = vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const entry: Recorded = {
      url: typeof input === 'string' ? input : String(input),
      method: (init.method || 'GET').toUpperCase(),
      body: init.body ? JSON.parse(init.body as string) : null,
    }
    recorded.push(entry)
    // The helper asks the calculator: answered from the shared contract file,
    // so a request the backend does not hold an answer to is a 422 here too.
    if (apiPath(entry.url) === '/calculators/back-sweeten') {
      return refusal.current
        ? answer(422, { detail: refusal.current })
        : asResponse(contractReply('/calculators/back-sweeten', entry.body))
    }
    if (entry.method !== 'GET' && refuse) return answer(refuse.status, { detail: refuse.detail })
    if (/\/batches\/4\/steps$/.test(entry.url)) {
      if (entry.method === 'GET') return answer(200, rows)
      const existing = rows.find((row) => row.step_key === entry.body!.step_key)
      const { step_key: key, wait_ends_on: _day, ...sent } = entry.body!
      const saved = existing
        ? { ...existing, ...sent }
        : stepRow(rows.length + 1, key, sent.done_at ?? NOW.toISOString(), sent)
      if (existing) rows.splice(rows.indexOf(existing), 1, saved)
      else rows.push(saved)
      return answer(existing ? 200 : 201, saved)
    }
    const removed = /\/batches\/4\/steps\/(\d+)$/.exec(entry.url)
    if (removed && entry.method === 'DELETE') {
      rows.splice(rows.findIndex((row) => row.id === Number(removed[1])), 1)
      return answer(204)
    }
    return answer(entry.method === 'DELETE' ? 204 : 200, {})
  })
  vi.stubGlobal(
    'fetch',
    createAuthFetch({ baseFetch: baseFetch as unknown as typeof fetch, apiBase: '/api', onUnauthorized: vi.fn() })
  )
  return recorded
}

function finishing(over: Partial<BatchFinishing> = {}): BatchFinishing {
  return {
    stabilised: false,
    sorbate: null,
    stabilised_at: null,
    stabilise_wait_until: null,
    back_sweetened: false,
    back_sweetened_at: null,
    gravity_before: null,
    gravity_after: null,
    volume_before_l: 19,
    volume_added_l: 0,
    sweeteners: [],
    fermented_abv: null,
    final_abv: null,
    refermentation_risk: false,
    warning: null,
    priming_warning: null,
    ...over,
  }
}

const CIDER = {
  id: 4,
  batch_name: 'Dry House Cider #2',
  status: 'fermenting',
  beverage_type: 'cider',
  batch_size: 20,
  fermenter_volume_l: 19 as number | null,
  measured_og: 1.05 as number | null,
  measured_fg: null as number | null,
  packaged_volume_l: null as number | null,
  finishing: finishing(),
  inventory_fermentables: [
    { id: 1, name: 'Apple juice, fresh-pressed', amount: 19, amount_is_weight: false, potential: 1.05 },
  ] as Array<Record<string, unknown>>,
  inventory_miscs: [
    { id: 8, name: 'Yeast nutrient (for juice)', use: 'Must', amount: 5, unit: 'g', display_amount: '5 g' },
  ] as Array<Record<string, unknown>>,
  inventory_yeasts: [],
}

const SWEET_JUICE = {
  id: 21, name: 'Apple juice', amount: 1, amount_is_weight: false, potential: 1.048, stage: 'Back-sweeten',
}
const XYLITOL = {
  id: 22, name: 'Xylitol', amount: 0.2, amount_is_weight: true, not_fermentable: true, stage: 'Back-sweeten',
}

const held: { current?: VueWrapper } = {}

async function mountCard(batch: Record<string, unknown> = CIDER, props: Record<string, unknown> = {}) {
  const wrapper = mount(AfterFermentation, {
    props: { batch, ...props } as never,
    global: { stubs: { Icon: true } },
  })
  held.current = wrapper
  await flushPromises()
  return wrapper
}

const card = (wrapper: VueWrapper, key: string) => wrapper.get(`[data-testid="finishing-step-${key}"]`)
const isOpen = (wrapper: VueWrapper, key: string) => card(wrapper, key).find('.border-t').exists()
async function open(wrapper: VueWrapper, key: string) {
  if (isOpen(wrapper, key)) return
  await card(wrapper, key).get('button').trigger('click')
  await nextTick()
}
const badge = (wrapper: VueWrapper, key: string) =>
  wrapper.get(`[data-testid="finishing-step-badge-${key}"]`).text()
const writes = (recorded: Recorded[]) => recorded.filter((r) => r.method !== 'GET')
const text = (wrapper: VueWrapper, testId: string) =>
  wrapper.get(`[data-testid="${testId}"]`).text().replace(/\s+/g, ' ').trim()
async function type(wrapper: VueWrapper, testId: string, value: string) {
  await wrapper.get(`[data-testid="${testId}"]`).setValue(value)
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(NOW)
  specGlobals.clearNuxtState?.()
  specGlobals.useNuxtApp = vi.fn(() => ({ $toast: { info: vi.fn() } }))
  specGlobals.useApiConfig = vi.fn(() => ({
    apiBaseUrl: '/api',
    normalizePath: (path: string) => (path.startsWith('/api') ? path.slice(4) : path),
    buildUrl: (path: string) => `/api${path}`,
    checkHealth: vi.fn().mockResolvedValue(true),
    logConfig: vi.fn(),
  }))
})
afterEach(() => {
  refusal.current = null
  held.current?.unmount()
  held.current = undefined
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('the card', () => {
  it("is the cider definition's steps after fermentation, both optional and closed", async () => {
    const recorded = installFetch([])
    const wrapper = await mountCard()

    expect(recorded[0]).toMatchObject({ method: 'GET', url: expect.stringMatching(/\/batches\/4\/steps$/) })
    expect(wrapper.get('[data-testid="after-fermentation"]').text()).toContain('After fermentation')
    expect(card(wrapper, 'stabilise').get('button').text()).toContain('Stabilise')
    expect(card(wrapper, 'back_sweeten').get('button').text()).toContain('Back-sweeten')
    expect(badge(wrapper, 'stabilise')).toBe('optional')
    expect(badge(wrapper, 'back_sweeten')).toBe('optional')
    expect(isOpen(wrapper, 'stabilise')).toBe(false)
    expect(isOpen(wrapper, 'back_sweeten')).toBe(false)
  })

  it('is nothing at all for a beer, and asks for nothing it would show', async () => {
    installFetch([])
    const wrapper = await mountCard({ ...CIDER, beverage_type: 'beer', finishing: null })

    expect(wrapper.find('[data-testid="after-fermentation"]').exists()).toBe(false)
    expect(wrapper.text()).toBe('')
  })

  it('says so when the steps cannot be read', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({
      ok: false, status: 500, statusText: 'Error', json: async () => ({}), text: async () => '{}',
    })))
    const wrapper = await mountCard()

    expect(wrapper.get('[data-testid="finishing-steps-error"]').text()).not.toBe('')
  })
})

describe('Stabilise', () => {
  it('says that sorbate does the work, and offers sorbate and Campden at their doses', async () => {
    installFetch([])
    const wrapper = await mountCard()
    await open(wrapper, 'stabilise')

    expect(text(wrapper, 'stabilise-rule')).toContain('Sorbate does the work')
    expect(text(wrapper, 'stabilise-rule')).toContain('Campden alone is not enough')
    // 19 L in the fermenter: 0.2 g/L of sorbate, 0.1 g/L of Campden.
    expect((wrapper.get('#stabiliser-sorbate').element as HTMLInputElement).value).toBe('3.8')
    expect((wrapper.get('#stabiliser-campden').element as HTMLInputElement).value).toBe('1.9')
    // The must's nutrient is not a stabiliser.
    expect(text(wrapper, 'stabilise-additives')).toContain('Nothing planned for stabilising yet.')
  })

  it('adds sorbate to the batch as an additive used at stabilising', async () => {
    const recorded = installFetch([])
    const wrapper = await mountCard()
    await open(wrapper, 'stabilise')

    await wrapper.get('[data-testid="stabiliser-add-sorbate"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)).toEqual([
      {
        url: expect.stringMatching(/\/inventory\/miscs$/),
        method: 'POST',
        body: {
          name: 'Potassium sorbate (E202)',
          type: 'Stabiliser',
          use: 'Stabilise',
          amount: 3.8,
          amount_is_weight: true,
          display_amount: '3.8 g',
          batch_id: 4,
        },
      },
    ])
    expect(wrapper.emitted('changed')).toHaveLength(1)
    // An additive is not a step: the tasks did not change.
    expect(wrapper.emitted('steps-changed')).toBeUndefined()
  })

  it('doses from what was kegged once the batch is packaged', async () => {
    installFetch([])
    const wrapper = await mountCard({ ...CIDER, status: 'conditioning', packaged_volume_l: 18 })
    await open(wrapper, 'stabilise')

    expect((wrapper.get('#stabiliser-sorbate').element as HTMLInputElement).value).toBe('3.6')
  })

  it('lists what the batch already holds for it, and warns when none of it is sorbate', async () => {
    installFetch([])
    const wrapper = await mountCard({
      ...CIDER,
      // The server's reading of those additives: some listed, none a sorbate.
      finishing: finishing({ sorbate: false }),
      inventory_miscs: [
        ...CIDER.inventory_miscs,
        { id: 9, name: 'Campden (potassium metabisulphite, E224)', use: 'Stabilise', amount: 1.9, unit: 'g' },
      ],
    })
    await open(wrapper, 'stabilise')

    expect(text(wrapper, 'stabilise-additives')).toContain('Campden (potassium metabisulphite, E224)')
    expect(wrapper.find('[data-testid="stabiliser-campden"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="stabiliser-sorbate"]').exists()).toBe(true)
    expect(text(wrapper, 'stabilise-no-sorbate')).toContain('no sorbate')
  })

  it('has no such hint once the server finds a sorbate, by whatever name the contract knows', async () => {
    installFetch([])
    const wrapper = await mountCard({
      ...CIDER,
      finishing: finishing({ sorbate: true }),
      inventory_miscs: [
        ...CIDER.inventory_miscs,
        { id: 9, name: 'Kaliumsorbat', use: 'Stabilise', amount: 3.8, unit: 'g' },
      ],
    })
    await open(wrapper, 'stabilise')

    expect(wrapper.find('[data-testid="stabilise-no-sorbate"]').exists()).toBe(false)
    // Not offered again: the step matches it by the same rule.
    expect(wrapper.find('[data-testid="stabiliser-sorbate"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="stabiliser-campden"]').exists()).toBe(true)
  })

  it('keeps the hint for a step recorded with no stabiliser listed, and has none before', async () => {
    installFetch([])
    const before = await mountCard()
    await open(before, 'stabilise')
    expect(before.find('[data-testid="stabilise-no-sorbate"]').exists()).toBe(false)
    before.unmount()

    installFetch([stepRow(1, 'stabilise', '2026-12-20T17:30:00Z')])
    const recorded = await mountCard({ ...CIDER, finishing: finishing({ stabilised: true }) })
    await open(recorded, 'stabilise')
    expect(text(recorded, 'stabilise-no-sorbate')).toContain('no sorbate')
  })

  it('records the step with its day of waiting, and the day the wait ends', async () => {
    const recorded = installFetch([])
    const wrapper = await mountCard()
    await open(wrapper, 'stabilise')

    expect((wrapper.get('[data-testid="stabilise-wait-hours"]').element as HTMLInputElement).value).toBe('24')
    await wrapper.get('[data-testid="stabilise-record"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)).toEqual([
      {
        url: expect.stringMatching(/\/batches\/4\/steps$/),
        method: 'POST',
        body: {
          step_key: 'stabilise',
          done_at: NOW.toISOString(),
          wait_hours: 24,
          wait_ends_on: '2026-12-23',
        },
      },
    ])
    expect(wrapper.emitted('steps-changed')).toHaveLength(1)
    expect(wrapper.emitted('changed')).toHaveLength(1)
    // The countdown, on the card and beside its name; the schedule has the task.
    expect(text(wrapper, 'stabilise-countdown')).toBe('24 h 00 min')
    expect(badge(wrapper, 'stabilise')).toBe('24 h 00 min')
    expect(text(wrapper, 'stabilise-wait')).toContain('Back-sweeten or package from')
    expect(text(wrapper, 'stabilise-wait')).toContain('The Brew Schedule has a task for that day')
  })

  it('opens on a running wait, counts it down and says when it is over', async () => {
    installFetch([stepRow(1, 'stabilise', '2026-12-22T17:30:00Z', { wait_hours: 24 })])
    const wrapper = await mountCard()

    expect(isOpen(wrapper, 'stabilise')).toBe(true)
    expect(text(wrapper, 'stabilise-countdown')).toBe('23 h 00 min')
    expect(text(wrapper, 'stabilise-done')).toContain('Stabilised')

    vi.setSystemTime(new Date('2026-12-23T17:31:00Z'))
    vi.advanceTimersByTime(1000)
    await nextTick()

    expect(wrapper.find('[data-testid="stabilise-countdown"]').exists()).toBe(false)
    expect(text(wrapper, 'stabilise-wait')).toContain('The wait is over: back-sweeten or package.')
    expect(badge(wrapper, 'stabilise')).toMatch(/^Done \d\d:\d\d$/)
  })

  it('takes the record back', async () => {
    const recorded = installFetch([stepRow(1, 'stabilise', '2026-12-22T17:30:00Z', { wait_hours: 24 })])
    const wrapper = await mountCard()

    await wrapper.get('[data-testid="stabilise-undo"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)).toEqual([
      { url: expect.stringMatching(/\/batches\/4\/steps\/1$/), method: 'DELETE', body: null },
    ])
    expect(badge(wrapper, 'stabilise')).toBe('optional')
    expect(wrapper.emitted('steps-changed')).toHaveLength(1)
  })

  it('shows a refused save and stays as it was', async () => {
    installFetch([], { status: 409, detail: 'This batch is archived.' })
    const wrapper = await mountCard()
    await open(wrapper, 'stabilise')

    await wrapper.get('[data-testid="stabilise-record"]').trigger('click')
    await flushPromises()

    expect(text(wrapper, 'stabilise-error')).toContain('This batch is archived.')
    expect(wrapper.find('[data-testid="stabilise-done"]').exists()).toBe(false)
    expect(wrapper.emitted('changed')).toBeUndefined()
  })
})

describe('Back-sweeten', () => {
  it('adds juice to the batch as a row of the stage Back-sweeten', async () => {
    const recorded = installFetch([])
    const wrapper = await mountCard()
    await open(wrapper, 'back_sweeten')

    expect(text(wrapper, 'back-sweeten-rows')).toContain('Nothing added yet.')
    await type(wrapper, 'back-sweeten-amount', '1')
    await wrapper.get('[data-testid="back-sweeten-add-button"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)).toEqual([
      {
        url: expect.stringMatching(/\/inventory\/fermentables$/),
        method: 'POST',
        body: {
          name: 'Apple juice',
          type: 'Juice',
          amount: 1,
          amount_is_weight: false,
          potential: 1.048,
          yield_: null,
          not_fermentable: false,
          stage: 'Back-sweeten',
          batch_id: 4,
        },
      },
    ])
    expect(wrapper.emitted('changed')).toHaveLength(1)
  })

  it('adds a sweetener the yeast leaves alone, by weight', async () => {
    const recorded = installFetch([])
    const wrapper = await mountCard()
    await open(wrapper, 'back_sweeten')

    await wrapper.get('[data-testid="back-sweeten-kind-sweetener"]').trigger('click')
    expect((wrapper.get('[data-testid="back-sweeten-name"]').element as HTMLInputElement).value).toBe('Xylitol')
    await type(wrapper, 'back-sweeten-amount', '0,2')
    await wrapper.get('[data-testid="back-sweeten-add-button"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)[0]!.body).toMatchObject({
      name: 'Xylitol', type: 'Sugar', amount: 0.2, amount_is_weight: true, not_fermentable: true,
      stage: 'Back-sweeten', batch_id: 4,
    })
  })

  it('writes sugar as fermentable, and ticks the box itself for a name it knows', async () => {
    const recorded = installFetch([])
    const wrapper = await mountCard()
    await open(wrapper, 'back_sweeten')

    await wrapper.get('[data-testid="back-sweeten-kind-sugar"]').trigger('click')
    await type(wrapper, 'back-sweeten-amount', '0.3')
    await wrapper.get('[data-testid="back-sweeten-add-button"]').trigger('click')
    await flushPromises()
    expect(writes(recorded)[0]!.body).toMatchObject({ name: 'Table sugar', not_fermentable: false, yield_: 100 })

    await type(wrapper, 'back-sweeten-name', 'Erythritol')
    await type(wrapper, 'back-sweeten-amount', '0.1')
    await wrapper.get('[data-testid="back-sweeten-add-button"]').trigger('click')
    await flushPromises()
    expect(writes(recorded)[1]!.body).toMatchObject({ name: 'Erythritol', not_fermentable: true })
  })

  it("lists the batch's own sweeteners, not its must, and takes one off again", async () => {
    const recorded = installFetch([])
    const wrapper = await mountCard({
      ...CIDER,
      inventory_fermentables: [...CIDER.inventory_fermentables, SWEET_JUICE, XYLITOL],
    })
    await open(wrapper, 'back_sweeten')

    const rows = text(wrapper, 'back-sweeten-rows')
    expect(rows).toContain('Apple juice fermentable, 1.0481 L')
    expect(rows).toContain('Xylitol the yeast leaves it alone0.2 kg')
    expect(rows).not.toContain('fresh-pressed')

    await wrapper.get('[data-testid="back-sweeten-remove-21"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)).toEqual([
      { url: expect.stringMatching(/\/inventory\/fermentables\/21$/), method: 'DELETE', body: null },
    ])
    expect(wrapper.emitted('changed')).toHaveLength(1)
  })

  it('records the gravity before and after and the volume it went into', async () => {
    const recorded = installFetch([])
    const wrapper = await mountCard()
    await open(wrapper, 'back_sweeten')

    // The volume starts on what the fermenter holds.
    expect((wrapper.get('[data-testid="back-sweeten-volume"]').element as HTMLInputElement).value).toBe('19')
    await type(wrapper, 'back-sweeten-before', '1.000')
    await type(wrapper, 'back-sweeten-after', '1,004')
    await wrapper.get('[data-testid="back-sweeten-record"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)).toEqual([
      {
        url: expect.stringMatching(/\/batches\/4\/steps$/),
        method: 'POST',
        body: {
          step_key: 'back_sweeten',
          done_at: NOW.toISOString(),
          volume_before_l: 19,
          gravity_before: 1,
          gravity_after: 1.004,
        },
      },
    ])
    expect(wrapper.emitted('steps-changed')).toHaveLength(1)
    expect(wrapper.emitted('changed')).toHaveLength(1)
    expect(text(wrapper, 'back-sweeten-done')).toContain('Back-sweetened')
  })

  it('changes the measurements of a record without moving its date', async () => {
    const recorded = installFetch([
      stepRow(3, 'back_sweeten', '2026-12-21T10:00:00Z', { volume_before_l: 19, gravity_before: 1.0, gravity_after: 1.004 }),
    ])
    const wrapper = await mountCard()
    await open(wrapper, 'back_sweeten')

    // Nothing changed yet: nothing to save.
    expect(wrapper.find('[data-testid="back-sweeten-save"]').exists()).toBe(false)
    await type(wrapper, 'back-sweeten-after', '1.006')
    await wrapper.get('[data-testid="back-sweeten-save"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)).toEqual([
      {
        url: expect.stringMatching(/\/batches\/4\/steps$/),
        method: 'POST',
        body: { step_key: 'back_sweeten', volume_before_l: 19, gravity_before: 1, gravity_after: 1.006 },
      },
    ])
  })

  it('refuses a gravity that is not one, before anything is sent', async () => {
    const recorded = installFetch([])
    const wrapper = await mountCard()
    await open(wrapper, 'back_sweeten')

    await type(wrapper, 'back-sweeten-before', '1004')
    expect(wrapper.get('[data-testid="back-sweeten-record"]').attributes('disabled')).toBeDefined()
    await wrapper.get('[data-testid="back-sweeten-record"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)).toEqual([])
  })

  it('shows the fermented and the final ABV the server worked out', async () => {
    installFetch([
      stepRow(3, 'back_sweeten', '2026-12-21T10:00:00Z', { volume_before_l: 19, gravity_before: 1.0, gravity_after: 1.004 }),
    ])
    const wrapper = await mountCard({
      ...CIDER,
      inventory_fermentables: [...CIDER.inventory_fermentables, SWEET_JUICE],
      finishing: finishing({
        back_sweetened: true, gravity_before: 1.0, gravity_after: 1.004, volume_added_l: 1,
        fermented_abv: 6.56, final_abv: 6.23,
      }),
    })
    await open(wrapper, 'back_sweeten')

    expect(text(wrapper, 'back-sweeten-abv')).toBe(
      'Fermented ABV 6.6 %, final ABV 6.2 % (thinned by the 1 L added)'
    )
  })

  it('warns that the yeast can start again, on the card and beside its name', async () => {
    installFetch([])
    const wrapper = await mountCard({
      ...CIDER,
      inventory_fermentables: [...CIDER.inventory_fermentables, SWEET_JUICE],
      finishing: finishing({ volume_added_l: 1, refermentation_risk: true, warning: WARNING }),
    })

    expect(badge(wrapper, 'back_sweeten')).toBe('can ferment again')
    await open(wrapper, 'back_sweeten')
    expect(text(wrapper, 'back-sweeten-warning')).toBe(WARNING)
  })

  it('has no warning for a stabilised cider', async () => {
    installFetch([stepRow(1, 'stabilise', '2026-12-20T17:30:00Z', { wait_hours: 24 })])
    const wrapper = await mountCard({
      ...CIDER,
      inventory_fermentables: [...CIDER.inventory_fermentables, SWEET_JUICE],
      finishing: finishing({ stabilised: true, volume_added_l: 1 }),
    })
    await open(wrapper, 'back_sweeten')

    expect(wrapper.find('[data-testid="back-sweeten-warning"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="back-sweeten-wait"]').exists()).toBe(false)
  })

  it('says the stabiliser wait still runs', async () => {
    installFetch([stepRow(1, 'stabilise', '2026-12-22T17:30:00Z', { wait_hours: 24 })])
    const wrapper = await mountCard()
    await open(wrapper, 'back_sweeten')

    expect(text(wrapper, 'back-sweeten-wait')).toContain('23 h 00 min left')
  })
})

describe('the helper', () => {
  let recorded: Recorded[] = []
  async function openHelper(batch: Record<string, unknown> = CIDER) {
    recorded = installFetch([])
    const wrapper = await mountCard(batch)
    await open(wrapper, 'back_sweeten')
    await wrapper.get('[data-testid="back-sweeten-helper-toggle"]').trigger('click')
    return wrapper
  }
  /** Past the debounce, and the answer in. */
  async function answered() {
    await new Promise((resolve) => setTimeout(resolve, CALCULATOR_DEBOUNCE_MS + 30))
    await flushPromises()
  }
  const asked = () => recorded.filter((r) => apiPath(r.url) === '/calculators/back-sweeten')

  it('asks the calculator for a target gravity and hands the answer to the form', async () => {
    const wrapper = await openHelper()
    await type(wrapper, 'back-sweeten-before', '1.000')
    await type(wrapper, 'back-sweeten-target', '1.006')
    await answered()

    // 19 L at 1.000, the 1.048 juice, the batch's OG: the contract's own case.
    expect(asked().at(-1)!.body).toEqual({
      volume_l: 19, gravity: 1, juice_gravity: 1.048, original_gravity: 1.05, target_gravity: 1.006,
    })
    expect(text(wrapper, 'back-sweeten-helper-result')).toContain(
      '2.71 L of juice: the gravity lands at 1.006, the ABV at 5.7 %.'
    )
    await wrapper.get('[data-testid="back-sweeten-helper-use"]').trigger('click')
    expect((wrapper.get('[data-testid="back-sweeten-amount"]').element as HTMLInputElement).value).toBe('2.71')
  })

  it('asks for a target ABV', async () => {
    const wrapper = await openHelper()
    await type(wrapper, 'back-sweeten-before', '1.000')
    await wrapper.get('[data-testid="back-sweeten-target-abv"]').trigger('click')
    await type(wrapper, 'back-sweeten-target', '6')
    await answered()

    expect(asked().at(-1)!.body).toEqual({
      volume_l: 19, gravity: 1, juice_gravity: 1.048, original_gravity: 1.05, target_abv: 6,
    })
    expect(text(wrapper, 'back-sweeten-helper-result')).toContain('1.78 L of juice')
    expect(text(wrapper, 'back-sweeten-helper-result')).toContain('the ABV at 6.0 %')
  })

  it('answers a gravity target without an OG, and says nothing of the ABV', async () => {
    const wrapper = await openHelper({ ...CIDER, measured_og: null })
    await type(wrapper, 'back-sweeten-before', '1.000')
    await type(wrapper, 'back-sweeten-target', '1.004')
    await answered()

    expect(asked().at(-1)!.body).toEqual({
      volume_l: 19, gravity: 1, juice_gravity: 1.048, target_gravity: 1.004,
    })
    expect(text(wrapper, 'back-sweeten-helper-result')).toBe(
      '1.73 L of juice: the gravity lands at 1.004. Use this amount'
    )
  })

  it('names the box it still needs, and asks nothing meanwhile', async () => {
    const wrapper = await openHelper({ ...CIDER, measured_og: null })
    await type(wrapper, 'back-sweeten-target', '1.004')
    expect(text(wrapper, 'back-sweeten-helper-problem')).toBe('Fill in the gravity before, below.')

    await type(wrapper, 'back-sweeten-before', '1.000')
    await type(wrapper, 'back-sweeten-target', '1004')
    expect(text(wrapper, 'back-sweeten-helper-problem')).toBe('A gravity is a number like 1.006.')

    await wrapper.get('[data-testid="back-sweeten-target-abv"]').trigger('click')
    await type(wrapper, 'back-sweeten-target', '6')
    expect(text(wrapper, 'back-sweeten-helper-problem')).toContain('needs the measured OG')
    await answered()
    expect(asked()).toEqual([])
  })

  it('says what the server says when no amount of juice gets there', async () => {
    const wrapper = await openHelper()
    await type(wrapper, 'back-sweeten-before', '1.000')
    await type(wrapper, 'back-sweeten-target', '1.006')
    await answered()
    expect(wrapper.find('[data-testid="back-sweeten-helper-result"]').exists()).toBe(true)

    // The answer before is about boxes since changed: it goes, the reason shows.
    refusal.current = 'The juice is not sweeter than the target: no amount of it gets there.'
    await type(wrapper, 'back-sweeten-target', '1.060')
    await answered()

    expect(asked().at(-1)!.body).toMatchObject({ target_gravity: 1.06 })
    expect(text(wrapper, 'back-sweeten-helper-problem')).toBe(refusal.current)
    expect(wrapper.find('[data-testid="back-sweeten-helper-result"]').exists()).toBe(false)
  })
})

describe('a viewer', () => {
  it('reads what was done and can change none of it', async () => {
    const recorded = installFetch([
      stepRow(1, 'stabilise', '2026-12-20T17:30:00Z', { wait_hours: 24 }),
      stepRow(3, 'back_sweeten', '2026-12-21T19:00:00Z', { volume_before_l: 19, gravity_before: 1.0, gravity_after: 1.004 }),
    ])
    const wrapper = await mountCard(
      { ...CIDER, inventory_fermentables: [...CIDER.inventory_fermentables, SWEET_JUICE] },
      { readOnly: true }
    )
    await open(wrapper, 'stabilise')
    await open(wrapper, 'back_sweeten')

    expect(text(wrapper, 'back-sweeten-measurements')).toBe(
      'Volume before 19 L, gravity before 1.000, after 1.004.'
    )
    for (const gone of [
      'stabilise-undo', 'stabiliser-sorbate', 'back-sweeten-add', 'back-sweeten-undo',
      'back-sweeten-remove-21', 'back-sweeten-record', 'back-sweeten-save', 'back-sweeten-volume',
    ]) {
      expect(wrapper.find(`[data-testid="${gone}"]`).exists()).toBe(false)
    }
    expect(writes(recorded)).toEqual([])
  })
})
