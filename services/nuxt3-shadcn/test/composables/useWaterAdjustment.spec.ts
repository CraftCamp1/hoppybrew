/**
 * The Water Adjust tab's logic, on its own (#66): the salt bookkeeping that
 * stays in the browser (waterSalts.ts) and the state and mash pH request
 * around it (useWaterAdjustment.ts).
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref, type Ref } from 'vue'
import {
  BREWING_SALTS,
  ION_LABELS,
  computeWaterAdjustments,
  type WaterIonProfile,
} from '@/composables/waterSalts'

let request: {
  path: string
  body: () => any
  result: Ref<any>
}

vi.mock('@/composables/useCalculatorRequest', () => ({
  useCalculatorRequest: (path: string, body: () => any) => {
    request = { path, body, result: ref(null) }
    return { result: request.result, loading: ref(false), error: ref(null) }
  },
}))

const { useWaterAdjustment } = await import('@/composables/useWaterAdjustment')

const water = (overrides: Partial<WaterIonProfile> = {}): WaterIonProfile => ({
  calcium: 50,
  magnesium: 10,
  sodium: 15,
  chloride: 60,
  sulfate: 120,
  bicarbonate: 80,
  ...overrides,
})

describe('computeWaterAdjustments', () => {
  it('adds nothing when the target is the source', () => {
    const { salts, finalWater } = computeWaterAdjustments(water(), water(), 20)
    expect(Object.values(salts).every((g) => g === 0)).toBe(true)
    expect(finalWater).toEqual(water())
  })

  it('uses gypsum for calcium and sulfate together', () => {
    // +23.3 ppm Ca and +55.8 ppm SO4 is one ppm-unit of gypsum per litre.
    const { salts, finalWater } = computeWaterAdjustments(
      water(),
      water({ calcium: 73.3, sulfate: 175.8 }),
      10
    )
    expect(salts.gypsum).toBeCloseTo(10, 6)
    expect(finalWater.calcium).toBeCloseTo(73.3, 6)
    expect(finalWater.sulfate).toBeCloseTo(175.8, 6)
    expect(salts.calcium_chloride).toBe(0)
  })

  it('prefers baking soda when sodium and bicarbonate are both short', () => {
    const { salts } = computeWaterAdjustments(
      water(),
      water({ sodium: 42.4, bicarbonate: 152.6 }),
      1
    )
    expect(salts.baking_soda).toBeCloseTo(1, 6)
    expect(salts.table_salt).toBeCloseTo(0, 6)
  })

  it('uses table salt for sodium when bicarbonate is not wanted', () => {
    const { salts, finalWater } = computeWaterAdjustments(
      water(),
      water({ sodium: 54.3 }),
      2
    )
    expect(salts.table_salt).toBeCloseTo(2, 6)
    expect(finalWater.chloride).toBeCloseTo(60 + 60.7, 6)
  })

  it('names every salt it can add', () => {
    const { salts } = computeWaterAdjustments(water(), water(), 20)
    for (const key of Object.keys(salts)) {
      expect(BREWING_SALTS[key as keyof typeof BREWING_SALTS].name).toBeTruthy()
    }
  })
})

describe('useWaterAdjustment', () => {
  beforeEach(() => {
    request = undefined as any
  })

  it('asks the endpoint it is given for the adjusted water and grain bill', () => {
    const w = useWaterAdjustment('/api/calculators/water-chemistry')
    expect(request.path).toBe('/api/calculators/water-chemistry')
    const body = request.body()
    expect(body.water_profile).toEqual(w.waterAdjustments.value.finalWater)
    expect(body.grist).toEqual([{ weight_kg: 5, color: 3.5, name: 'Pilsner malt' }])
    expect(body).toMatchObject({ color_unit: 'ebc', mash_water_l: 20, target_ph: 5.4 })
  })

  it('leaves an unnamed malt nameless rather than sending ""', () => {
    const w = useWaterAdjustment('/x')
    w.addMashMalt()
    expect(w.mashGrist.value[1]).toEqual({ name: '', weight_kg: 0.5, color: 120 })
    expect(request.body().grist[1]).toEqual({ weight_kg: 0.5, color: 120 })
  })

  it('names the first empty box, malts last', () => {
    const w = useWaterAdjustment('/x')
    expect(w.waterMissing.value).toBeNull()
    ;(w.mashGrist.value[0] as any).color = ''
    expect(w.waterMissing.value).toBe('Malt 1 Colour')
    ;(w.targetWater.value as any).sulfate = ''
    expect(w.waterMissing.value).toBe(`Target ${ION_LABELS.sulfate}`)
    expect(request.body()).toBeNull()
  })

  it('sends nothing with no malt, and says to add one', () => {
    const w = useWaterAdjustment('/x')
    w.removeMashMalt(0)
    expect(w.mashGrist.value).toEqual([])
    expect(request.body()).toBeNull()
    expect(w.mashPhVerdict.value).toBe('Add a malt')
  })

  it('reads the estimate against the 5.2-5.6 range', () => {
    const w = useWaterAdjustment('/x')
    expect(w.mashPH.value).toBe('-')
    request.result.value = { estimated_ph: 5.734 }
    expect(w.mashPH.value).toBe('5.73')
    expect(w.mashPhVerdict.value).toBe('Outside 5.2-5.6')
    request.result.value = { estimated_ph: 5.4 }
    expect(w.mashPhVerdict.value).toBe('In the 5.2-5.6 range')
  })
})
