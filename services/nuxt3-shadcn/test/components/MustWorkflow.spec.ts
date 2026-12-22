/**
 * The brewing phase of a cider batch: "Must" (docs/beverage-types.md).
 *
 * Four cards from the cider definition's steps. This holds what each one
 * sends -- a step done is a `POST /batches/{id}/steps`, a record taken back
 * a `DELETE`, Campden added on the day a batch misc row -- and what the page
 * says about the wait between treating the must and pitching.
 *
 * The requests go through the real `createAuthFetch`, `useApi` and
 * `useInventory`, as in `BrewDayWorkflowVolumes.spec.ts`, so the bodies
 * asserted are the ones that would really go out.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'

import MustWorkflow from '@/components/batch/must/MustWorkflow.vue'
import { createAuthFetch } from '@/lib/authFetch'
import { PRESERVATIVE_WARNING } from '@/lib/must'
import { specGlobals } from '../utils/specGlobals'

interface Recorded {
  url: string
  method: string
  body: Record<string, any> | null
}

const NOW = new Date('2026-12-22T18:30:00Z')
const HOUR = 3600 * 1000

/** A step record as the server answers it. */
function stepRow(id: number, key: string, doneAt: string, waitHours: number | null = null) {
  return {
    id,
    batch_id: 4,
    step_key: key,
    done_at: doneAt,
    wait_hours: waitHours,
    wait_until: waitHours ? new Date(new Date(doneAt).getTime() + waitHours * HOUR).toISOString() : null,
    volume_before_l: null,
    gravity_before: null,
    gravity_after: null,
    notes: null,
    task_id: waitHours ? 31 : null,
    created_at: doneAt,
    updated_at: doneAt,
  }
}

/** The server's side of `/batches/4/steps`, kept in `rows`. */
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
    if (entry.method !== 'GET' && refuse) return answer(refuse.status, { detail: refuse.detail })
    if (/\/batches\/4\/steps$/.test(entry.url)) {
      if (entry.method === 'GET') return answer(200, rows)
      const existing = rows.find((row) => row.step_key === entry.body!.step_key)
      const saved = stepRow(existing?.id ?? rows.length + 1, entry.body!.step_key, entry.body!.done_at, entry.body!.wait_hours ?? null)
      if (existing) rows.splice(rows.indexOf(existing), 1, saved)
      else rows.push(saved)
      return answer(existing ? 200 : 201, saved)
    }
    const removed = /\/batches\/4\/steps\/(\d+)$/.exec(entry.url)
    if (removed && entry.method === 'DELETE') {
      rows.splice(rows.findIndex((row) => row.id === Number(removed[1])), 1)
      return answer(204)
    }
    return answer(200, {})
  })
  vi.stubGlobal(
    'fetch',
    createAuthFetch({ baseFetch: baseFetch as unknown as typeof fetch, apiBase: '/api', onUnauthorized: vi.fn() })
  )
  return recorded
}

const CIDER = {
  id: 4,
  batch_name: 'Dry House Cider #2',
  status: 'brewing',
  beverage_type: 'cider',
  batch_size: 20,
  fermenter_volume_l: null as number | null,
  measured_og: null as number | null,
  brew_day_state: {},
  inventory_fermentables: [
    { id: 1, name: 'Apple juice, fresh-pressed', amount: 17, amount_is_weight: false, potential: 1.05 },
    {
      id: 2, name: 'Supermarket apple juice', amount: 3, amount_is_weight: false, potential: 1.046,
      pasteurised: true, has_preservatives: true,
    },
    { id: 3, name: 'Table sugar', amount: 0.5, amount_is_weight: true, yield_: 100 },
  ],
  inventory_hops: [] as unknown[],
  inventory_miscs: [
    { id: 8, name: 'Yeast nutrient (for juice)', use: 'Must', amount: 5, unit: 'g', display_amount: '5 g' },
    { id: 9, name: 'Sorbate', use: 'Bottling', amount: 4, unit: 'g' },
  ],
  inventory_yeasts: [{ id: 5, name: 'Cider yeast (M02)', type: 'Wine', form: 'Dry' }],
}

const held: { current?: VueWrapper } = {}

async function mountWorkflow(batch: Record<string, unknown> = CIDER, props: Record<string, unknown> = {}) {
  const wrapper = mount(MustWorkflow, {
    props: { batch, ...props } as never,
    global: { stubs: { Icon: true, Checkbox: true } },
  })
  held.current = wrapper
  await flushPromises()
  return wrapper
}

const card = (wrapper: VueWrapper, key: string) => wrapper.get(`[data-testid="must-step-${key}"]`)
const isOpen = (wrapper: VueWrapper, key: string) => card(wrapper, key).find('.border-t').exists()
async function open(wrapper: VueWrapper, key: string) {
  if (isOpen(wrapper, key)) return
  await card(wrapper, key).get('button').trigger('click')
  await nextTick()
}
const badge = (wrapper: VueWrapper, key: string) =>
  wrapper.find(`[data-testid="must-step-badge-${key}"]`)
const writes = (recorded: Recorded[]) => recorded.filter((r) => r.method !== 'GET')

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(NOW)
  specGlobals.clearNuxtState?.()
  specGlobals.useNuxtApp = vi.fn(() => ({ $toast: { info: vi.fn() } }))
  // The brew day's volume prompt saves through the auto-imported one.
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
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('the cards', () => {
  it("are the cider definition's brewing steps, in order, with the first one open", async () => {
    const recorded = installFetch([])
    const wrapper = await mountWorkflow()

    expect(recorded[0]).toMatchObject({ method: 'GET', url: expect.stringMatching(/\/batches\/4\/steps$/) })
    const labels = wrapper.findAll('[data-testid^="must-step-"]')
      .filter((el) => !el.attributes('data-testid')!.startsWith('must-step-badge-'))
      .map((el) => el.get('button').text().replace(/\s+/g, ' ').trim())
    expect(labels).toEqual(['Prepare must', 'Treat mustoptional', 'Pitch yeast', 'Cleaning'])
    expect(badge(wrapper, 'treat_must').text()).toBe('optional')
    expect(isOpen(wrapper, 'prepare_must')).toBe(true)
    expect(isOpen(wrapper, 'treat_must')).toBe(false)
    // None of the brew day's cards.
    for (const beer of ['Mashing', 'Boil', 'Chilling', 'Initialization']) {
      expect(wrapper.text()).not.toContain(beer)
    }
  })

  it('opens the step the day has reached when it is loaded again', async () => {
    installFetch([stepRow(1, 'prepare_must', '2026-12-22T17:00:00Z')])
    const wrapper = await mountWorkflow()

    expect(isOpen(wrapper, 'prepare_must')).toBe(false)
    expect(isOpen(wrapper, 'treat_must')).toBe(true)
    expect(badge(wrapper, 'prepare_must').text()).toMatch(/^Done \d\d:\d\d$/)
  })

  it('goes past the optional treatment once the yeast is pitched', async () => {
    installFetch([
      stepRow(1, 'prepare_must', '2026-12-22T17:00:00Z'),
      stepRow(2, 'pitch', '2026-12-22T17:30:00Z'),
    ])
    const wrapper = await mountWorkflow()

    expect(isOpen(wrapper, 'treat_must')).toBe(false)
    expect(isOpen(wrapper, 'cleaning')).toBe(true)
    expect(badge(wrapper, 'treat_must').text()).toBe('optional')
  })

  it('says so when the steps cannot be read', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({
      ok: false, status: 500, statusText: 'Error', json: async () => ({}), text: async () => '{}',
    })))
    const wrapper = await mountWorkflow()

    expect(wrapper.get('[data-testid="must-steps-error"]').text()).not.toBe('')
    expect(wrapper.findAll('[data-testid^="must-step-"]').length).toBeGreaterThan(0)
  })
})

describe('Prepare must', () => {
  it("lists the batch's juice and sugars and warns about the juice with a preservative", async () => {
    installFetch([])
    const wrapper = await mountWorkflow()

    const bill = wrapper.get('[data-testid="must-bill"]').text().replace(/\s+/g, ' ')
    expect(bill).toContain('Apple juice, fresh-pressed · SG 1.05017 L')
    expect(bill).toContain('Supermarket apple juice · SG 1.046 · pasteurised3 L')
    expect(bill).toContain('Table sugar · 100% sugar0.5 kg')
    const warning = wrapper.get('[data-testid="must-preservative-warning"]')
    expect(warning.text()).toContain('Supermarket apple juice')
    expect(warning.text()).toContain(PRESERVATIVE_WARNING)
    expect(warning.text()).not.toContain('fresh-pressed')
  })

  it('has no warning when no juice lists a preservative', async () => {
    installFetch([])
    const wrapper = await mountWorkflow({
      ...CIDER,
      inventory_fermentables: CIDER.inventory_fermentables.filter((row) => !row.has_preservatives),
    })

    expect(wrapper.find('[data-testid="must-preservative-warning"]').exists()).toBe(false)
  })

  it('asks for the volume and the OG, each saved into its own batch column', async () => {
    const recorded = installFetch([])
    const wrapper = await mountWorkflow()

    await wrapper.get('[data-testid="brewday-volume-input-fermenter_volume_l"]').setValue('20.5')
    await wrapper.get('[data-testid="brewday-volume-save-fermenter_volume_l"]').trigger('click')
    await flushPromises()
    await wrapper.get('[data-testid="brewday-volume-input-measured_og"]').setValue('1.058')
    await wrapper.get('[data-testid="brewday-volume-save-measured_og"]').trigger('click')
    await flushPromises()

    const puts = recorded.filter((r) => r.method === 'PUT' && /\/batches\/4$/.test(r.url))
    expect(puts.map((r) => r.body)).toEqual([{ fermenter_volume_l: 20.5 }, { measured_og: 1.058 }])
  })

  it('records the step with the moment, and moves on to the next card', async () => {
    const recorded = installFetch([])
    const wrapper = await mountWorkflow()

    await wrapper.get('[data-testid="must-prepare-record"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)).toEqual([
      {
        method: 'POST',
        url: expect.stringMatching(/\/batches\/4\/steps$/),
        body: { step_key: 'prepare_must', done_at: NOW.toISOString() },
      },
    ])
    expect(wrapper.emitted('steps-changed')).toHaveLength(1)
    expect(isOpen(wrapper, 'prepare_must')).toBe(false)
    expect(isOpen(wrapper, 'treat_must')).toBe(true)
  })

  it('takes the record back with a DELETE', async () => {
    const recorded = installFetch([stepRow(7, 'prepare_must', '2026-12-22T17:00:00Z')])
    const wrapper = await mountWorkflow()
    await open(wrapper, 'prepare_must')
    expect(wrapper.get('[data-testid="must-prepare-done"]').text()).toContain('Must ready')

    await wrapper.get('[data-testid="must-prepare-undo"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)).toEqual([
      { method: 'DELETE', url: expect.stringMatching(/\/batches\/4\/steps\/7$/), body: null },
    ])
    expect(wrapper.find('[data-testid="must-prepare-done"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="must-prepare-record"]').exists()).toBe(true)
    expect(wrapper.emitted('steps-changed')).toHaveLength(1)
  })

  it('shows why a refused step was not saved, and keeps the button', async () => {
    installFetch([], { status: 409, detail: 'The batch is archived.' })
    const wrapper = await mountWorkflow()

    await wrapper.get('[data-testid="must-prepare-record"]').trigger('click')
    await flushPromises()

    expect(wrapper.get('[data-testid="must-prepare-error"]').text()).toContain('The batch is archived.')
    expect(wrapper.find('[data-testid="must-prepare-record"]').exists()).toBe(true)
    expect(wrapper.emitted('steps-changed')).toBeUndefined()
  })
})

describe('Treat must', () => {
  const prepared = () => [stepRow(1, 'prepare_must', '2026-12-22T17:00:00Z')]

  it("lists the batch's additives for the must, not the ones for later", async () => {
    installFetch(prepared())
    const wrapper = await mountWorkflow()

    const additives = wrapper.get('[data-testid="must-additives"]').text()
    expect(additives).toContain('Yeast nutrient (for juice)')
    expect(additives).toContain('5 g')
    expect(additives).not.toContain('Sorbate')
  })

  it('adds Campden as a row of the batch, dosed for the litres of must', async () => {
    const recorded = installFetch(prepared())
    const wrapper = await mountWorkflow({ ...CIDER, fermenter_volume_l: 20.5 })

    const amount = wrapper.get('#must-treatment-campden').element as HTMLInputElement
    expect(amount.value).toBe('2.1')
    await wrapper.get('[data-testid="must-treatment-add-campden"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)).toEqual([
      {
        method: 'POST',
        url: expect.stringMatching(/\/inventory\/miscs$/),
        body: {
          name: 'Campden (potassium metabisulphite, E224)',
          type: 'Stabiliser',
          use: 'Must',
          amount: 2.1,
          amount_is_weight: true,
          display_amount: '2.1 g',
          batch_id: 4,
        },
      },
    ])
    expect(wrapper.emitted('refetch')).toHaveLength(1)
  })

  it('doses from the juice rows when the must was not measured', async () => {
    installFetch(prepared())
    const wrapper = await mountWorkflow()

    // 17 L + 3 L of juice, 0.1 g/L.
    expect((wrapper.get('#must-treatment-campden').element as HTMLInputElement).value).toBe('2')
  })

  it('does not offer a treatment the batch already holds', async () => {
    installFetch(prepared())
    const wrapper = await mountWorkflow({
      ...CIDER,
      inventory_miscs: [{ id: 3, name: 'Campden tablets', use: 'Must', amount: 4, unit: 'items' }],
    })

    expect(wrapper.find('[data-testid="must-treatment-campden"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="must-treatment-pectic"]').exists()).toBe(true)
  })

  it('records the treatment with the 24 hour wait and the day it ends, then counts down', async () => {
    const recorded = installFetch(prepared())
    const wrapper = await mountWorkflow()
    expect((wrapper.get('[data-testid="must-treat-wait-hours"]').element as HTMLInputElement).value).toBe('24')

    await wrapper.get('[data-testid="must-treat-record"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)).toEqual([
      {
        method: 'POST',
        url: expect.stringMatching(/\/batches\/4\/steps$/),
        body: { step_key: 'treat_must', done_at: NOW.toISOString(), wait_hours: 24, wait_ends_on: '2026-12-23' },
      },
    ])
    expect(wrapper.emitted('steps-changed')).toHaveLength(1)
    // The card stays open on its countdown; the header carries it too.
    expect(isOpen(wrapper, 'treat_must')).toBe(true)
    expect(wrapper.get('[data-testid="must-treat-countdown"]').text()).toBe('24 h 00 min')
    expect(badge(wrapper, 'treat_must').text()).toBe('24 h 00 min')
    expect(wrapper.get('[data-testid="must-treat-wait"]').text()).toContain('The Brew Schedule has a task for that day')

    // The clock runs.
    vi.advanceTimersByTime(90 * 60 * 1000)
    await nextTick()
    expect(wrapper.get('[data-testid="must-treat-countdown"]').text()).toBe('22 h 30 min')
  })

  it('records no wait when the box says 0', async () => {
    const recorded = installFetch(prepared())
    const wrapper = await mountWorkflow()

    await wrapper.get('[data-testid="must-treat-wait-hours"]').setValue('0')
    expect(wrapper.get('[data-testid="must-treat-record"]').text()).toBe('Must treated')
    await wrapper.get('[data-testid="must-treat-record"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)[0].body).toEqual({
      step_key: 'treat_must', done_at: NOW.toISOString(), wait_hours: 0, wait_ends_on: null,
    })
    expect(wrapper.find('[data-testid="must-treat-wait"]').exists()).toBe(false)
    expect(isOpen(wrapper, 'pitch')).toBe(true)
  })

  it('refuses a wait that is not a number of hours from 0 to 720', async () => {
    const recorded = installFetch(prepared())
    const wrapper = await mountWorkflow()

    for (const bad of ['a day', '-1', '721']) {
      await wrapper.get('[data-testid="must-treat-wait-hours"]').setValue(bad)
      expect(wrapper.get('[data-testid="must-treat-record"]').attributes('disabled')).toBeDefined()
      expect(wrapper.text()).toContain('A wait is a number of hours from 0 to 720.')
    }
    expect(writes(recorded)).toEqual([])
  })

  it('says the wait is over once it is', async () => {
    installFetch([...prepared(), stepRow(2, 'treat_must', '2026-12-21T17:00:00Z', 24)])
    const wrapper = await mountWorkflow()
    await open(wrapper, 'treat_must')

    expect(wrapper.find('[data-testid="must-treat-countdown"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="must-treat-wait"]').text()).toContain('The wait is over: pitch the yeast.')
    expect(badge(wrapper, 'treat_must').text()).toMatch(/^Done /)
    // And the day has moved on to the yeast.
    expect(isOpen(wrapper, 'pitch')).toBe(true)
  })
})

describe('Pitch yeast', () => {
  const waiting = () => [
    stepRow(1, 'prepare_must', '2026-12-22T17:00:00Z'),
    stepRow(2, 'treat_must', '2026-12-22T17:30:00Z', 24),
  ]

  it('warns while the wait after the Campden is running, and still lets the yeast in', async () => {
    const recorded = installFetch(waiting())
    const wrapper = await mountWorkflow()
    // Loaded mid-wait, the page opens on the countdown.
    expect(isOpen(wrapper, 'treat_must')).toBe(true)
    await open(wrapper, 'pitch')

    expect(wrapper.get('[data-testid="must-yeast"]').text()).toContain('Cider yeast (M02)')
    const warning = wrapper.get('[data-testid="must-pitch-wait-warning"]').text()
    expect(warning).toContain('The wait after treating the must is not over: 23 h 00 min to go')
    expect(warning).toContain('holds your yeast back')
    const button = wrapper.get('[data-testid="must-pitch-record"]')
    expect(button.text()).toBe('Yeast pitched anyway')

    await button.trigger('click')
    await flushPromises()

    expect(writes(recorded)).toEqual([
      {
        method: 'POST',
        url: expect.stringMatching(/\/batches\/4\/steps$/),
        body: { step_key: 'pitch', done_at: NOW.toISOString() },
      },
    ])
    expect(wrapper.find('[data-testid="must-pitch-wait-warning"]').exists()).toBe(false)
  })

  it('has no warning once the wait is over, or when the must was never treated', async () => {
    installFetch([stepRow(1, 'prepare_must', '2026-12-22T17:00:00Z'), stepRow(2, 'treat_must', '2026-12-21T12:00:00Z', 24)])
    const waited = await mountWorkflow()
    await open(waited, 'pitch')
    expect(waited.find('[data-testid="must-pitch-wait-warning"]').exists()).toBe(false)
    expect(waited.get('[data-testid="must-pitch-record"]').text()).toBe('Yeast pitched')
    waited.unmount()

    installFetch([])
    const untreated = await mountWorkflow()
    await open(untreated, 'pitch')
    expect(untreated.find('[data-testid="must-pitch-wait-warning"]').exists()).toBe(false)
  })

  it('shows the pitch and how to take it back', async () => {
    const recorded = installFetch([...waiting(), stepRow(3, 'pitch', '2026-12-22T18:00:00Z')])
    const wrapper = await mountWorkflow()
    await open(wrapper, 'pitch')

    expect(wrapper.get('[data-testid="must-pitch-done"]').text()).toContain('Pitched')
    expect(wrapper.text()).toContain('Start Fermentation below when the airlock is on')
    await wrapper.get('[data-testid="must-pitch-undo"]').trigger('click')
    await flushPromises()

    expect(writes(recorded).map((r) => [r.method, r.url.replace(/^.*\/batches/, '/batches')])).toEqual([
      ['DELETE', '/batches/4/steps/3'],
    ])
  })
})

describe('Cleaning', () => {
  it("has the cider's own list, not the brew day's", async () => {
    installFetch([])
    const wrapper = await mountWorkflow()
    await open(wrapper, 'cleaning')

    const text = card(wrapper, 'cleaning').text()
    expect(text).toContain('Rinse the press, juicer or buckets before the juice dries on')
    expect(text).toContain('Wipe up spilled juice')
    expect(text).not.toMatch(/kettle|mash|wort/i)
  })
})

describe('a viewer', () => {
  it('sees the steps and what was recorded, with nothing to record or take back', async () => {
    const recorded = installFetch([stepRow(1, 'prepare_must', '2026-12-22T17:00:00Z')])
    const wrapper = await mountWorkflow(CIDER, { readOnly: true })
    for (const key of ['prepare_must', 'treat_must', 'pitch']) await open(wrapper, key)

    expect(wrapper.get('[data-testid="must-prepare-done"]').text()).toContain('Must ready')
    for (const control of [
      'must-prepare-undo', 'must-treat-record', 'must-treatment-add-campden', 'must-pitch-record',
    ]) {
      expect(wrapper.find(`[data-testid="${control}"]`).exists()).toBe(false)
    }
    expect(wrapper.text()).toContain('The must was not treated.')
    expect(writes(recorded)).toEqual([])
  })
})
