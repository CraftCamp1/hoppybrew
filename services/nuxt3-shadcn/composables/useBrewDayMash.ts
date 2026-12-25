/**
 * The Mashing card's data (#66): the mash profile's steps, the ramp-to-boil
 * step, the actual ramp/temp boxes, the equipment's learned heat profile, the
 * temperature chart and the sparge-water lead time.
 *
 * Extracted from BrewDayWorkflow.vue. Called from the workflow's setup, so
 * the steps and the half-typed actual boxes survive the card being collapsed.
 */
import { computed, reactive, ref } from 'vue'
import { errorMessageFrom, onRefused } from '@/composables/useApi'
import { useEquipment } from '@/composables/useEquipment'
import { useMashProfiles } from '@/composables/useMashProfiles'
import { useToast } from '@/composables/useToast'
import { RAMP_TO_BOIL_TEMP, type BrewDayBatchSource, type BrewDayState } from '@/composables/brewDay'
import {
  foldLearnedRamps,
  hasAnyMashActual,
  learnedRampFor,
  mashStepKey,
  plannedMashEndMinutes,
  spargeHeatAtMinutes,
  toMashActualChartSteps,
  toMashChartSteps,
  type BrewDayMashStep,
  type LearnedRamps,
} from '@/composables/brewDayMash'
import { tx } from '@/lib/translate'

/** The equipment profile as the brew day reads it: its name and learned ramps. */
export interface BrewDayEquipment {
  name?: string | null
  heat_profile?: { ramps?: LearnedRamps | null; updatedAt?: string } | null
}

/** What to tell the brewer when a request got no answer at all. */
export const brewDayFailureText = (e: unknown) =>
  e instanceof Error && e.message ? e.message : tx('The request did not reach the server.')

export function useBrewDayMash(batch: BrewDayBatchSource, state: BrewDayState) {
  const { listMashSteps, addMashStep } = useMashProfiles()
  const { getEquipment, updateEquipment } = useEquipment()
  // Failed writes the brewer asked for (ramp-to-boil, learned ramps) are shown
  // here, the app's one toast queue (#528).
  const brewDayToast = useToast()

  const mashSteps = ref<BrewDayMashStep[]>([])
  async function loadMashSteps() {
    const id = batch()?.mash_profile_id
    if (!id) {
      mashSteps.value = []
      return
    }
    try {
      // A refused request, and no answer at all, both leave no steps.
      mashSteps.value = await listMashSteps<BrewDayMashStep>(id)
    } catch {
      mashSteps.value = []
    }
    syncActualInputs()
  }
  const totalMashTime = computed(() =>
    mashSteps.value.reduce((sum, s) => sum + (Number(s.step_time) || 0), 0)
  )

  // ── Ramp to boil: end the profile at 100°C so it flows into the Boil phase ──
  // The mash profile only takes you to mash-out; appending a 100°C "ramp to boil"
  // step (persisted on the profile) makes the heat curve continuous through to
  // the boil. The ramp_time is just an estimate — the actuals below correct it.
  const hasRampToBoil = computed(() =>
    mashSteps.value.some((s) => (Number(s.step_temp) || 0) >= 99)
  )
  const addingRampToBoil = ref(false)
  async function addRampToBoilStep() {
    const id = batch()?.mash_profile_id
    if (!id || hasRampToBoil.value || addingRampToBoil.value) return
    addingRampToBoil.value = true
    try {
      // A refused add used to be logged and nothing else, so the button simply
      // did nothing (#528). Now the brewer is told why, and the steps are not
      // reloaded: nothing changed, and a reload would rewrite the actual
      // ramp/temp boxes from the saved state, losing a half-typed value.
      const added = await addMashStep(id, {
        name: 'Ramp to boil',
        type: 'Temperature',
        step_temp: RAMP_TO_BOIL_TEMP,
        step_time: 0,
        ramp_time: 15,
      }).then(
        () => true,
        onRefused((refused) => {
          console.error('Failed to add ramp-to-boil step:', refused)
          brewDayToast.error(
            errorMessageFrom(refused.body, tx('The server refused it (HTTP {0}).', [refused.status])),
            { title: tx('Ramp-to-boil step not added') }
          )
          return false
        })
      )
      if (added) await loadMashSteps()
    } catch (e) {
      console.error('Failed to add ramp-to-boil step:', e)
      brewDayToast.error(brewDayFailureText(e), { title: tx('Ramp-to-boil step not added') })
    } finally {
      addingRampToBoil.value = false
    }
  }

  // ── Actual step times/temps: fill in what really happened, correct the curve ──
  // String-mirrored inputs (so partial decimals like "6." are typeable), parsed
  // into numeric state.mashActuals for the chart overlay + future learning.
  const mashActualInputs = reactive<Record<string, { ramp: string; temp: string }>>({})
  function syncActualInputs() {
    mashSteps.value.forEach((s, i) => {
      const key = mashStepKey(s, i)
      const a = state.mashActuals[key]
      mashActualInputs[key] = {
        ramp: a?.ramp != null ? String(a.ramp) : '',
        temp: a?.temp != null ? String(a.temp) : '',
      }
    })
  }
  function onMashActual(key: string, field: 'ramp' | 'temp', v: string) {
    if (!mashActualInputs[key]) mashActualInputs[key] = { ramp: '', temp: '' }
    mashActualInputs[key][field] = v
    const n = parseFloat(v)
    const parsed = v.trim() === '' || !Number.isFinite(n) ? null : n
    const cur = state.mashActuals[key] || { ramp: null, temp: null }
    state.mashActuals[key] = { ...cur, [field]: parsed }
  }

  // ── Learn the gear: the actual ramps teach this equipment's heat profile ──────
  // We load the batch's equipment profile separately (like the water profile) and
  // read its learned `heat_profile.ramps` (keyed by target step temp). Those
  // pre-fill future batches' planned ramps; saving folds this batch's actuals into
  // the running average.
  const equipment = ref<BrewDayEquipment | null>(null)
  async function loadEquipment() {
    const id = batch()?.equipment_id
    if (!id) {
      equipment.value = null
      return
    }
    try {
      equipment.value = await getEquipment<BrewDayEquipment>(id)
    } catch {
      equipment.value = null
    }
  }
  const equipmentName = computed(() => equipment.value?.name || tx('this gear'))
  const learnedRamps = computed<LearnedRamps>(() => equipment.value?.heat_profile?.ramps || {})
  // Learned ramp (minutes) the gear typically takes to reach a given step temp.
  const learnedRamp = (stepTemp: unknown) => learnedRampFor(learnedRamps.value, stepTemp)
  const hasLearnedProfile = computed(() => Object.keys(learnedRamps.value).length > 0)
  const learnedSampleCount = computed(() =>
    Math.max(0, ...Object.values(learnedRamps.value).map((r) => r.n || 0), 0)
  )
  const savingLearned = ref(false)
  const learnedSavedAt = ref<number | null>(null)
  async function saveLearnedRamps() {
    const id = batch()?.equipment_id
    if (!id || savingLearned.value) return
    savingLearned.value = true
    try {
      const heat_profile = {
        ramps: foldLearnedRamps(learnedRamps.value, mashSteps.value, state.mashActuals),
        updatedAt: new Date().toISOString(),
      }
      // A refused save used to change nothing on screen, so it looked like the
      // click was lost (#528). The brewer now gets the server's reason; the
      // recorded ramps stay in their boxes to save again.
      const saved = await updateEquipment(id, { heat_profile }).then(
        () => true,
        onRefused((refused) => {
          console.error('Failed to save learned ramps:', refused)
          brewDayToast.error(
            errorMessageFrom(refused.body, tx('The server refused it (HTTP {0}).', [refused.status])),
            { title: tx('Ramps not saved to {0}', [equipmentName.value]) }
          )
          return false
        })
      )
      if (saved) {
        await loadEquipment()
        learnedSavedAt.value = Date.now()
      } else {
        learnedSavedAt.value = null
      }
    } catch (e) {
      console.error('Failed to save learned ramps:', e)
      learnedSavedAt.value = null
      brewDayToast.error(brewDayFailureText(e), { title: tx('Ramps not saved to {0}', [equipmentName.value]) })
    } finally {
      savingLearned.value = false
    }
  }

  // ── Graph data ──────────────────────────────────────────────────────────────
  // Mash steps → temperature-profile chart shape ({name, temperature, hold, ramp}).
  const mashChartSteps = computed(() => toMashChartSteps(mashSteps.value, learnedRamps.value))
  // "As-brewed" overlay: only shown once at least one actual exists, so the
  // chart starts as plan-only and gains the real curve as you log it.
  const hasMashActuals = computed(() => hasAnyMashActual(mashSteps.value, state.mashActuals))
  const mashActualChartSteps = computed(() =>
    toMashActualChartSteps(mashSteps.value, state.mashActuals)
  )
  // Planned mash length including ramps, up to mash-out.
  const plannedMashEndMin = computed(() => plannedMashEndMinutes(mashChartSteps.value))
  // Minutes into the mash at which to start heating the sparge water.
  const spargeHeatAtMin = computed(() =>
    spargeHeatAtMinutes(state.spargeHeatMinutes, plannedMashEndMin.value)
  )

  return {
    mashSteps,
    loadMashSteps,
    totalMashTime,
    hasRampToBoil,
    addingRampToBoil,
    addRampToBoilStep,
    mashActualInputs,
    onMashActual,
    equipment,
    loadEquipment,
    equipmentName,
    learnedRamps,
    learnedRamp,
    hasLearnedProfile,
    learnedSampleCount,
    savingLearned,
    learnedSavedAt,
    saveLearnedRamps,
    mashChartSteps,
    hasMashActuals,
    mashActualChartSteps,
    plannedMashEndMin,
    spargeHeatAtMin,
  }
}
