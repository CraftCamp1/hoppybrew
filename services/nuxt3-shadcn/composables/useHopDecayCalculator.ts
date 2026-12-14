/**
 * The Hop Decay tab on the Tools page (#42): an aged hop lot's current alpha
 * acid, and optionally the compensated dose, asked of
 * `POST /api/calculators/hop-decay`.
 *
 * Extracted from pages/tools.vue (#66). The page calls this once and keeps
 * the state, so it survives switching tabs.
 *
 * `path` is the endpoint, passed in by the page: the shared calculator
 * contract names pages/tools.vue for it, and the backend's contract test
 * checks that the page really calls it.
 */
import { computed, ref } from 'vue'
import { useCalculatorRequest } from '@/composables/useCalculatorRequest'
import { missingInput, formatResult } from '@/composables/useCalculators'

export interface HopDecayResponse {
  current_alpha: number
  decay_factor: number
  compensated_weight: number | null
  compensation_factor: number | null
}

export function useHopDecayCalculator(path: string) {
  const hopOriginalAlpha = ref<number>(12.0)
  const hopHsi = ref<number>(30)
  const hopDaysStored = ref<number>(182)
  const hopStorageTemp = ref<number>(20)
  const hopRecipeWeight = ref<number>(28)
  const hopRefAlpha = ref<number>(12.0)

  const hopMissing = computed(() =>
    missingInput({
      'Original Alpha Acid': hopOriginalAlpha.value,
      HSI: hopHsi.value,
      'Days Stored': hopDaysStored.value,
      'Storage Temp': hopStorageTemp.value,
    })
  )

  const {
    result: hopResult,
    loading: hopLoading,
    error: hopError,
  } = useCalculatorRequest<HopDecayResponse>(path, () => {
    if (hopMissing.value) return null
    const body: Record<string, unknown> = {
      original_alpha: hopOriginalAlpha.value,
      hsi_pct: hopHsi.value,
      days_stored: hopDaysStored.value,
      storage_temp_c: hopStorageTemp.value,
    }
    // The dose is optional: with either of its two boxes empty or zero it is
    // left out of the question, and the answer carries no dose.
    const dose = missingInput({
      weight: hopRecipeWeight.value,
      alpha: hopRefAlpha.value,
    })
    if (!dose && hopRecipeWeight.value > 0 && hopRefAlpha.value > 0) {
      body.recipe_weight = hopRecipeWeight.value
      body.recipe_ref_alpha = hopRefAlpha.value
    }
    return body
  })
  const hopCurrentAlpha = computed(() =>
    hopMissing.value ? '-' : formatResult(hopResult.value?.current_alpha, 2)
  )
  const hopRemaining = computed(() =>
    hopMissing.value || !hopResult.value
      ? '-'
      : formatResult(hopResult.value.decay_factor * 100, 0)
  )
  const hopDose = computed(() => {
    const r = hopResult.value
    if (hopMissing.value || !r || r.compensated_weight == null) return null
    return {
      weight: formatResult(r.compensated_weight, 1),
      factor: formatResult(r.compensation_factor, 2),
    }
  })

  return {
    hopOriginalAlpha,
    hopHsi,
    hopDaysStored,
    hopStorageTemp,
    hopRecipeWeight,
    hopRefAlpha,
    hopMissing,
    hopResult,
    hopLoading,
    hopError,
    hopCurrentAlpha,
    hopRemaining,
    hopDose,
  }
}
