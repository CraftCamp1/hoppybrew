/**
 * The batch planner plans its water from the losses brews measured (#457).
 *
 * Every live equipment profile has `evap_rate` 0 (what the Brewfather import
 * left), and the planner read that 0 as "use 10 %/h" and a missing trub loss
 * as "use 2 L", with nothing on the card to say so. The rules pinned here:
 *
 * - each loss figure comes from the pot's measured brews first, then from a
 *   typed profile value above 0, then from a default -- and says which;
 * - evaporation is a share of the **pre-boil** volume per hour, the same base
 *   `services/backend/modules/brew_losses.py` measures it on, so the figures
 *   one brew measured plan that brew's own volumes back.
 */

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { defineComponent, nextTick, ref } from 'vue'

import {
  lossSourceLabel,
  planningLosses,
  PLANNING_DEFAULTS,
} from '@/composables/useBatchEquipmentSelection'
import {
  fermenterVolumeFromWater,
  planWaterVolumes,
  useBatchWaterVolumes,
  type WaterVolumesEquipment,
} from '@/composables/useBatchWaterVolumes'

const NOTHING_MEASURED = {
  evaporation_pct_per_h: { mean: null as number | null, brews: 0 },
  evaporation_l_per_h: { mean: null as number | null, brews: 0 },
  grain_absorption_l_per_kg: { mean: null as number | null, brews: 0 },
  trub_chiller_loss_l: { mean: null as number | null, brews: 0 },
  fermenter_loss_l: { mean: null as number | null, brews: 0 },
  mash_efficiency_pct: { mean: null as number | null, brews: 0 },
  brewhouse_efficiency_pct: { mean: null as number | null, brews: 0 },
}

/** A 70 L pot as typed, with nothing measured. */
const LIVE_POT = {
  evap_rate: 0,
  trub_chiller_loss: 1,
  brewhouse_efficiency: 75.8,
  measured_from_brews: NOTHING_MEASURED,
}

const MEASURED_POT = {
  evap_rate: 12,
  trub_chiller_loss: 3,
  brewhouse_efficiency: 75,
  measured_from_brews: {
    ...NOTHING_MEASURED,
    evaporation_pct_per_h: { mean: 8.5, brews: 3 },
    grain_absorption_l_per_kg: { mean: 0.797, brews: 1 },
    trub_chiller_loss_l: { mean: 2, brews: 2 },
    brewhouse_efficiency_pct: { mean: 71.2, brews: 2 },
  },
}

describe('each loss figure has one of three sources', () => {
  it('takes the measured mean first, over a typed value', () => {
    const losses = planningLosses(MEASURED_POT)

    expect(losses.evapRate).toEqual({ value: 8.5, source: 'measured', brews: 3 })
    expect(losses.trubLoss).toEqual({ value: 2, source: 'measured', brews: 2 })
    expect(losses.grainAbsorption).toEqual({ value: 0.797, source: 'measured', brews: 1 })
    expect(losses.brewhouseEfficiency).toEqual({ value: 71.2, source: 'measured', brews: 2 })
  })

  it('falls back to the typed profile value when no brew measured it', () => {
    const losses = planningLosses({ ...LIVE_POT, evap_rate: 9 })

    expect(losses.evapRate).toEqual({ value: 9, source: 'profile', brews: 0 })
    expect(losses.trubLoss).toEqual({ value: 1, source: 'profile', brews: 0 })
    expect(losses.brewhouseEfficiency).toEqual({ value: 75.8, source: 'profile', brews: 0 })
  })

  it('reads a typed 0 as not set, and uses the labelled default', () => {
    // Exactly live: evap_rate 0 on every profile.
    const losses = planningLosses(LIVE_POT)

    expect(losses.evapRate).toEqual({
      value: PLANNING_DEFAULTS.evapRate,
      source: 'default',
      brews: 0,
    })
    expect(planningLosses({ trub_chiller_loss: 0 }).trubLoss.source).toBe('default')
    expect(planningLosses({ evap_rate: null }).evapRate.source).toBe('default')
  })

  it('has no profile source for grain absorption: measured or default', () => {
    expect(planningLosses(LIVE_POT).grainAbsorption).toEqual({
      value: PLANNING_DEFAULTS.grainAbsorption,
      source: 'default',
      brews: 0,
    })
  })

  it('counts a measured 0 as a measurement', () => {
    const losses = planningLosses({
      trub_chiller_loss: 3,
      measured_from_brews: { trub_chiller_loss_l: { mean: 0, brews: 2 } },
    })

    expect(losses.trubLoss).toEqual({ value: 0, source: 'measured', brews: 2 })
  })

  it('works with no equipment, or a profile without measurements', () => {
    expect(planningLosses(null).evapRate.source).toBe('default')
    expect(planningLosses({ evap_rate: 7 }).evapRate.source).toBe('profile')
  })

  it('labels each source the way the card shows it', () => {
    expect(lossSourceLabel({ source: 'measured', brews: 1 })).toBe('measured over 1 brew')
    expect(lossSourceLabel({ source: 'measured', brews: 3 })).toBe('measured over 3 brews')
    expect(lossSourceLabel({ source: 'profile', brews: 0 })).toBe('from profile')
    expect(lossSourceLabel({ source: 'default', brews: 0 })).toBe('default')
  })
})

describe('the worked example: one brew measured, planned back', () => {
  // One brew on a 50 L pot, 13.8 kg of grain, a 60 min boil:
  //
  //   water in 70 L -> pre-boil 59 L -> post-boil 54 L -> fermenter 52 L
  //
  // Water in, pre-boil, fermenter and the grain are batch 34 on live (Red
  // Beard's Blunder, brewed 2026-12-06); its post-boil volume was not
  // recorded, so 54 L here is made up to complete the chain.
  //
  // `brew_losses.py` turns that into (and `test_brew_losses.py` pins the same
  // numbers on the backend side):
  //
  //   mash loss  70 - 59 = 11 L, over 13.8 kg   = 0.797 L/kg   (3 decimals)
  //   boil       59 - 54 = 5 L, / 59 x 100 / 1 h = 8.5 %/h     (1 decimal)
  //   kettle     54 - 52                         = 2 L
  const MEASURED = { grainAbsorption: 0.797, evapRatePctPerHour: 8.5, trubLossL: 2 }
  const BREW = { waterIn: 70, preBoil: 59, postBoil: 54, fermenter: 52 }

  const plan = planWaterVolumes({
    batchSizeL: BREW.fermenter,
    grainKg: 13.8,
    boilMinutes: 60,
    mashThickness: 2.5,
    ...MEASURED,
  })

  it("gives back that brew's volumes, within the rounding of the figures", () => {
    expect(plan.postBoilVolume).toBeCloseTo(BREW.postBoil, 1)
    expect(Math.abs(plan.preBoilVolume - BREW.preBoil)).toBeLessThan(0.1)
    expect(Math.abs(plan.totalWater - BREW.waterIn)).toBeLessThan(0.1)
    expect(plan.mashWater).toBeCloseTo(34.5, 5)
    expect(plan.mashWater + plan.spargeWater).toBeCloseTo(plan.totalWater, 5)
  })

  it('and the same water, run forwards, lands in the fermenter', () => {
    const fermenter = fermenterVolumeFromWater(BREW.waterIn, {
      grainKg: 13.8,
      boilMinutes: 60,
      ...MEASURED,
    })

    expect(Math.abs(fermenter - BREW.fermenter)).toBeLessThan(0.1)
  })

  it('would not, on the old base (the rate times the batch size)', () => {
    // What the planner did before: evaporation = batch size x rate x hours.
    const oldPreBoil = BREW.fermenter + BREW.fermenter * 0.085 * 1 + MEASURED.trubLossL

    expect(BREW.preBoil - oldPreBoil).toBeGreaterThan(0.5)
  })
})

function harness(equipment: WaterVolumesEquipment | null, grainKg = '13.80') {
  const equip = ref<WaterVolumesEquipment | null>(equipment)
  let api!: ReturnType<typeof useBatchWaterVolumes>
  mount(
    defineComponent({
      setup() {
        api = useBatchWaterVolumes({
          fermentablesWeight: () => grainKg,
          boilTime: ref(60),
          batchSize: ref(50),
          scaleFactor: ref(1),
          equipment: equip,
        })
        return () => null
      },
    })
  )
  return { equip, api }
}

describe('useBatchWaterVolumes: the planner uses and shows the sources', () => {
  it('plans a pot with a typed 0 from the default evaporation and the typed trub loss', async () => {
    const { api } = harness(LIVE_POT)
    await nextTick()

    expect(api.waterLossParams.value).toMatchObject({
      evapRate: 10,
      trubLoss: 1,
      grainAbsorption: 1,
    })
    expect(api.lossSources.value.evapRate.label).toBe('default')
    expect(api.lossSources.value.trubLoss.label).toBe('from profile')
    expect(api.lossSources.value.grainAbsorption.label).toBe('default')
    // 51 L post-boil / 0.9 = 56.67 L pre-boil, + 13.8 L absorbed = 70.5 L.
    expect(api.waterValues.value).toEqual({ mashWater: 34.5, spargeWater: 36, totalWater: 70.5 })
  })

  it('plans batch 34 on live: measured absorption, default evaporation, typed trub', async () => {
    // Profile 2 as `GET /equipment-profiles` returns it once batch 34's mash loss
    // (70 - 59 L over 13.8 kg) counts: no boil or kettle loss was measured,
    // evap_rate is a typed 0, trub_chiller_loss a typed 1 L.
    const { api } = harness({
      ...LIVE_POT,
      measured_from_brews: {
        ...NOTHING_MEASURED,
        grain_absorption_l_per_kg: { mean: 0.797, brews: 1 },
        brewhouse_efficiency_pct: { mean: 74.2, brews: 1 },
      },
    })
    await nextTick()

    expect(api.lossSources.value.grainAbsorption.label).toBe('measured over 1 brew')
    expect(api.lossSources.value.evapRate.label).toBe('default')
    expect(api.lossSources.value.trubLoss.label).toBe('from profile')
    // Before #457's planner change: 34.5 + 35.3 = 69.8 L (10 % of 50 L
    // evaporated, 1 L/kg absorbed).
    expect(api.waterValues.value).toEqual({ mashWater: 34.5, spargeWater: 33.2, totalWater: 67.7 })
  })

  it('plans from what the brews measured when there is a measurement', async () => {
    const { api } = harness(MEASURED_POT)
    await nextTick()

    expect(api.waterLossParams.value).toMatchObject({
      evapRate: 8.5,
      trubLoss: 2,
      grainAbsorption: 0.797,
    })
    expect(api.lossSources.value.evapRate.label).toBe('measured over 3 brews')
    expect(api.lossSources.value.trubLoss.label).toBe('measured over 2 brews')
    expect(api.lossSources.value.grainAbsorption.label).toBe('measured over 1 brew')
  })

  it('follows a change of equipment', async () => {
    const { api, equip } = harness(LIVE_POT)
    await nextTick()
    equip.value = MEASURED_POT
    await nextTick()

    expect(api.waterLossParams.value.evapRate).toBe(8.5)
    expect(api.lossSources.value.evapRate.source).toBe('measured')
  })

  it('says "edited here" once the brewer types over a figure', async () => {
    const { api } = harness(LIVE_POT)
    await nextTick()
    api.waterLossParams.value.evapRate = 7

    expect(api.lossSources.value.evapRate).toMatchObject({ source: 'edited', label: 'edited here' })
    expect(api.lossSources.value.trubLoss.label).toBe('from profile')
  })

  it('uses the defaults, labelled, with no equipment at all', async () => {
    const { api } = harness(null)
    await nextTick()

    expect(api.lossSources.value.evapRate.label).toBe('default')
    expect(api.lossSources.value.trubLoss.label).toBe('default')
    expect(api.waterLossParams.value.trubLoss).toBe(PLANNING_DEFAULTS.trubLoss)
  })

  it('estimates the fermenter volume on the same pre-boil base', async () => {
    const { api } = harness(LIVE_POT)
    await nextTick()

    // 70.5 L in: 56.7 L pre-boil, 51 L post-boil, 50 L into the fermenter.
    expect(api.estimatedFinalVolume.value).toBe('50.0')
  })
})
