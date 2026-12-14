/**
 * The brew-day screen's predicted mash pH is the backend's (#429).
 *
 * It used to compute its own: 5.8 + RA/50, clamped, from the target water
 * alone -- the backend's old water-only model, copied, with the residual
 * alkalinity worked out in a different unit. Now it sends the batch's own
 * grain bill and the target water to `POST /calculators/water-chemistry` and
 * shows what comes back. The request and the answer are the shared calculator
 * contract's `mash-ph-brew-day` case, which the backend replays against the
 * real endpoint.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import BrewDayWorkflow from '@/components/batch/BrewDayWorkflow.vue'
import {
  contractCase,
  installCalculatorApi,
} from '../utils/calculatorContract'
import { specGlobals } from '../utils/specGlobals'

const WATER = {
  id: 5,
  name: 'Pale ale water',
  calcium: 80,
  magnesium: 5,
  sodium: 10,
  chloride: 60,
  sulfate: 150,
  bicarbonate: 40,
}

const makeBatch = (overrides: Record<string, unknown> = {}) => ({
  id: 1,
  batch_name: 'Mash pH Test',
  mash_profile_id: null as number | null,
  equipment_id: null as number | null,
  target_water_profile_id: 5,
  recipe: { boil_time: 60 },
  inventory_hops: [] as unknown[],
  inventory_miscs: [] as unknown[],
  // Colours as stored: SRM (see modules/colour.py). Caramel 150 is 150 EBC,
  // stored as 76.
  inventory_fermentables: [
    { id: 1, name: 'Pale Ale', amount: 5.0, color: 3, type: 'Grain' },
    { id: 2, name: 'Caramel 150', amount: 0.4, color: 76, type: 'Grain' },
    { id: 3, name: 'Dextrose', amount: 0.3, color: 0, type: 'Sugar' },
  ],
  brew_day_state: {
    init: { heatWater: true, grindGrains: true, layoutIngredients: true, programMash: true },
  },
  ...overrides,
})

const stubs = {
  Icon: true,
  BatchProfileTemperatureChart: true,
  Textarea: true,
  Input: true,
  Label: true,
}

async function settle() {
  await flushPromises()
  await vi.advanceTimersByTimeAsync(350)
  await flushPromises()
}

let api: ReturnType<typeof installCalculatorApi>

describe('BrewDayWorkflow mash pH prediction', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    specGlobals.useNuxtApp = vi.fn(() => ({
      $toast: { info: vi.fn(), success: vi.fn(), error: vi.fn(), warning: vi.fn() },
    }))
    api = installCalculatorApi({
      '/water-profiles/5': () => ({ status: 200, body: WATER }),
    })
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('sends the batch grain bill with its stored colour scale', async () => {
    const wrapper = mount(BrewDayWorkflow, {
      props: { batch: makeBatch() },
      global: { stubs },
    })
    await settle()

    const sent = api.to('/calculators/water-chemistry')
    expect(sent.length).toBeGreaterThan(0)
    expect(sent.at(-1)?.body).toEqual(contractCase('mash-ph-brew-day').request)
    wrapper.unmount()
  })

  it("shows the backend's estimate and residual alkalinity", async () => {
    const wrapper = mount(BrewDayWorkflow, {
      props: { batch: makeBatch() },
      global: { stubs },
    })
    await settle()

    expect(wrapper.get('[data-testid="predicted-mash-ph"]').text()).toBe('5.62')
    expect(wrapper.text()).toContain('residual alkalinity -0.54 mEq/L')
    expect(wrapper.text()).toContain('Predicted from water and grain bill')
    wrapper.unmount()
  })

  it('predicts nothing without a target water profile', async () => {
    const wrapper = mount(BrewDayWorkflow, {
      props: { batch: makeBatch({ target_water_profile_id: null }) },
      global: { stubs },
    })
    await settle()

    expect(api.to('/calculators/water-chemistry')).toHaveLength(0)
    expect(wrapper.find('[data-testid="predicted-mash-ph"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('predicts nothing without a grain bill', async () => {
    const wrapper = mount(BrewDayWorkflow, {
      props: { batch: makeBatch({ inventory_fermentables: [] }) },
      global: { stubs },
    })
    await settle()

    expect(api.to('/calculators/water-chemistry')).toHaveLength(0)
    expect(wrapper.find('[data-testid="predicted-mash-ph"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
