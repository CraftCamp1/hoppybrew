/**
 * The IBU tab on the Tools page (Tinseth), asked of
 * `POST /api/calculators/ibu`. Grams and litres since T12 (#401).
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

export function useIbuCalculator(path: string) {
  const alphaAcid = ref<number>(12.0)
  const hopWeight = ref<number>(28.0)
  const boilTime = ref<number>(60)
  const batchSize = ref<number>(20.0)
  const boilGravity = ref<number>(1.05)

  const ibuMissing = computed(() =>
    missingInput({
      'Alpha Acid': alphaAcid.value,
      'Hop Weight': hopWeight.value,
      'Boil Time': boilTime.value,
      'Batch Size': batchSize.value,
      'Boil Gravity': boilGravity.value,
    })
  )
  const {
    result: ibuResult,
    loading: ibuLoading,
    error: ibuError,
  } = useCalculatorRequest<{ ibu: number }>(path, () =>
    ibuMissing.value
      ? null
      : {
          alpha_acid: alphaAcid.value,
          weight_g: hopWeight.value,
          boil_time_min: boilTime.value,
          batch_size_l: batchSize.value,
          gravity: boilGravity.value,
        }
  )
  const ibu = computed(() =>
    ibuMissing.value ? '-' : formatResult(ibuResult.value?.ibu, 1)
  )

  return {
    alphaAcid,
    hopWeight,
    boilTime,
    batchSize,
    boilGravity,
    ibuMissing,
    ibuResult,
    ibuLoading,
    ibuError,
    ibu,
  }
}
