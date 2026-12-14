/**
 * The Dilution tab on the Tools page, asked of
 * `POST /api/calculators/dilution`.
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

export function useDilutionCalculator(path: string) {
  const currentGravity = ref<number>(1.06)
  const currentVolume = ref<number>(20)
  const targetGravityDilute = ref<number>(1.05)

  const dilutionMissing = computed(() =>
    missingInput({
      'Current Gravity': currentGravity.value,
      'Current Volume': currentVolume.value,
      'Target Gravity': targetGravityDilute.value,
    })
  )
  // Wort at 1.000 or below has no sugar in it to dilute, and no amount of water
  // brings wort down to 1.000. Said here rather than asked of the server.
  const dilutionImpossible = computed(
    () =>
      !dilutionMissing.value &&
      (currentGravity.value <= 1 || targetGravityDilute.value <= 1)
  )
  const {
    result: dilutionResult,
    loading: dilutionLoading,
    error: dilutionError,
  } = useCalculatorRequest<{ water_to_add_l: number; final_volume_l: number }>(
    path,
    () =>
      dilutionMissing.value || dilutionImpossible.value
        ? null
        : {
            current_og: currentGravity.value,
            current_volume_l: currentVolume.value,
            target_og: targetGravityDilute.value,
          }
  )
  const dilutionWater = computed(() => {
    const r =
      dilutionMissing.value || dilutionImpossible.value
        ? null
        : dilutionResult.value
    return {
      volume: formatResult(r?.water_to_add_l, 1),
      finalVolume: formatResult(r?.final_volume_l, 1),
    }
  })

  return {
    currentGravity,
    currentVolume,
    targetGravityDilute,
    dilutionMissing,
    dilutionImpossible,
    dilutionResult,
    dilutionLoading,
    dilutionError,
    dilutionWater,
  }
}
