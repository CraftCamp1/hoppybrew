/**
 * The whirlpool boxes on the brew day page take what is typed (#247).
 *
 * `onWhirlpoolField` was written to receive the box's ref and assign to its
 * `.value`, but it was called from the template, where a ref is unwrapped: it
 * was handed the current text, a plain string. Assigning `.value` on a string
 * throws in a module, so the handler died on its first line and neither the
 * box nor `brew_day_state` ever changed. `vue-tsc` had been reporting exactly
 * that ("string is not assignable to Ref<string>") since the fields were
 * added; nothing ran the typecheck.
 *
 * The other BrewDayWorkflow specs stub `Input`, so these mount the real one.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'

import BrewDayWorkflow from '@/components/batch/BrewDayWorkflow.vue'
import { specGlobals } from '../utils/specGlobals'

const BOILING = {
  init: { heatWater: true, grindGrains: true, layoutIngredients: true, programMash: true },
  mashStartedAt: '2026-12-06T12:45:54.000Z',
  boilStartedAt: '2026-12-06T14:30:00.000Z',
}

const makeBatch = () => ({
  id: 1,
  batch_name: 'Whirlpool Test',
  mash_profile_id: null as number | null,
  equipment_id: null as number | null,
  target_water_profile_id: null as number | null,
  recipe: { boil_time: 60 },
  inventory_hops: [] as unknown[],
  inventory_miscs: [] as unknown[],
  brew_day_state: BOILING,
})

let mounted: Array<{ unmount: () => void }> = []
let fetchMock: ReturnType<typeof vi.fn>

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

/** The whirlpool boxes in page order: target °C, actual °C, minutes. */
const whirlpoolBoxes = (wrapper: VueWrapper) => {
  const section = wrapper
    .findAll('div')
    .filter((d) => d.text().includes('Whirlpool / hopstand'))
    .at(-1)
  return section.findAll('input[type="number"]')
}

/** The last `brew_day_state` the page sent to the batch. */
const lastSavedState = () => {
  const puts = fetchMock.mock.calls.filter(
    ([, init]) => (init as RequestInit | undefined)?.method === 'PUT'
  )
  const body = (puts.at(-1)?.[1] as RequestInit | undefined)?.body
  return body ? JSON.parse(String(body)).brew_day_state : undefined
}

describe('BrewDayWorkflow whirlpool fields', () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    specGlobals.useNuxtApp = vi.fn(() => ({
      $toast: { info: vi.fn(), success: vi.fn(), error: vi.fn(), warning: vi.fn() },
    }))
    fetchMock = vi.fn(() =>
      Promise.resolve({
        ok: true,
        status: 200,
        statusText: 'OK',
        json: () => Promise.resolve([]),
      })
    )
    specGlobals.fetch = fetchMock
  })

  afterEach(() => {
    for (const wrapper of mounted) wrapper.unmount()
    mounted = []
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('starts on the defaults', async () => {
    const wrapper = await mountWorkflow()
    const [target, actual, minutes] = whirlpoolBoxes(wrapper)
    expect((target.element as HTMLInputElement).value).toBe('80')
    expect((actual.element as HTMLInputElement).value).toBe('')
    expect((minutes.element as HTMLInputElement).value).toBe('20')
  })

  it('keeps and saves what is typed into each box', async () => {
    const wrapper = await mountWorkflow()
    const [target, actual, minutes] = whirlpoolBoxes(wrapper)

    await target.setValue('75')
    await actual.setValue('76.5')
    await minutes.setValue('30')
    await nextTick()

    const [targetNow, actualNow, minutesNow] = whirlpoolBoxes(wrapper)
    expect((targetNow.element as HTMLInputElement).value).toBe('75')
    expect((actualNow.element as HTMLInputElement).value).toBe('76.5')
    expect((minutesNow.element as HTMLInputElement).value).toBe('30')

    // The save is debounced (600 ms).
    await vi.advanceTimersByTimeAsync(700)
    expect(lastSavedState()).toMatchObject({
      whirlpoolTargetTemp: 75,
      whirlpoolActualTemp: 76.5,
      whirlpoolMinutes: 30,
    })
  })

  it('saves an emptied box as "not set", not as zero', async () => {
    const wrapper = await mountWorkflow()
    const [target] = whirlpoolBoxes(wrapper)

    await target.setValue('')
    await vi.advanceTimersByTimeAsync(700)

    expect(lastSavedState()).toMatchObject({ whirlpoolTargetTemp: null })
  })
})
