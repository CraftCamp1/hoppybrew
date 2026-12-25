/**
 * State and actions of the Water Profiles page (pages/profiles/water.vue):
 * the list and its tab filter, the create/edit form, the viewer with its
 * style overlay (#135), save and delete.
 *
 * Every dialog's state lives here, on the page, so nothing is lost when a
 * dialog unmounts. Extracted from the page (#66): on mount the list is asked
 * for first, then the style targets.
 *
 * `error` is only for a list that did not load, and takes the table's place.
 * A refused save is `formError`, said in the open dialog; a refused delete is
 * `actionError`, said above the table, which stays (#626). Both used to land
 * in `error` and replace the table.
 */
import { computed, onMounted, ref } from 'vue'
import { useApi } from '@/composables/useApi'
import {
  blankWaterProfileForm,
  filterWaterProfiles,
  waterProfileFormFrom,
  type WaterProfileForm,
  type WaterProfileRow,
  type WaterStyleTarget,
  waterProfileWriteBody,
} from '@/composables/waterProfilePage'
import { tx } from '@/lib/translate'

/** A thrown value's `message`, read the way `e.message` read it. */
const thrownMessage = (e: unknown) => (e as { message?: string }).message

export function useWaterProfilesPage() {
  const api = useApi()
  const profiles = ref<WaterProfileRow[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)
  const formError = ref<string | null>(null)
  const actionError = ref<string | null>(null)
  const dialogOpen = ref(false)
  const viewDialogOpen = ref(false)
  const saving = ref(false)
  const isEditing = ref(false)
  const selectedProfile = ref<WaterProfileRow | null>(null)
  const filterType = ref<'source' | 'target' | null>(null)

  const filteredProfiles = computed(() =>
    filterWaterProfiles(profiles.value, filterType.value)
  )

  // Style-based recommended ion ranges for the radar overlay (#135).
  const styleTargets = ref<Record<string, WaterStyleTarget>>({})
  const selectedStyleKey = ref('')
  const selectedTarget = computed(() =>
    selectedStyleKey.value
      ? styleTargets.value[selectedStyleKey.value] || null
      : null
  )

  const fetchStyleTargets = async () => {
    try {
      const res = await api.get<{ families: Record<string, WaterStyleTarget> }>(
        '/water-profiles/style-targets'
      )
      if (!res.error.value) styleTargets.value = res.data.value?.families || {}
    } catch {
      /* non-fatal: radar still renders without the recommended band */
    }
  }

  const formData = ref<WaterProfileForm>(blankWaterProfileForm())

  const fetchProfiles = async () => {
    loading.value = true
    error.value = null

    try {
      const response = await api.get<WaterProfileRow[]>('/water-profiles')

      if (response.error.value) {
        error.value = response.error.value || tx('Failed to load water profiles')
        profiles.value = []
      } else {
        profiles.value = response.data.value || []
      }
    } catch (e) {
      error.value = thrownMessage(e) || tx('Failed to load water profiles')
    } finally {
      loading.value = false
    }
  }

  const openCreateDialog = () => {
    isEditing.value = false
    formData.value = blankWaterProfileForm()
    formError.value = null
    dialogOpen.value = true
  }

  const viewProfile = (profile: WaterProfileRow) => {
    selectedProfile.value = profile
    viewDialogOpen.value = true
  }

  const editProfile = (profile: WaterProfileRow) => {
    if (profile.is_default) return

    isEditing.value = true
    selectedProfile.value = profile
    formData.value = waterProfileFormFrom(profile)
    formError.value = null
    dialogOpen.value = true
  }

  const applyProfile = async (_profile: WaterProfileRow) => {
    // Placeholder hook for applying the profile to a recipe or batch
  }

  const saveProfile = async () => {
    saving.value = true
    formError.value = null
    const body = waterProfileWriteBody(formData.value)
    // The dialog says why a save was refused, so no toast on top of it.
    const quiet = { toastOnError: false }

    try {
      if (isEditing.value && selectedProfile.value) {
        const response = await api.put<WaterProfileRow>(
          `/water-profiles/${selectedProfile.value.id}`,
          body,
          quiet
        )

        if (response.error.value) {
          formError.value =
            response.error.value || tx('Failed to update water profile')
          return
        }
      } else {
        const response = await api.post<WaterProfileRow>(
          '/water-profiles',
          body,
          quiet
        )

        if (response.error.value) {
          formError.value =
            response.error.value || tx('Failed to create water profile')
          return
        }
      }

      dialogOpen.value = false
      await fetchProfiles()
    } catch (e) {
      formError.value = thrownMessage(e) || tx('Failed to save water profile')
    } finally {
      saving.value = false
    }
  }

  const deleteProfile = async (profile: WaterProfileRow) => {
    if (profile.is_default) return

    if (!confirm(tx('Are you sure you want to delete "{0}"?', [profile.name]))) {
      return
    }

    actionError.value = null
    try {
      const response = await api.delete(`/water-profiles/${profile.id}`, {
        toastOnError: false,
      })

      if (response.error.value) {
        actionError.value =
          response.error.value || tx('Failed to delete water profile')
        return
      }

      await fetchProfiles()
    } catch (e) {
      actionError.value = thrownMessage(e) || tx('Failed to delete water profile')
    }
  }

  onMounted(() => {
    fetchProfiles()
    fetchStyleTargets()
  })

  return {
    profiles,
    loading,
    error,
    formError,
    actionError,
    dialogOpen,
    viewDialogOpen,
    saving,
    isEditing,
    selectedProfile,
    filterType,
    filteredProfiles,
    styleTargets,
    selectedStyleKey,
    selectedTarget,
    formData,
    fetchProfiles,
    fetchStyleTargets,
    openCreateDialog,
    viewProfile,
    editProfile,
    applyProfile,
    saveProfile,
    deleteProfile,
  }
}
