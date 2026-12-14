/**
 * The brew day tells the brewer when a write they asked for is refused (#528).
 *
 * "Add ramp-to-boil step" and "Save these ramps to <gear>" logged a refusal
 * to the console and did nothing on screen, so a click that failed looked
 * like a click that was lost (noted in #521). Both now put the server's own
 * sentence in the app's toast, read through `errorMessageFrom` (so a 422's
 * field list is a sentence, not "[object Object]"), and the ramps the brewer
 * typed stay in their boxes.
 *
 * The real `Input` is mounted (the other BrewDayWorkflow specs stub it), so
 * the boxes are typed into as on the page.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'

import BrewDayWorkflow from '@/components/batch/BrewDayWorkflow.vue'
import { useToast } from '@/composables/useToast'
import { specGlobals } from '../utils/specGlobals'

const MASHING = {
  init: { heatWater: true, grindGrains: true, layoutIngredients: true, programMash: true },
  mashStartedAt: '2026-12-06T12:45:54.000Z',
}

const STEPS = [
  { id: 11, name: 'Saccharification', type: 'Temperature', step_temp: 66, step_time: 60, ramp_time: 10 },
]

const makeBatch = () => ({
  id: 1,
  batch_name: 'Save Failures',
  mash_profile_id: 3,
  equipment_id: 4,
  target_water_profile_id: null as number | null,
  recipe: { boil_time: 60 },
  inventory_hops: [] as unknown[],
  inventory_miscs: [] as unknown[],
  brew_day_state: MASHING,
})

/** An answer, or an Error for a request that never got one. */
type Reply = { status: number; body?: unknown } | Error
let replies: Record<string, Reply>
let fetchMock: ReturnType<typeof vi.fn>
let mounted: VueWrapper[] = []

/** Answer by "METHOD path"; anything not listed is a 200 with `[]`. */
const answer = (url: string, init?: RequestInit): Reply => {
  const method = (init?.method || 'GET').toUpperCase()
  const path = new URL(url, 'http://localhost').pathname
  return replies[`${method} ${path}`] ?? { status: 200, body: [] }
}

const mountWorkflow = async () => {
  const wrapper = mount(BrewDayWorkflow, {
    props: { batch: makeBatch() },
    global: {
      stubs: {
        Icon: true,
        BatchProfileTemperatureChart: true,
        Textarea: true,
        Checkbox: true,
      },
    },
  })
  mounted.push(wrapper)
  await flushPromises()
  return wrapper
}

const rampBox = (wrapper: VueWrapper) =>
  wrapper.get('input[title="Actual minutes taken to reach this step"]')

const buttonWith = (wrapper: VueWrapper, text: string) =>
  wrapper.findAll('button').find((b) => b.text().includes(text))

const errorToasts = () =>
  useToast()
    .toasts.value.filter((t) => t.variant === 'error')
    .map((t) => ({ title: t.title, message: t.message }))

describe('BrewDayWorkflow when a save is refused', () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    useToast().clear()
    specGlobals.useNuxtApp = vi.fn(() => ({
      $toast: { info: vi.fn(), success: vi.fn(), error: vi.fn(), warning: vi.fn() },
    }))
    replies = {
      'GET /mash/3/steps': { status: 200, body: STEPS },
      'GET /equipment-profiles/4': { status: 200, body: { id: 4, name: 'Kettle', heat_profile: {} } },
    }
    fetchMock = vi.fn(async (input: unknown, init?: RequestInit) => {
      const reply = answer(String(input), init)
      if (reply instanceof Error) throw reply
      return {
        ok: reply.status >= 200 && reply.status < 300,
        status: reply.status,
        statusText: '',
        json: async () => reply.body ?? {},
      }
    })
    specGlobals.fetch = fetchMock
  })

  afterEach(() => {
    for (const wrapper of mounted) wrapper.unmount()
    mounted = []
    useToast().clear()
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it("shows the server's reason when the ramp-to-boil step is refused", async () => {
    replies['POST /api/mash/3/steps'] = {
      status: 422,
      body: {
        detail: [{ loc: ['body', 'ramp_time'], msg: 'Input should be less than 10', type: 'less_than' }],
      },
    }
    const wrapper = await mountWorkflow()
    await rampBox(wrapper).setValue('12.5')

    await buttonWith(wrapper, 'Add ramp-to-boil step')!.trigger('click')
    await flushPromises()

    const [toast] = errorToasts()
    expect(toast?.title).toBe('Ramp-to-boil step not added')
    expect(toast?.message).toContain('Input should be less than 10')
    expect(toast?.message).not.toContain('[object Object]')
    // The typed ramp is still there, and the button can be pressed again.
    expect((rampBox(wrapper).element as HTMLInputElement).value).toBe('12.5')
    expect(buttonWith(wrapper, 'Add ramp-to-boil step')!.attributes('disabled')).toBeUndefined()
  })

  it('says nothing when the ramp-to-boil step is added', async () => {
    replies['POST /api/mash/3/steps'] = { status: 201, body: {} }
    const wrapper = await mountWorkflow()

    await buttonWith(wrapper, 'Add ramp-to-boil step')!.trigger('click')
    await flushPromises()

    expect(errorToasts()).toEqual([])
    const posts = fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST')
    expect(posts).toHaveLength(1)
  })

  it("shows the server's reason when the learned ramps are refused, and keeps them", async () => {
    replies['PUT /equipment-profiles/4'] = { status: 400, body: { detail: 'Equipment 4 is read-only' } }
    const wrapper = await mountWorkflow()
    await rampBox(wrapper).setValue('14')

    await buttonWith(wrapper, 'Save these ramps to Kettle')!.trigger('click')
    await flushPromises()

    expect(errorToasts()).toEqual([
      { title: 'Ramps not saved to Kettle', message: 'Equipment 4 is read-only' },
    ])
    expect((rampBox(wrapper).element as HTMLInputElement).value).toBe('14')
    expect(wrapper.text()).not.toContain('Learned — next batch')
    // Still there to try again.
    expect(buttonWith(wrapper, 'Save these ramps to Kettle')!.attributes('disabled')).toBeUndefined()
  })

  it('tells the brewer when the save never reached the server', async () => {
    replies['PUT /equipment-profiles/4'] = new TypeError('Failed to fetch')
    const wrapper = await mountWorkflow()
    await rampBox(wrapper).setValue('14')

    await buttonWith(wrapper, 'Save these ramps to Kettle')!.trigger('click')
    await flushPromises()

    expect(errorToasts()).toEqual([
      { title: 'Ramps not saved to Kettle', message: 'Failed to fetch' },
    ])
    expect((rampBox(wrapper).element as HTMLInputElement).value).toBe('14')
  })
})
