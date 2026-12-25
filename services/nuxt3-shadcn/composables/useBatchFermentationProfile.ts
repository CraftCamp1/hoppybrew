/**
 * The fermentation profile a batch is planned with, and its steps.
 *
 * Extracted from `BatchPlanningPhase.vue` (#66) with no change in behaviour.
 * `BatchFermentationProfileCard` draws it; this owns the list, the selection
 * (DB-backed, with a localStorage fallback) and the step view. The parent
 * still decides when to load: it calls `fetchFermentationProfiles` and
 * `restoreFermentationSelection` from its `onMounted`, in the same order as
 * before.
 */
import { computed, ref, watch, type Ref } from 'vue'
import { tx } from '@/lib/translate'

/** The field of the batch this reads (#239); the card passes the whole batch. */
export interface FermentationProfileBatch {
  fermentation_profile_id?: number | string | null
}

// Fermentation profile selection state (profiles live under /profiles/fermentation)
interface FermentationProfileSummary {
  id: number
  name: string
  description?: string | null
  is_pressurized?: boolean
  is_template?: boolean
}

interface FermentationStepApi {
  id: number
  fermentation_profile_id: number
  step_order: number
  name: string | null
  step_type: string
  temperature: number | string | null
  duration_days: number | null
  ramp_days: number | null
  pressure_psi: number | string | null
  notes: string | null
}

type FermentationStepView = {
  stepOrder: number
  name: string
  stepType: string
  stepTypeLabel: string
  temperature: number
  durationDays: number
  rampDays: number
  pressurePsi?: number
  notes?: string
}

function stepTypeLabel(stepType: string): string {
  const normalized = String(stepType || '').toLowerCase()
  const labels: Record<string, string> = {
    primary: tx('Primary fermentation'),
    secondary: tx('Secondary fermentation'),
    conditioning: tx('Conditioning'),
    cold_crash: tx('Cold crash'),
    diacetyl_rest: tx('Diacetyl rest'),
    lagering: tx('Lagering'),
  }
  return labels[normalized] || tx('Fermentation')
}

export function useBatchFermentationProfile(
  batch: Ref<FermentationProfileBatch | null | undefined>,
  onSave: (payload: { fermentation_profile_id: number }) => void,
  buildUrl: (path: string) => string,
  storageKey: (suffix: string) => string
) {
  const fermentationProfiles = ref<FermentationProfileSummary[]>([])
  const loadingFermentationProfiles = ref(false)
  const selectedFermentationProfileId = ref<string | null>(null)
  const fermentationProfileSteps = ref<FermentationStepApi[]>([])

  const fermentationTotalDays = computed(() => {
    if (fermentationProfileSteps.value.length === 0) return 0
    let total = 0
    for (const step of fermentationProfileSteps.value) {
      total += Number(step.duration_days || 0)
      total += Number(step.ramp_days || 0)
    }
    return total
  })

  const fermentationStepsView = computed<FermentationStepView[]>(() => {
    if (!selectedFermentationProfileId.value) return []

    const steps = fermentationProfileSteps.value
      .slice()
      .sort((a, b) => Number(a.step_order) - Number(b.step_order))
      .filter((s) => s.temperature != null)
      .map((s) => {
        const temperature = Number(s.temperature)
        const pressurePsiRaw = s.pressure_psi != null ? Number(s.pressure_psi) : null
        return {
          stepOrder: Number(s.step_order || 0),
          name: s.name || 'Fermentation Step',
          stepType: String(s.step_type || 'primary'),
          stepTypeLabel: stepTypeLabel(String(s.step_type || 'primary')),
          temperature: Number.isFinite(temperature) ? temperature : 0,
          durationDays: Number(s.duration_days || 0),
          rampDays: Number(s.ramp_days || 0),
          pressurePsi: pressurePsiRaw != null && Number.isFinite(pressurePsiRaw) ? pressurePsiRaw : undefined,
          notes: s.notes || undefined,
        }
      })

    return steps
  })

  const selectedFermentationProfile = computed(() => {
    if (!selectedFermentationProfileId.value) return null
    return (
      fermentationProfiles.value.find(
        (p) => String(p.id) === selectedFermentationProfileId.value
      ) || null
    )
  })

  const fermentationIsPressurized = computed(() => {
    if (selectedFermentationProfile.value?.is_pressurized) return true
    return fermentationStepsView.value.some((s) => s.pressurePsi != null)
  })

  // Normalized steps for the shared ProfileTemperatureChart (#99); time unit = days.
  const fermentationChartSteps = computed(() =>
    fermentationStepsView.value.map((s) => ({
      name: s.name,
      temperature: s.temperature,
      hold: s.durationDays,
      ramp: s.rampDays,
    }))
  )

  async function fetchFermentationProfiles() {
    try {
      loadingFermentationProfiles.value = true
      const response = await fetch(buildUrl('/fermentation-profiles'))
      if (response.ok) {
        const profiles:
          | {
              id: number | string
              name?: string | null
              description?: string | null
              is_pressurized?: boolean | null
              is_template?: boolean | null
            }[]
          | null = await response.json()
        fermentationProfiles.value = (profiles || []).map((p) => ({
          id: Number(p.id),
          name: String(p.name || tx('Unnamed fermentation profile')),
          description: p.description ?? null,
          is_pressurized: Boolean(p.is_pressurized),
          is_template: Boolean(p.is_template),
        }))
      } else {
        fermentationProfiles.value = []
      }
    } catch (error) {
      console.error('Failed to fetch fermentation profiles:', error)
      fermentationProfiles.value = []
    } finally {
      loadingFermentationProfiles.value = false
    }
  }

  async function fetchFermentationSteps(profileId: string) {
    try {
      const response = await fetch(buildUrl(`/fermentation-profiles/${profileId}/steps`))
      if (response.ok) {
        fermentationProfileSteps.value = await response.json()
      } else {
        fermentationProfileSteps.value = []
      }
    } catch (error) {
      console.error('Failed to fetch fermentation steps:', error)
      fermentationProfileSteps.value = []
    }
  }

  function handleFermentationProfileSelection(profileId: string) {
    selectedFermentationProfileId.value = profileId
    try {
      if (typeof window !== 'undefined') {
        window.localStorage.setItem(storageKey('fermentationProfileId'), profileId)
      }
    } catch {
      // ignore localStorage errors
    }
    onSave({ fermentation_profile_id: parseInt(profileId) })
    fetchFermentationSteps(profileId)
  }

  async function refreshFermentationProfiles() {
    await fetchFermentationProfiles()
    if (selectedFermentationProfileId.value) {
      await fetchFermentationSteps(selectedFermentationProfileId.value)
    }
  }

  watch(
    () => batch.value?.fermentation_profile_id,
    (id) => {
      if (id == null) return
      const asString = String(id)
      if (selectedFermentationProfileId.value !== asString) {
        selectedFermentationProfileId.value = asString
        fetchFermentationSteps(asString)
      }
    }
  )

  /** Restore the batch's selection (prefer the DB-backed field; fall back to localStorage). */
  function restoreFermentationSelection() {
    const fermentationFromBatch =
      batch.value?.fermentation_profile_id != null
        ? String(batch.value.fermentation_profile_id)
        : null

    if (fermentationFromBatch) {
      selectedFermentationProfileId.value = fermentationFromBatch
      fetchFermentationSteps(fermentationFromBatch)
    } else {
      try {
        if (typeof window !== 'undefined') {
          const savedFermentation = window.localStorage.getItem(
            storageKey('fermentationProfileId')
          )
          if (savedFermentation) {
            selectedFermentationProfileId.value = savedFermentation
            fetchFermentationSteps(savedFermentation)
          }
        }
      } catch {
        // ignore localStorage errors
      }
    }
  }

  return {
    fermentationProfiles,
    loadingFermentationProfiles,
    selectedFermentationProfileId,
    fermentationStepsView,
    fermentationChartSteps,
    fermentationIsPressurized,
    fermentationTotalDays,
    fetchFermentationProfiles,
    handleFermentationProfileSelection,
    refreshFermentationProfiles,
    restoreFermentationSelection,
  }
}
