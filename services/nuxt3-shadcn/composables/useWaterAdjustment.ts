/**
 * The Water Adjust tab on the Tools page: source and target water, the salt
 * additions between them (in the browser, see waterSalts.ts), and the mash pH
 * estimate for the adjusted water and a grain bill, asked of
 * `POST /api/calculators/water-chemistry` (#429).
 *
 * Extracted from pages/tools.vue (#66). The page calls this once and keeps
 * the state, so it survives switching tabs. `path` is the mash pH endpoint,
 * passed in by the page: the shared calculator contract names pages/tools.vue
 * for it, and the backend's contract test checks that the page really calls it.
 */
import { computed, ref } from 'vue'
import { useCalculatorRequest } from '@/composables/useCalculatorRequest'
import { missingInput, formatResult } from '@/composables/useCalculators'
import {
  ION_LABELS,
  computeWaterAdjustments,
  type WaterIonProfile,
} from '@/composables/waterSalts'
import { tx } from '@/lib/translate'

// The grain bill for the mash pH estimate (#429). One number -- the weight --
// used to stand in for it, which cannot tell a pilsner from a stout; mash pH
// is mostly set by what the grist is. Colour is in EBC, as malt is labelled.
export interface MashMalt {
  name: string
  weight_kg: number
  color: number
}

// Mash pH (#429): the backend's estimate for the adjusted water above and the
// grain bill, treating "Water Volume" as the mash water. This tab used to
// carry its own model, which disagreed with the backend's and with the
// brew-day screen's by up to half a pH unit on the same inputs.
export interface MashPhResponse {
  estimated_ph: number
  uncertainty_ph: number
  grist_ph: number
  residual_alkalinity_meq_l: number
  mash_thickness_l_per_kg: number
  notes: string[]
}

export function useWaterAdjustment(path: string) {
  const sourceWater = ref<WaterIonProfile>({
    calcium: 50,
    magnesium: 10,
    sodium: 15,
    chloride: 60,
    sulfate: 120,
    bicarbonate: 80,
  })

  const targetWater = ref<WaterIonProfile>({
    calcium: 100,
    magnesium: 15,
    sodium: 20,
    chloride: 100,
    sulfate: 200,
    bicarbonate: 40,
  })

  const waterVolume = ref<number>(20) // Liters

  const mashGrist = ref<MashMalt[]>([
    { name: 'Pilsner malt', weight_kg: 5, color: 3.5 },
  ])
  function addMashMalt() {
    mashGrist.value.push({ name: '', weight_kg: 0.5, color: 120 })
  }
  function removeMashMalt(index: number) {
    mashGrist.value.splice(index, 1)
  }

  // Every box on this tab feeds the results, and an empty one turned the running
  // totals below into string concatenation, so the whole results block is held
  // back until every box has a number in it.
  const waterMissing = computed(() => {
    const fields: Record<string, unknown> = {}
    const ions = Object.keys(ION_LABELS) as (keyof typeof ION_LABELS)[]
    for (const ion of ions) {
      fields[tx('Source {0}', [ION_LABELS[ion]])] = sourceWater.value[ion]
    }
    for (const ion of ions) {
      fields[tx('Target {0}', [ION_LABELS[ion]])] = targetWater.value[ion]
    }
    fields[tx('Water Volume')] = waterVolume.value
    mashGrist.value.forEach((malt, index) => {
      fields[tx('Malt {0} Weight', [index + 1])] = malt.weight_kg
      fields[tx('Malt {0} Colour', [index + 1])] = malt.color
    })
    return missingInput(fields)
  })

  const waterAdjustments = computed(() =>
    computeWaterAdjustments(
      sourceWater.value,
      targetWater.value,
      waterVolume.value
    )
  )

  const {
    result: mashPhResult,
    loading: mashPhLoading,
    error: mashPhError,
  } = useCalculatorRequest<MashPhResponse>(path, () => {
    if (waterMissing.value || mashGrist.value.length === 0) return null
    const water = waterAdjustments.value.finalWater
    return {
      water_profile: {
        calcium: water.calcium,
        magnesium: water.magnesium,
        sodium: water.sodium,
        chloride: water.chloride,
        sulfate: water.sulfate,
        bicarbonate: water.bicarbonate,
      },
      grist: mashGrist.value.map((malt) => {
        const line: Record<string, unknown> = {
          weight_kg: malt.weight_kg,
          color: malt.color,
        }
        if (malt.name.trim()) line.name = malt.name.trim()
        return line
      }),
      color_unit: 'ebc',
      mash_water_l: waterVolume.value,
      target_ph: 5.4,
    }
  })
  const mashPH = computed(() => formatResult(mashPhResult.value?.estimated_ph, 2))
  const mashPhVerdict = computed(() => {
    const r = mashPhResult.value
    if (!r) return mashGrist.value.length === 0 ? tx('Add a malt') : ''
    return r.estimated_ph >= 5.2 && r.estimated_ph <= 5.6
      ? tx('In the 5.2-5.6 range')
      : tx('Outside 5.2-5.6')
  })

  return {
    sourceWater,
    targetWater,
    waterVolume,
    mashGrist,
    addMashMalt,
    removeMashMalt,
    waterMissing,
    waterAdjustments,
    mashPhResult,
    mashPhLoading,
    mashPhError,
    mashPH,
    mashPhVerdict,
  }
}
