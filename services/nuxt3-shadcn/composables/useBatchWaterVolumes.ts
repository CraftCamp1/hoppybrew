/**
 * The batch planning Water card: mash / sparge / total water and the loss
 * parameters they are worked out from.
 *
 * Extracted from `BatchPlanningPhase.vue` (#66) with no change to the sums or
 * to when they run. The parent calls this at the point in its setup where the
 * code used to sit, so the watchers below are registered in the same order as
 * before -- in particular the scale watcher here still runs before the one
 * that rescales the fermentables, and so still sees the grain weight from
 * before the rescale, as it always has.
 *
 * Nothing here is saved: the figures are a planning aid, re-derived whenever
 * the batch, the equipment or the target size changes, unless the brewer has
 * typed over them (`manuallyEdited`).
 *
 * Where the loss figures come from (#457): each of evaporation, trub loss and
 * grain absorption is taken from the pot's measured brews first, then from
 * the profile if a value above 0 was typed, then from a default -- see
 * `planningLosses`. `lossSources` says which, for the card to show.
 *
 * The evaporation base (#457): a measured %/h is worked out in
 * `services/backend/modules/brew_losses.py` as
 *
 *     (pre-boil L - post-boil L) / pre-boil L x 100 / boil hours
 *
 * i.e. as a share of the **pre-boil** volume. This planner used to multiply
 * the rate by the *batch size* (the volume into the fermenter), which is a
 * smaller base, so a measured rate fed back in planned too little
 * evaporation -- 0.6 L short on a 52 L, 60 min brew at 8.5 %/h (the worked
 * example in `useBatchWaterVolumes.spec.ts`). The plan below runs the same
 * definition backwards (`planWaterVolumes`).
 */
import { computed, onMounted, ref, watch, type Ref } from 'vue'
import {
  lossSourceLabel,
  planningLosses,
  PLANNING_DEFAULTS,
  type LossSource,
  type PlanningLossProfile,
} from '@/composables/useBatchEquipmentSelection'
import { tx } from '@/lib/translate'

/** The part of an equipment profile the loss parameters start from. */
export type WaterVolumesEquipment = PlanningLossProfile

export interface WaterPlanInputs {
  /** Into the fermenter, litres. */
  batchSizeL: number
  /** Mashed grain, kg. */
  grainKg: number
  boilMinutes: number
  /** L/kg */
  mashThickness: number
  /** L/kg of grain lost in the mash (absorption + deadspace). */
  grainAbsorption: number
  /** % of the pre-boil volume per hour. */
  evapRatePctPerHour: number
  /** L between the end of the boil and the fermenter. */
  trubLossL: number
}

export interface WaterPlan {
  mashWater: number
  spargeWater: number
  totalWater: number
  grainAbsorption: number
  preBoilVolume: number
  evaporationLoss: number
  postBoilVolume: number
  /** Into the fermenter, if the water is as planned. */
  fermenterVolume: number
}

/**
 * The share of the pre-boil volume left after the boil. Never below 10 %, so
 * an absurd rate x length (30 %/h for 4 h) plans a huge pre-boil rather than
 * dividing by zero or going negative.
 */
function keptThroughBoil(evapRatePctPerHour: number, boilMinutes: number): number {
  const evaporated = (evapRatePctPerHour / 100) * (boilMinutes / 60)
  return Math.max(1 - evaporated, 0.1)
}

/**
 * The water needed for a batch, unrounded. The brew-day chain backwards:
 *
 *   fermenter = batch size
 *   post-boil = fermenter + trub loss
 *   pre-boil  = post-boil / (1 - rate x hours)    -- rate is a share of pre-boil
 *   water in  = pre-boil + grain kg x absorption
 *   mash      = grain kg x thickness; sparge = the rest (never below 0)
 *
 * So the figures one brew measured, fed back in, give back that brew's
 * volumes (see the worked example in `useBatchWaterVolumes.spec.ts`).
 */
export function planWaterVolumes(p: WaterPlanInputs): WaterPlan {
  const postBoilVolume = p.batchSizeL + p.trubLossL
  const preBoilVolume = postBoilVolume / keptThroughBoil(p.evapRatePctPerHour, p.boilMinutes)
  const evaporationLoss = preBoilVolume - postBoilVolume
  const grainAbsorption = p.grainKg * p.grainAbsorption
  const mashWater = p.grainKg * p.mashThickness
  const spargeWater = Math.max(0, preBoilVolume + grainAbsorption - mashWater)
  const totalWater = mashWater + spargeWater
  return {
    mashWater,
    spargeWater,
    totalWater,
    grainAbsorption,
    preBoilVolume,
    evaporationLoss,
    postBoilVolume,
    fermenterVolume: fermenterVolumeFromWater(totalWater, p),
  }
}

/** Into the fermenter from a given total water: the same chain forwards. */
export function fermenterVolumeFromWater(
  totalWater: number,
  p: Omit<WaterPlanInputs, 'batchSizeL' | 'mashThickness'>
): number {
  const preBoil = totalWater - p.grainKg * p.grainAbsorption
  const postBoil = preBoil * keptThroughBoil(p.evapRatePctPerHour, p.boilMinutes)
  return postBoil - p.trubLossL
}

/** Where one loss figure on the card came from. */
export interface LossSourceInfo {
  /** `edited` once the brewer has typed over the figure on the card. */
  source: LossSource | 'edited'
  brews: number
  /** "measured over 3 brews", "from profile", "default", "edited here". */
  label: string
}

export interface WaterVolumesInputs {
  /** Total grain weight in kg, as the fermentables card formats it. */
  fermentablesWeight: () => string
  /** Boil length in minutes. */
  boilTime: Ref<number>
  /** Target batch size in litres. */
  batchSize: Ref<number>
  scaleFactor: Ref<number>
  equipment: Ref<WaterVolumesEquipment | null>
}

export function useBatchWaterVolumes(inputs: WaterVolumesInputs) {
  const { fermentablesWeight, boilTime, batchSize, scaleFactor, equipment } = inputs

  // Editable water loss parameters
  const waterLossParams = ref<{
    mashThickness: number
    grainAbsorption: number
    evapRate: number
    trubLoss: number
  }>({
    mashThickness: 2.5,                                // L/kg
    grainAbsorption: PLANNING_DEFAULTS.grainAbsorption, // L/kg
    evapRate: PLANNING_DEFAULTS.evapRate,              // % of pre-boil per hour
    trubLoss: PLANNING_DEFAULTS.trubLoss,              // L
  })

  // The three loss figures as the selected pot gives them, with their source.
  const resolvedLosses = computed(() => planningLosses(equipment.value))

  // Initialize loss params from equipment when selected
  watch(equipment, (equip) => {
    if (equip) {
      const losses = planningLosses(equip)
      waterLossParams.value.evapRate = losses.evapRate.value
      waterLossParams.value.trubLoss = losses.trubLoss.value
      waterLossParams.value.grainAbsorption = losses.grainAbsorption.value
    }
  }, { immediate: true })

  // A figure the brewer typed over on the card is theirs, not the pot's.
  function sourceOf(key: 'evapRate' | 'trubLoss' | 'grainAbsorption'): LossSourceInfo {
    const figure = resolvedLosses.value[key]
    if (Number(waterLossParams.value[key]) !== figure.value) {
      return { source: 'edited', brews: 0, label: tx('edited here') }
    }
    return { source: figure.source, brews: figure.brews, label: lossSourceLabel(figure) }
  }

  const lossSources = computed(() => ({
    evapRate: sourceOf('evapRate'),
    trubLoss: sourceOf('trubLoss'),
    grainAbsorption: sourceOf('grainAbsorption'),
  }))

  function planInputs(): WaterPlanInputs {
    return {
      batchSizeL: batchSize.value || 23,
      grainKg: parseFloat(fermentablesWeight()) || 5,
      boilMinutes: boilTime.value,
      mashThickness: waterLossParams.value.mashThickness,
      grainAbsorption: waterLossParams.value.grainAbsorption,
      evapRatePctPerHour: waterLossParams.value.evapRate,
      trubLossL: waterLossParams.value.trubLoss,
    }
  }

  // Water calculation state - can be manually edited
  const waterManuallyEdited = ref(false)
  const waterValues = ref({
    mashWater: 0,
    spargeWater: 0,
    totalWater: 0,
  })

  // Estimated final volume based on current inputs
  const estimatedFinalVolume = computed(() => {
    const finalVol = fermenterVolumeFromWater(waterValues.value.totalWater, planInputs())
    return Math.max(0, finalVol).toFixed(1)
  })

  // Recalculate water when loss params change
  function recalculateWater() {
    if (!waterManuallyEdited.value) {
      initializeWaterValues()
    }
  }

  // Calculated water values based on recipe and equipment
  const calculatedWater = computed(() => {
    const plan = planWaterVolumes(planInputs())
    return {
      mashWater: parseFloat(plan.mashWater.toFixed(1)),
      spargeWater: parseFloat(plan.spargeWater.toFixed(1)),
      totalWater: parseFloat(plan.totalWater.toFixed(1)),
    }
  })

  // Initialize water values from calculated
  function initializeWaterValues() {
    waterValues.value.mashWater = calculatedWater.value.mashWater
    waterValues.value.spargeWater = calculatedWater.value.spargeWater
    waterValues.value.totalWater = calculatedWater.value.totalWater
    waterManuallyEdited.value = false
  }

  // Reset water to calculated values
  function resetWaterToCalculated() {
    initializeWaterValues()
  }

  // When mash water changes, adjust sparge to maintain total
  function onMashWaterChange() {
    waterManuallyEdited.value = true
    const newMash = waterValues.value.mashWater || 0
    // Keep total the same, adjust sparge
    waterValues.value.spargeWater = Math.max(0, parseFloat((waterValues.value.totalWater - newMash).toFixed(1)))
  }

  // When sparge water changes, adjust total (mash stays based on grain)
  function onSpargeWaterChange() {
    waterManuallyEdited.value = true
    const newSparge = waterValues.value.spargeWater || 0
    // Update total = mash + sparge
    waterValues.value.totalWater = parseFloat((waterValues.value.mashWater + newSparge).toFixed(1))
  }

  // When total water changes, distribute proportionally to mash and sparge
  function onTotalWaterChange() {
    waterManuallyEdited.value = true
    const newTotal = waterValues.value.totalWater || 0
    const currentTotal = waterValues.value.mashWater + waterValues.value.spargeWater

    if (currentTotal > 0) {
      // Scale proportionally
      const ratio = newTotal / currentTotal
      waterValues.value.mashWater = parseFloat((waterValues.value.mashWater * ratio).toFixed(1))
      waterValues.value.spargeWater = parseFloat((waterValues.value.spargeWater * ratio).toFixed(1))
    } else {
      // If both were zero, split evenly
      waterValues.value.mashWater = parseFloat((newTotal * 0.4).toFixed(1))
      waterValues.value.spargeWater = parseFloat((newTotal * 0.6).toFixed(1))
    }
  }

  // Watch for scaling changes to recalculate water
  watch([scaleFactor, equipment, batchSize], () => {
    if (!waterManuallyEdited.value) {
      initializeWaterValues()
    }
  })

  // Initialize once the component is mounted (avoids setup-order issues).
  onMounted(() => {
    if (!waterManuallyEdited.value) {
      initializeWaterValues()
    }
  })

  return {
    waterLossParams,
    lossSources,
    waterManuallyEdited,
    waterValues,
    estimatedFinalVolume,
    recalculateWater,
    initializeWaterValues,
    resetWaterToCalculated,
    onMashWaterChange,
    onSpargeWaterChange,
    onTotalWaterChange,
  }
}
