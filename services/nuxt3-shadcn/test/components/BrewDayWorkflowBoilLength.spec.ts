/**
 * The brew day's boil length comes from the batch's recipe (#425).
 *
 * `boilTime` has always read `batch.recipe.boil_time` first, but the batch
 * endpoint's `BatchRecipeRef` had no such field, so that term was always
 * undefined and the length fell through to the equipment profile or to a
 * hard-coded 60. Since #451 the equipment profile has no boil time at all, so
 * the recipe is the only source and 60 the only fallback. A 90 minute recipe on a 60 minute kettle put every hop
 * addition -- and, since #324, every hop alarm -- half an hour early.
 *
 * The backend half (the field on the response) is covered in
 * `tests/test_endpoints/test_batches.py`. This is the order of precedence on
 * the page, with the batch shaped the way the API now returns it.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'

import BrewDayWorkflow from '@/components/batch/BrewDayWorkflow.vue'
import { specGlobals } from '../utils/specGlobals'

const EQUIPMENT = { id: 5, name: 'Kettle 70L', boil_time: 75 }

const makeBatch = (overrides: Record<string, unknown> = {}) => ({
  id: 1,
  batch_name: 'Boil Length Test',
  mash_profile_id: null as number | null,
  equipment_id: 5,
  target_water_profile_id: null as number | null,
  recipe: { id: 9, name: 'Ninety Minute Boil', boil_time: 90 },
  inventory_hops: [] as unknown[],
  inventory_miscs: [] as unknown[],
  brew_day_state: {},
  ...overrides,
})

let mounted: Array<{ unmount: () => void }> = []

const mountWorkflow = async (batch: Record<string, unknown>) => {
  const wrapper = mount(BrewDayWorkflow, {
    props: { batch },
    global: {
      stubs: {
        Icon: true,
        BatchProfileTemperatureChart: true,
        Checkbox: true,
        Textarea: true,
        Input: true,
        Label: true,
      },
    },
  })
  mounted.push(wrapper)
  await flushPromises()
  // The page opens on the phase in progress; make sure Boil is the open one.
  const header = wrapper.findAll('button').find((b) => b.text().includes('Boil'))
  if (header && !header.find('.rotate-180').exists()) {
    await header.trigger('click')
    await nextTick()
  }
  return wrapper
}

const boilLength = (wrapper: any) =>
  /Boil length:\s*(\d+)\s*min/.exec(wrapper.text().replace(/\s+/g, ' '))?.[1]

describe('BrewDayWorkflow boil length', () => {
  beforeEach(() => {
    specGlobals.useNuxtApp = vi.fn(() => ({ $toast: { info: vi.fn() } }))
    specGlobals.fetch = vi.fn((url: string) =>
      Promise.resolve({
        ok: true,
        status: 200,
        statusText: 'OK',
        json: () =>
          Promise.resolve(String(url).includes('/equipment-profiles/') ? EQUIPMENT : {}),
      })
    )
  })

  afterEach(() => {
    for (const wrapper of mounted) wrapper.unmount()
    mounted = []
    vi.restoreAllMocks()
  })

  it("uses the recipe's boil time, not the equipment profile's", async () => {
    const wrapper = await mountWorkflow(makeBatch())
    expect(boilLength(wrapper)).toBe('90')
  })

  // #451: an equipment profile describes the pot and no longer carries a boil
  // time, so a stray one on the response must not be read as a fallback.
  it('ignores a boil time on the equipment profile', async () => {
    const wrapper = await mountWorkflow(
      makeBatch({ recipe: { id: 9, name: 'No Boil Time', boil_time: null } })
    )
    expect(boilLength(wrapper)).toBe('60')
  })

  it('falls back to 60 minutes with no equipment either', async () => {
    const wrapper = await mountWorkflow(
      makeBatch({
        equipment_id: null,
        recipe: { id: 9, name: 'No Boil Time', boil_time: null },
      })
    )
    expect(boilLength(wrapper)).toBe('60')
  })
})
