/**
 * The Colour tab on the Tools page (Morey), asked of
 * `POST /api/calculators/srm`. Kilograms and litres since T12 (#401).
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
import { getBeerHexFromColor } from '@/lib/beerColor'
import type { ColourUnit } from '@/lib/colour'

export function useColourCalculator(path: string) {
  // The grain colour box says which scale it is on (#427). It used to take
  // degrees Lovibond and say so only in a line of small print, on a page where
  // malt is labelled in EBC; the scale now travels with the number, and the
  // backend's colour module does the conversion before Morey sees it.
  const grainColor = ref<number>(6.0)
  const grainColorUnit = ref<ColourUnit>('ebc')
  const grainWeight = ref<number>(4.5)
  const batchSizeSRM = ref<number>(20.0)

  const colourMissing = computed(() =>
    missingInput({
      'Grain Colour': grainColor.value,
      'Grain Weight': grainWeight.value,
      'Batch Size': batchSizeSRM.value,
    })
  )
  const {
    result: colourResult,
    loading: colourLoading,
    error: colourError,
  } = useCalculatorRequest<{ srm: number; ebc: number }>(
    path,
    () =>
      colourMissing.value
        ? null
        : {
            grain_color: grainColor.value,
            color_unit: grainColorUnit.value,
            grain_weight_kg: grainWeight.value,
            batch_size_l: batchSizeSRM.value,
          }
  )
  const colour = computed(() =>
    colourMissing.value ? null : colourResult.value
  )
  const srm = computed(() => formatResult(colour.value?.srm, 1))
  const ebc = computed(() => formatResult(colour.value?.ebc, 1))
  // No colour, no swatch: an empty box rather than the palest beer. The swatch
  // is the same SRM palette the recipe cards use.
  const srmColor = computed(() =>
    colour.value ? getBeerHexFromColor(colour.value.srm) : 'transparent'
  )

  return {
    grainColor,
    grainColorUnit,
    grainWeight,
    batchSizeSRM,
    colourMissing,
    colourResult,
    colourLoading,
    colourError,
    srm,
    ebc,
    srmColor,
  }
}
