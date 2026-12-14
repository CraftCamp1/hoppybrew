/**
 * Water-informed mash pH (#66): predict → measure → correct → learn.
 *
 * We defined the water, so we can predict the mash pH from it and the grain
 * bill, compare to what we actually measure, correct toward target, and keep
 * the gap as experience for next time.
 *
 * Extracted from BrewDayWorkflow.vue. It has to be called from the
 * workflow's setup: the calculator request cancels itself on unmount, and the
 * prediction is asked for whether or not the Mashing card is open.
 */
import { computed, ref, type Ref } from 'vue'
import { useCalculatorRequest } from '@/composables/useCalculatorRequest'
import { useWaterProfiles } from '@/composables/useWaterProfiles'
import { useBrewDayNumberBox } from '@/composables/useBrewDayNumberBox'
import { STORED_MALT_COLOUR_UNIT } from '@/lib/colour'
import type { BrewDayBatchSource, BrewDayState } from '@/composables/brewDay'
import {
  mashPhReadout,
  mashPhRequestBody,
  type MashPhFermentable,
  type MashPhWater,
} from '@/composables/brewDayMash'

/** The target water profile as the brew day reads it: its name and ions. */
export type BrewDayTargetWater = MashPhWater & { name?: string | null }

export function useBrewDayMashPh(
  batch: BrewDayBatchSource,
  state: BrewDayState,
  fermentables: Ref<MashPhFermentable[]>
) {
  const { getWaterProfile } = useWaterProfiles()
  const targetWater = ref<BrewDayTargetWater | null>(null)
  async function loadTargetWater() {
    const id = batch()?.target_water_profile_id
    if (!id) {
      targetWater.value = null
      return
    }
    try {
      targetWater.value = await getWaterProfile<BrewDayTargetWater>(id)
    } catch {
      targetWater.value = null
    }
  }

  // Predicted mash pH: the backend's estimate for this water and this batch's
  // own grain bill (#429). This screen used to carry a copy of the water-only
  // model (5.8 + RA/50), which ignored the grist and worked the residual
  // alkalinity out in the wrong units. Nothing is asked without a target water
  // profile or without grain.
  const mashPhEstimate = useCalculatorRequest<{
    estimated_ph: number
    residual_alkalinity_meq_l: number
  }>('/api/calculators/water-chemistry', () =>
    mashPhRequestBody(targetWater.value, fermentables.value, STORED_MALT_COLOUR_UNIT)
  )
  // Residual alkalinity (Kolbach) of the defined target water, mEq/L.
  const residualAlkalinity = computed(() => {
    const r = mashPhEstimate.result.value
    return r ? Math.round(r.residual_alkalinity_meq_l * 100) / 100 : null
  })
  const predictedMashPh = computed(() => {
    const r = mashPhEstimate.result.value
    return r ? Math.round(r.estimated_ph * 100) / 100 : null
  })

  const phReadout = computed(() => mashPhReadout(state.mashPh, predictedMashPh.value))

  // The pH input is backed by a string so partial entries like "5." are typeable.
  const { text: mashPhInput, onInput: onMashPhInput } = useBrewDayNumberBox(
    state.mashPh,
    (n) => (state.mashPh = n)
  )

  return {
    targetWater,
    loadTargetWater,
    residualAlkalinity,
    predictedMashPh,
    phReadout,
    mashPhInput,
    onMashPhInput,
  }
}
