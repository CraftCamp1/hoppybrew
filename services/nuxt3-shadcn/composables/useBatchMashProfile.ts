/**
 * The mash profile a batch is planned with, and its steps (#25).
 *
 * Extracted from `BatchPlanningPhase.vue` (#66) with no change in behaviour.
 * `BatchMashProfileCard` draws it; this owns the list, the selection and the
 * step maths. The parent still decides when to load: it calls
 * `fetchMashProfiles` and `restoreMashSelection` from its `onMounted`, in the
 * same order as before.
 */
import { computed, ref, watch, type Ref } from 'vue'

// Mash profile selection state (profiles live under /profiles/mash)
export interface MashProfileSummary {
  id: string
  name: string
}
interface MashStepApi {
  id: number
  name: string | null
  step_time: number | null
  step_temp: number | null
  ramp_time: number | null
  end_temp: number | null
  description: string | null
}

type MashStepView = {
  name: string
  temperature: number
  time: number
  description?: string
  rampTime?: number
}

const mashRampRateCPerMin = 1.0

/** The field of the batch this reads (#239); the card passes the whole batch. */
export interface MashProfileBatch {
  mash_profile_id?: number | string | null
}

export function useBatchMashProfile(
  batch: Ref<MashProfileBatch | null | undefined>,
  onSave: (payload: { mash_profile_id: number }) => void,
  buildUrl: (path: string) => string,
  storageKey: (suffix: string) => string
) {
  const mashProfiles = ref<MashProfileSummary[]>([])
  const loadingMashProfiles = ref(false)
  const selectedMashProfileId = ref<string | null>(null)
  const mashProfileSteps = ref<MashStepApi[]>([])

  async function fetchMashProfiles() {
    try {
      loadingMashProfiles.value = true
      const response = await fetch(buildUrl('/mash'))
      if (response.ok) {
        const profiles: { id: number | string; name?: string | null }[] | null =
          await response.json()
        mashProfiles.value = (profiles || []).map((p) => ({
          id: String(p.id),
          name: String(p.name || 'Unnamed mash profile'),
        }))
      }
    } catch (error) {
      console.error('Failed to fetch mash profiles:', error)
    } finally {
      loadingMashProfiles.value = false
    }
  }

  async function fetchMashSteps(profileId: string) {
    try {
      const response = await fetch(buildUrl(`/mash/${profileId}/steps`))
      if (response.ok) {
        mashProfileSteps.value = await response.json()
      } else {
        mashProfileSteps.value = []
      }
    } catch (error) {
      console.error('Failed to fetch mash steps:', error)
      mashProfileSteps.value = []
    }
  }

  function handleMashProfileSelection(profileId: string) {
    selectedMashProfileId.value = profileId
    onSave({ mash_profile_id: parseInt(profileId) })
    fetchMashSteps(profileId)
  }

  async function refreshMashProfiles() {
    await fetchMashProfiles()
    if (selectedMashProfileId.value) {
      await fetchMashSteps(selectedMashProfileId.value)
    }
  }

  watch(
    () => batch.value?.mash_profile_id,
    (id) => {
      if (id == null) return
      const asString = String(id)
      if (selectedMashProfileId.value !== asString) {
        selectedMashProfileId.value = asString
        fetchMashSteps(asString)
      }
    }
  )

  /** Restore the batch's selection (prefer the DB-backed field; fall back to localStorage). */
  function restoreMashSelection() {
    const mashFromBatch = batch.value?.mash_profile_id != null ? String(batch.value.mash_profile_id) : null

    if (mashFromBatch) {
      selectedMashProfileId.value = mashFromBatch
      fetchMashSteps(mashFromBatch)
    } else {
      try {
        if (typeof window !== 'undefined') {
          const savedMash = window.localStorage.getItem(storageKey('mashProfileId'))
          if (savedMash) {
            selectedMashProfileId.value = savedMash
            fetchMashSteps(savedMash)
          }
        }
      } catch {
        // ignore localStorage errors
      }
    }
  }

  const mashSteps = computed<MashStepView[]>(() => {
    const fromProfile = mashProfileSteps.value
      .filter((s) => s.step_temp != null && s.step_time != null)
      .map((s) => ({
        name: s.name || 'Mash Step',
        temperature: Number(s.step_temp),
        time: Number(s.step_time),
        description: s.description || undefined,
        rampTime: s.ramp_time != null ? Number(s.ramp_time) : undefined,
      }))

    return fromProfile
  })

  // Normalized steps for the shared ProfileTemperatureChart (#99): ramp time is
  // taken from the step or derived from the temperature delta at the mash ramp rate.
  const mashChartSteps = computed(() =>
    mashSteps.value.map((s, i) => {
      const prevTemp = i > 0 ? mashSteps.value[i - 1].temperature : s.temperature
      const ramp =
        s.rampTime ??
        (i > 0 ? Math.abs(s.temperature - prevTemp) / mashRampRateCPerMin : 0)
      return { name: s.name, temperature: s.temperature, hold: s.time, ramp }
    })
  )

  const totalMashRestMinutes = computed(() =>
    mashSteps.value.reduce((total, step) => total + step.time, 0)
  )

  const totalMashRampMinutes = computed(() => {
    if (mashSteps.value.length < 2) return 0
    let total = 0
    for (let idx = 1; idx < mashSteps.value.length; idx++) {
      const delta = Math.abs(mashSteps.value[idx].temperature - mashSteps.value[idx - 1].temperature)
      total += mashSteps.value[idx].rampTime ?? delta / mashRampRateCPerMin
    }
    return total
  })

  const totalMashTime = computed(() =>
    Math.round(totalMashRestMinutes.value + totalMashRampMinutes.value)
  )

  return {
    mashProfiles,
    loadingMashProfiles,
    selectedMashProfileId,
    mashSteps,
    mashChartSteps,
    totalMashTime,
    fetchMashProfiles,
    handleMashProfileSelection,
    refreshMashProfiles,
    restoreMashSelection,
  }
}
