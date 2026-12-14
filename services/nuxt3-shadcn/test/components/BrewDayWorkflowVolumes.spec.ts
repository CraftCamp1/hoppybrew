/**
 * The brew-day volumes, asked for inside the guided brew day (#457).
 *
 * The batch page already had a sheet for the four volumes. These are the same
 * four columns, asked for on the card where each is measured, so this checks
 * three things: that each prompt sits on the right card, that it saves only
 * its own column through the same `PUT /batches/{id}` the sheet uses, and
 * that a volume nobody measured reads "not recorded", never 0.
 *
 * The request goes through the real `createAuthFetch`, `useApi` and
 * `useBatches`, as in `BatchBrewVolumes.spec.ts`, so the body asserted is the
 * one that would really go out.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'
import { createAuthFetch } from '@/lib/authFetch'
import BrewDayWorkflow from '@/components/batch/BrewDayWorkflow.vue'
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
  mash_profile_id: null as number | null,
  equipment_id: null as number | null,
  target_water_profile_id: null as number | null,
  recipe: { id: 9, name: 'Sixty Minute Boil', boil_time: 60 },
  inventory_fermentables: [] as unknown[],
  inventory_hops: [] as unknown[],
  inventory_miscs: [] as unknown[],
  inventory_yeasts: [] as unknown[],
  brew_day_state: {},
  water_in_volume_l: null as number | null,
  pre_boil_volume_l: null as number | null,
  post_boil_volume_l: null as number | null,
  fermenter_volume_l: null as number | null,
  packaged_volume_l: null as number | null,
}

const KEYS = [
  'water_in_volume_l',
  'pre_boil_volume_l',
  'post_boil_volume_l',
  'fermenter_volume_l',
] as const

const held: { current?: VueWrapper } = {}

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
async function openPhase(wrapper: VueWrapper, label: string) {
  const header = wrapper.findAll('button').find((b) => b.text().trim() === label)
  if (!header) throw new Error(`no ${label} header`)
  if (!header.find('.rotate-180').exists()) {
    await header.trigger('click')
    await nextTick()
  }
}

/** The phase card that holds a prompt, by its header label. */
function cardOf(wrapper: VueWrapper, key: string): string | undefined {
  const prompt = wrapper.find(`[data-testid="brewday-volume-${key}"]`)
  if (!prompt.exists()) return undefined
  let el: HTMLElement | null = prompt.element as HTMLElement
  while (el && !el.querySelector(':scope > button')) el = el.parentElement
  return el?.querySelector(':scope > button')?.textContent?.trim()
}

const input = (wrapper: VueWrapper, key: string) =>
  wrapper.find(`[data-testid="brewday-volume-input-${key}"]`)
const saveButton = (wrapper: VueWrapper, key: string) =>
  wrapper.find(`[data-testid="brewday-volume-save-${key}"]`)
const recordedLine = (wrapper: VueWrapper, key: string) =>
  wrapper.find(`[data-testid="brewday-volume-recorded-${key}"]`).text()

describe('BrewDayWorkflow volume prompts', () => {
  beforeEach(() => {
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
    held.current?.unmount()
    held.current = undefined
    vi.unstubAllGlobals()
    localStorage.clear()
  })

  it('asks for each volume on the card where it is measured', async () => {
    installFetch(() => ({ status: 200, body: {} }))
    const wrapper = await mountWorkflow(NOTHING_MEASURED)
    for (const label of ['Mashing', 'Boil', 'Chilling']) await openPhase(wrapper, label)

    expect(cardOf(wrapper, 'water_in_volume_l')).toBe('Mashing')
    expect(cardOf(wrapper, 'pre_boil_volume_l')).toBe('Boil')
    expect(cardOf(wrapper, 'post_boil_volume_l')).toBe('Boil')
    expect(cardOf(wrapper, 'fermenter_volume_l')).toBe('Chilling')

    // Pre-boil before post-boil, and post-boil before the whirlpool.
    const boilText = wrapper.text()
    expect(boilText.indexOf('Pre-boil volume')).toBeLessThan(boilText.indexOf('Post-boil volume'))
    expect(boilText.indexOf('Post-boil volume')).toBeLessThan(
      boilText.indexOf('Whirlpool / hopstand')
    )
  })

  it('has phone-sized decimal boxes and reads "not recorded", never 0', async () => {
    installFetch(() => ({ status: 200, body: {} }))
    const wrapper = await mountWorkflow(NOTHING_MEASURED)
    for (const label of ['Mashing', 'Boil', 'Chilling']) await openPhase(wrapper, label)

    for (const key of KEYS) {
      const box = input(wrapper, key)
      expect(box.attributes('inputmode')).toBe('decimal')
      // Text, not number: a number input drops "23,5" in a point locale.
      expect(box.attributes('type')).toBe('text')
      expect(box.classes()).toContain('h-11')
      expect((box.element as HTMLInputElement).value).toBe('')
      expect(recordedLine(wrapper, key)).toBe('not recorded')
      expect(wrapper.find(`[data-testid="brewday-volume-${key}"]`).text()).not.toMatch(
        /\b0(\.0)? L/
      )
      // Nothing typed, nothing to save: skipping a step sends nothing.
      expect(saveButton(wrapper, key).attributes('disabled')).toBeDefined()
    }
  })

  it('shows a volume already recorded, in the box and beside it', async () => {
    installFetch(() => ({ status: 200, body: {} }))
    const wrapper = await mountWorkflow({
      ...NOTHING_MEASURED,
      pre_boil_volume_l: 57.5,
      fermenter_volume_l: 48,
    })
    for (const label of ['Boil', 'Chilling']) await openPhase(wrapper, label)

    expect(recordedLine(wrapper, 'pre_boil_volume_l')).toBe('Recorded: 57.5 L')
    expect((input(wrapper, 'pre_boil_volume_l').element as HTMLInputElement).value).toBe('57.5')
    expect(recordedLine(wrapper, 'fermenter_volume_l')).toBe('Recorded: 48 L')
    expect(recordedLine(wrapper, 'post_boil_volume_l')).toBe('not recorded')
  })

  it('saves only its own volume, with a comma read as a point', async () => {
    const recorded = installFetch((r) =>
      r.method === 'PUT' && r.body && 'pre_boil_volume_l' in r.body
        ? { status: 200, body: { ...NOTHING_MEASURED, post_boil_volume_l: 52, ...r.body } }
        : { status: 200, body: {} }
    )
    const wrapper = await mountWorkflow(NOTHING_MEASURED)
    await openPhase(wrapper, 'Boil')

    await input(wrapper, 'pre_boil_volume_l').setValue('57,5')
    await saveButton(wrapper, 'pre_boil_volume_l').trigger('click')
    await flushPromises()

    const puts = recorded.filter((r) => r.method === 'PUT' && r.body && !('brew_day_state' in r.body))
    expect(puts).toHaveLength(1)
    expect(puts[0].url).toContain('/batches/34')
    // One key: sending the other three would write back stale copies of them.
    expect(puts[0].body).toEqual({ pre_boil_volume_l: 57.5 })
    // With the time of day it was saved (round 6).
    expect(recordedLine(wrapper, 'pre_boil_volume_l')).toMatch(/^Recorded: 57.5 L · at \d\d:\d\d$/)
    expect(saveButton(wrapper, 'pre_boil_volume_l').attributes('disabled')).toBeDefined()
  })

  it('saves on Enter from the phone keypad', async () => {
    const recorded = installFetch((r) =>
      r.method === 'PUT' && r.body && 'fermenter_volume_l' in r.body
        ? { status: 200, body: { ...NOTHING_MEASURED, ...r.body } }
        : { status: 200, body: {} }
    )
    const wrapper = await mountWorkflow(NOTHING_MEASURED)
    await openPhase(wrapper, 'Chilling')

    await input(wrapper, 'fermenter_volume_l').setValue('48')
    await input(wrapper, 'fermenter_volume_l').trigger('keydown', { key: 'Enter' })
    await flushPromises()

    const puts = recorded.filter((r) => r.method === 'PUT' && r.body && 'fermenter_volume_l' in r.body)
    expect(puts.map((p) => p.body)).toEqual([{ fermenter_volume_l: 48 }])
    expect(recordedLine(wrapper, 'fermenter_volume_l')).toMatch(/^Recorded: 48 L · at \d\d:\d\d$/)
  })

  it('clears a recorded volume back to "not recorded" with an emptied box', async () => {
    const recorded = installFetch((r) =>
      r.method === 'PUT' && r.body && 'water_in_volume_l' in r.body
        ? { status: 200, body: { ...NOTHING_MEASURED, ...r.body } }
        : { status: 200, body: {} }
    )
    const wrapper = await mountWorkflow({ ...NOTHING_MEASURED, water_in_volume_l: 66 })
    await openPhase(wrapper, 'Mashing')

    await input(wrapper, 'water_in_volume_l').setValue('')
    await saveButton(wrapper, 'water_in_volume_l').trigger('click')
    await flushPromises()

    const puts = recorded.filter((r) => r.method === 'PUT' && r.body && 'water_in_volume_l' in r.body)
    expect(puts.map((p) => p.body)).toEqual([{ water_in_volume_l: null }])
    expect(recordedLine(wrapper, 'water_in_volume_l')).toBe('not recorded')
  })

  it('refuses 0 under the box and sends nothing', async () => {
    const recorded = installFetch(() => ({ status: 200, body: {} }))
    const wrapper = await mountWorkflow(NOTHING_MEASURED)
    await openPhase(wrapper, 'Boil')

    await input(wrapper, 'post_boil_volume_l').setValue('0')
    await saveButton(wrapper, 'post_boil_volume_l').trigger('click')
    await flushPromises()

    expect(recorded.filter((r) => r.method === 'PUT' && r.body && 'post_boil_volume_l' in r.body)).toHaveLength(0)
    expect(wrapper.find('[data-testid="brewday-volume-error-post_boil_volume_l"]').text()).toContain('0 L')
    expect(recordedLine(wrapper, 'post_boil_volume_l')).toBe('not recorded')
  })

  it('shows the server sentence and keeps the number on a refusal', async () => {
    installFetch((r) =>
      r.method === 'PUT' && r.body && 'fermenter_volume_l' in r.body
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
    const wrapper = await mountWorkflow(NOTHING_MEASURED)
    await openPhase(wrapper, 'Chilling')

    await input(wrapper, 'fermenter_volume_l').setValue('48')
    await saveButton(wrapper, 'fermenter_volume_l').trigger('click')
    await flushPromises()

    expect(wrapper.find('[data-testid="brewday-volume-error-fermenter_volume_l"]').text()).toContain('2000')
    expect((input(wrapper, 'fermenter_volume_l').element as HTMLInputElement).value).toBe('48')
    expect(recordedLine(wrapper, 'fermenter_volume_l')).toBe('not recorded')
  })

  it('follows a volume saved from the batch page sheet', async () => {
    installFetch(() => ({ status: 200, body: {} }))
    const wrapper = await mountWorkflow(NOTHING_MEASURED)
    await openPhase(wrapper, 'Boil')

    await wrapper.setProps({ batch: { ...NOTHING_MEASURED, post_boil_volume_l: 52 } })
    await nextTick()

    expect(recordedLine(wrapper, 'post_boil_volume_l')).toBe('Recorded: 52 L')
    expect((input(wrapper, 'post_boil_volume_l').element as HTMLInputElement).value).toBe('52')
  })
})
