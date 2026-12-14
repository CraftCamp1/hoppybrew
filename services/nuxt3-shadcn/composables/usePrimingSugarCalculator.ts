/**
 * The Priming tab on the Tools page, asked of
 * `POST /api/calculators/priming-sugar`.
 *
 * The first tab to ask the backend (#398): its own copy of the maths fed a
 * Celsius temperature to a polynomial that takes Fahrenheit and returned about
 * 20 g where 111 g is right. The request handling it grew then -- debounce,
 * newest-reply-wins, keep the last good answer on a failure -- is what
 * useCalculatorRequest is, so the other tabs share it.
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

export interface PrimingSugarResponse {
  grams: number
  oz: number
  residual_co2_volumes: number
  co2_volumes_to_add: number
}

export function usePrimingSugarCalculator(path: string) {
  const batchVolume = ref<number>(19.0) // Liters
  const desiredCO2 = ref<number>(2.4) // volumes
  const temperature = ref<number>(20) // Celsius
  const sugarType = ref<string>('table')

  const {
    result: primingSugar,
    loading: primingLoading,
    error: primingError,
  } = useCalculatorRequest<PrimingSugarResponse>(
    path,
    () => {
      // Asking with an empty box, or with a volume or target of zero, only earns
      // a 422 telling us what we already know, so wait for a complete form
      // instead of flashing an error at someone who is still typing.
      if (
        !Number.isFinite(batchVolume.value) ||
        !Number.isFinite(desiredCO2.value) ||
        !Number.isFinite(temperature.value) ||
        batchVolume.value <= 0 ||
        desiredCO2.value <= 0
      ) {
        return null
      }
      return {
        volume_l: batchVolume.value,
        carbonation_level: desiredCO2.value,
        temp_c: temperature.value,
        sugar_type: sugarType.value,
      }
    }
  )

  /** Grams and ounces as the panel shows them, or a dash when we have nothing. */
  const primingGrams = computed(() =>
    primingSugar.value ? primingSugar.value.grams.toFixed(0) : '-'
  )
  const primingOz = computed(() =>
    primingSugar.value ? primingSugar.value.oz.toFixed(1) : '-'
  )

  /**
   * Why the answer is zero, when it is zero.
   *
   * A target below what the beer already holds needs no sugar at all. Showing a
   * bare 0 there looks like a bug; this says what happened and what to do.
   */
  const primingNote = computed(() => {
    const result = primingSugar.value
    if (!result || result.grams > 0) return null
    return (
      `Beer at ${temperature.value} C already holds ` +
      `${result.residual_co2_volumes.toFixed(2)} volumes of CO2, which is at ` +
      `or above your ${desiredCO2.value} volume target. No priming sugar is ` +
      `needed. Raise the target above ` +
      `${result.residual_co2_volumes.toFixed(2)} volumes to get a figure.`
    )
  })

  return {
    batchVolume,
    desiredCO2,
    temperature,
    sugarType,
    primingSugar,
    primingLoading,
    primingError,
    primingGrams,
    primingOz,
    primingNote,
  }
}
