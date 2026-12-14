/**
 * The Yeast tab on the Tools page: cells and packages for a healthy pitch,
 * asked of `POST /api/calculators/yeast-starter`.
 *
 * Named for the pitch rate rather than "yeast" so it does not read as the
 * recipe page's YeastPitchCalculator component, which is a different panel.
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

export type PitchYeastType = 'ale' | 'lager' | 'high-gravity'

/** Million cells per mL per degree Plato: what the choice means, not a formula. */
export const PITCH_RATES = { ale: 0.75, lager: 1.5, 'high-gravity': 1.5 } as const

export function usePitchRateCalculator(path: string) {
  const targetGravity = ref<number>(1.05)
  const batchVolumeYeast = ref<number>(20) // Liters
  const yeastType = ref<PitchYeastType>('ale')

  const yeastMissing = computed(() =>
    missingInput({
      'Target Gravity': targetGravity.value,
      'Batch Volume': batchVolumeYeast.value,
    })
  )
  const {
    result: yeastResult,
    loading: yeastLoading,
    error: yeastError,
  } = useCalculatorRequest<{ cells_needed_billions: number; packages: number }>(
    path,
    () =>
      yeastMissing.value
        ? null
        : {
            og: targetGravity.value,
            volume_l: batchVolumeYeast.value,
            yeast_age_months: 0,
            pitch_rate: PITCH_RATES[yeastType.value],
          }
  )
  const yeastCells = computed(() => {
    const r = yeastMissing.value ? null : yeastResult.value
    return {
      billion: formatResult(r?.cells_needed_billions, 0),
      packages: formatResult(r?.packages, 0),
    }
  })

  return {
    targetGravity,
    batchVolumeYeast,
    yeastType,
    yeastMissing,
    yeastResult,
    yeastLoading,
    yeastError,
    yeastCells,
  }
}
