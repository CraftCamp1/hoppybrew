/**
 * The measurements inside the brew-day steps (#457, round 6): a spill on the
 * Mashing card, the pre-boil gravity on Boil, what stayed in the kettle and
 * the OG on Chilling -- each saved alone through the same PUT as the
 * volumes, and each save noting its time of day in the brew day's state.
 *
 * Helpers as in `BrewDayWorkflowVolumes.spec.ts`: the real `createAuthFetch`,
 * `useApi` and `useBatches`, so each body asserted is the one that goes out.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'
import { createAuthFetch } from '@/lib/authFetch'
import BrewDayWorkflow from '@/components/batch/BrewDayWorkflow.vue'

interface Recorded {
  url: string
  method: string
  body: Record<string, any> | null
}

function installFetch(handler: (r: Recorded) => { status: number; body?: unknown }) {
  const recorded: Recorded[] = []
  const baseFetch = vi.fn(async (input: any, init: RequestInit = {}) => {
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
      text: async () => JSON.stringify(r.body ?? {}),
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

const NOTHING_MEASURED = {
  id: 34,
  batch_name: 'Volumes Test',
  status: 'brewing',
  mash_profile_id: null,
  equipment_id: null,
  target_water_profile_id: null,
  recipe: { id: 9, name: 'Sixty Minute Boil', boil_time: 60 },
  inventory_fermentables: [],
  inventory_hops: [],
  inventory_miscs: [],
  inventory_yeasts: [],
  brew_day_state: {},
  water_in_volume_l: null,
  pre_boil_volume_l: null,
  post_boil_volume_l: null,
  fermenter_volume_l: null,
  packaged_volume_l: null,
}

const held: { current?: VueWrapper<any> } = {}

async function mountWorkflow(batch: Record<string, unknown>) {
  const wrapper = mount(BrewDayWorkflow, {
    props: { batch },
    global: {
      stubs: {
        Icon: true,
        BatchProfileTemperatureChart: true,
        Checkbox: true,
        Textarea: true,
      },
    },
  })
  held.current = wrapper
  await flushPromises()
  return wrapper
}

/** Open one phase card (the page opens only the phase in progress). */
async function openPhase(wrapper: VueWrapper<any>, label: string) {
  const header = wrapper.findAll('button').find((b) => b.text().trim() === label)
  if (!header) throw new Error(`no ${label} header`)
  if (!header.find('.rotate-180').exists()) {
    await header.trigger('click')
    await nextTick()
  }
}

/** The phase card that holds a prompt, by its header label. */
function cardOf(wrapper: VueWrapper<any>, key: string): string | undefined {
  const prompt = wrapper.find(`[data-testid="brewday-volume-${key}"]`)
  if (!prompt.exists()) return undefined
  let el: HTMLElement | null = prompt.element as HTMLElement
  while (el && !el.querySelector(':scope > button')) el = el.parentElement
  return el?.querySelector(':scope > button')?.textContent?.trim()
}

const input = (wrapper: VueWrapper<any>, key: string) =>
  wrapper.find(`[data-testid="brewday-volume-input-${key}"]`)
const saveButton = (wrapper: VueWrapper<any>, key: string) =>
  wrapper.find(`[data-testid="brewday-volume-save-${key}"]`)
const recordedLine = (wrapper: VueWrapper<any>, key: string) =>
  wrapper.find(`[data-testid="brewday-volume-recorded-${key}"]`).text()

describe('BrewDayWorkflow: inside the steps', () => {
  beforeEach(() => {
    ;(globalThis as any).clearNuxtState?.()
    ;(globalThis as any).useNuxtApp = vi.fn(() => ({ $toast: { info: vi.fn() } }))
    ;(globalThis as any).useApiConfig = vi.fn(() => ({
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

  it('asks for each on the card where it is measured', async () => {
    installFetch(() => ({ status: 200, body: {} }))
    const wrapper = await mountWorkflow(NOTHING_MEASURED)
    for (const label of ['Mashing', 'Boil', 'Chilling']) await openPhase(wrapper, label)

    expect(cardOf(wrapper, 'spilled_volume_l')).toBe('Mashing')
    expect(cardOf(wrapper, 'pre_boil_gravity')).toBe('Boil')
    expect(cardOf(wrapper, 'kettle_left_volume_l')).toBe('Chilling')
    expect(cardOf(wrapper, 'measured_og')).toBe('Chilling')
    for (const key of ['spilled_volume_l', 'pre_boil_gravity', 'kettle_left_volume_l', 'measured_og']) {
      expect(recordedLine(wrapper, key)).toBe('not recorded')
      expect(input(wrapper, key).attributes('inputmode')).toBe('decimal')
    }
  })

  it('sends a spill from the Mashing card with its step', async () => {
    const recorded = installFetch((r) =>
      r.method === 'PUT' && r.body && 'spilled_volume_l' in r.body
        ? { status: 200, body: { ...NOTHING_MEASURED, ...r.body } }
        : { status: 200, body: {} }
    )
    const wrapper = await mountWorkflow(NOTHING_MEASURED)
    await openPhase(wrapper, 'Mashing')

    await input(wrapper, 'spilled_volume_l').setValue('0,5')
    await saveButton(wrapper, 'spilled_volume_l').trigger('click')
    await flushPromises()

    const puts = recorded.filter((r) => r.method === 'PUT' && r.body && 'spilled_volume_l' in r.body)
    expect(puts.map((p) => p.body)).toEqual([{ spilled_volume_l: 0.5, spilled_step: 'mash' }])
    expect(recordedLine(wrapper, 'spilled_volume_l')).toMatch(/^Recorded: 0.5 L/)
  })

  it('reads a gravity as a specific gravity and refuses points', async () => {
    const recorded = installFetch((r) =>
      r.method === 'PUT' && r.body && 'pre_boil_gravity' in r.body
        ? { status: 200, body: { ...NOTHING_MEASURED, ...r.body } }
        : { status: 200, body: {} }
    )
    const wrapper = await mountWorkflow(NOTHING_MEASURED)
    await openPhase(wrapper, 'Boil')

    await input(wrapper, 'pre_boil_gravity').setValue('46')
    await saveButton(wrapper, 'pre_boil_gravity').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="brewday-volume-error-pre_boil_gravity"]').text()).toContain('1.046')

    await input(wrapper, 'pre_boil_gravity').setValue('1,046')
    await saveButton(wrapper, 'pre_boil_gravity').trigger('click')
    await flushPromises()

    const puts = recorded.filter((r) => r.method === 'PUT' && r.body && 'pre_boil_gravity' in r.body)
    expect(puts.map((p) => p.body)).toEqual([{ pre_boil_gravity: 1.046 }])
    expect(recordedLine(wrapper, 'pre_boil_gravity')).toMatch(/^Recorded: 1.046/)
  })

  it('notes the time of day of a save in the brew day state, and drops it when cleared', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-12-06T10:05:00Z'))
    const recorded = installFetch((r) =>
      r.method === 'PUT' && r.body && 'fermenter_volume_l' in r.body
        ? { status: 200, body: { ...NOTHING_MEASURED, ...r.body } }
        : { status: 200, body: {} }
    )
    const wrapper = await mountWorkflow(NOTHING_MEASURED)
    await openPhase(wrapper, 'Chilling')

    await input(wrapper, 'fermenter_volume_l').setValue('23')
    await saveButton(wrapper, 'fermenter_volume_l').trigger('click')
    await flushPromises()
    // The brew day's own debounced save carries the time.
    await new Promise((resolve) => setTimeout(resolve, 700))
    await flushPromises()

    const stateSaves = recorded.filter((r) => r.method === 'PUT' && r.body && 'brew_day_state' in r.body)
    expect(stateSaves.at(-1)?.body?.brew_day_state.volumesRecordedAt).toEqual({
      fermenter_volume_l: '2026-12-06T10:05:00.000Z',
    })
    expect(recordedLine(wrapper, 'fermenter_volume_l')).toMatch(/^Recorded: 23 L · at \d\d:05$/)

    await input(wrapper, 'fermenter_volume_l').setValue('')
    await saveButton(wrapper, 'fermenter_volume_l').trigger('click')
    await flushPromises()
    await new Promise((resolve) => setTimeout(resolve, 700))
    await flushPromises()

    const after = recorded.filter((r) => r.method === 'PUT' && r.body && 'brew_day_state' in r.body)
    expect(after.at(-1)?.body?.brew_day_state.volumesRecordedAt).toEqual({})
    vi.useRealTimers()
  })
})
