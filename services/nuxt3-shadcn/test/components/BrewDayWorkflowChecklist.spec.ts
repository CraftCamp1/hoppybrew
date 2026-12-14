/**
 * Brew day checklists tick, and the page opens on the phase in progress
 * (brew day 2026-12-06, batch 34).
 *
 * Two things failed on the first real brew run:
 *
 * 1. No checkbox on the brew day page could be ticked. `ui/checkbox` takes
 *    `checked` and emits `update:checked`; BrewDayWorkflow bound
 *    `model-value` / `update:modelValue`, so the box never showed the saved
 *    state and a click went nowhere. The alarm spec stubs `Checkbox`, which
 *    is why it never noticed -- so these specs mount the real one.
 * 2. The page always opened on Initialization, even mid-mash.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'

import BrewDayWorkflow from '@/components/batch/BrewDayWorkflow.vue'
import { specGlobals } from '../utils/specGlobals'

const makeBatch = (brewDayState: Record<string, unknown> = {}) => ({
  id: 1,
  batch_name: 'Checklist Test',
  mash_profile_id: 7,
  equipment_id: null as number | null,
  target_water_profile_id: null as number | null,
  recipe: { boil_time: 60 },
  inventory_hops: [{ id: 11, name: 'Magnum', amount: 38, use: 'Boil', time: 60 }],
  inventory_miscs: [] as unknown[],
  brew_day_state: brewDayState,
})

let mounted: Array<{ unmount: () => void }> = []

const mountWorkflow = (brewDayState: Record<string, unknown> = {}) => {
  const wrapper = mount(BrewDayWorkflow, {
    props: { batch: makeBatch(brewDayState) },
    global: {
      stubs: {
        Icon: true,
        BatchProfileTemperatureChart: true,
        Textarea: true,
        Input: true,
        Label: true,
      },
    },
  })
  mounted.push(wrapper)
  return wrapper
}

const ALL_INIT_DONE = {
  init: { heatWater: true, grindGrains: true, layoutIngredients: true, programMash: true },
}

/** The headers of the phases currently expanded, by their visible label. */
const openPhaseLabels = (wrapper: any) =>
  ['Initialization', 'Mashing', 'Boil', 'Chilling', 'Cleaning'].filter((label) =>
    wrapper.text().includes(label) &&
    wrapper
      .findAll('button')
      .some(
        (b: any) =>
          b.text().includes(label) && b.find('.rotate-180').exists()
      )
  )

describe('BrewDayWorkflow checklists and opening phase', () => {
  beforeEach(() => {
    specGlobals.useNuxtApp = vi.fn(() => ({
      $toast: { info: vi.fn(), success: vi.fn(), error: vi.fn(), warning: vi.fn() },
    }))
    specGlobals.fetch = vi.fn(() =>
      Promise.resolve({
        ok: true,
        status: 200,
        statusText: 'OK',
        json: () => Promise.resolve([]),
      })
    )
  })

  afterEach(() => {
    for (const wrapper of mounted) {
      try {
        wrapper.unmount()
      } catch {
        /* already unmounted */
      }
    }
    mounted = []
    vi.restoreAllMocks()
  })

  it('shows saved prep tasks as ticked', async () => {
    const wrapper = mountWorkflow(ALL_INIT_DONE)
    await nextTick()
    // Fully prepped opens on Mashing, so open Initialization to look.
    const header = wrapper.findAll('button').find((b: any) => b.text().includes('Initialization'))
    await header!.trigger('click')
    await nextTick()
    const boxes = wrapper.findAll('input[type="checkbox"]')
    expect(boxes.length).toBe(4)
    for (const box of boxes) expect((box.element as HTMLInputElement).checked).toBe(true)
  })

  it('a click on a prep task ticks it', async () => {
    const wrapper = mountWorkflow()
    await nextTick()
    const first = wrapper.find('input[type="checkbox"]')
    expect((first.element as HTMLInputElement).checked).toBe(false)
    await first.setValue(true)
    await nextTick()
    expect((wrapper.find('input[type="checkbox"]').element as HTMLInputElement).checked).toBe(true)
    expect(wrapper.text()).toContain('Initialization')
    expect(wrapper.html()).toContain('line-through')
  })

  it('opens on Initialization before anything is done', async () => {
    const wrapper = mountWorkflow()
    await nextTick()
    expect(openPhaseLabels(wrapper)).toEqual(['Initialization'])
  })

  it('opens on Mashing once prep is done or the mash has started', async () => {
    expect(openPhaseLabels(mountWorkflow(ALL_INIT_DONE))).toEqual(['Mashing'])
    expect(
      openPhaseLabels(mountWorkflow({ mashStartedAt: '2026-12-06T12:45:54.000Z' }))
    ).toEqual(['Mashing'])
  })

  it('opens on Boil once the boil has started', async () => {
    const wrapper = mountWorkflow({
      ...ALL_INIT_DONE,
      mashStartedAt: '2026-12-06T12:45:54.000Z',
      boilStartedAt: '2026-12-06T14:30:00.000Z',
    })
    expect(openPhaseLabels(wrapper)).toEqual(['Boil'])
  })
})
