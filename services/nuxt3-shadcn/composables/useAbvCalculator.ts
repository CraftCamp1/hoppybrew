/**
 * The ABV tab on the Tools page: original and final gravity in, alcohol by
 * volume out, asked of `POST /api/calculators/abv` (#428).
 *
 * Extracted from pages/tools.vue (#66). The page calls this once and keeps
 * the state, so it survives switching tabs (Radix unmounts the inactive tab).
 *
 * `path` is the endpoint, passed in by the page: the shared calculator
 * contract names pages/tools.vue for it, and the backend's contract test
 * checks that the page really calls it.
 */
import { computed, ref } from 'vue'
import { useCalculatorRequest } from '@/composables/useCalculatorRequest'
import { missingInput, formatResult } from '@/composables/useCalculators'

export function useAbvCalculator(path: string) {
  const og = ref<number>(1.05)
  const fg = ref<number>(1.01)
  const abvMissing = computed(() =>
    missingInput({ 'Original Gravity': og.value, 'Final Gravity': fg.value })
  )
  const {
    result: abvResult,
    loading: abvLoading,
    error: abvError,
  } = useCalculatorRequest<{ abv: number }>(path, () =>
    abvMissing.value
      ? null
      : { original_gravity: og.value, final_gravity: fg.value }
  )
  const abv = computed(() =>
    abvMissing.value ? '-' : formatResult(abvResult.value?.abv, 2)
  )

  return { og, fg, abvMissing, abvResult, abvLoading, abvError, abv }
}
