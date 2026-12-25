/**
 * State and actions of the Equipment Profiles page
 * (pages/profiles/equipment/index.vue): the list, the new-profile form, the
 * edit and delete dialogs, and create / update / delete / duplicate.
 *
 * Every dialog's state lives here, on the page, so nothing is lost when a
 * dialog unmounts. Extracted from the page (#66); the list loads on mount.
 *
 * Three kinds of failure, kept apart (#626): `error` is only for a list that
 * did not load, and takes the list's place; a refused create, edit or delete
 * is `formError`, shown in the open dialog with the server's own sentence; a
 * refused duplicate is `actionError`, shown above the list. A refused save
 * used to land in `error` and replace the list with "Failed to create
 * equipment profile".
 */
import { onMounted, ref, watch } from 'vue'
import type { MeasuredSuggestion } from '@/composables/brewVolumes'
import {
  equipmentWriteBody,
  newEquipmentProfileForm,
  type EquipmentProfileRow,
} from '@/composables/equipmentProfilePage'
import { useEquipment } from '@/composables/useEquipment'
import { errorMessage } from '@/lib/errors'
import { tx } from '@/lib/translate'

export function useEquipmentProfilesPage() {
  const {
    listEquipmentProfiles,
    createEquipment: postEquipment,
    updateEquipment: putEquipment,
    deleteEquipment: removeEquipment,
  } = useEquipment()

  // State
  const equipment = ref<EquipmentProfileRow[]>([])
  const selectedEquipment = ref<EquipmentProfileRow | null>(null)
  const editDialogOpen = ref(false)
  const deleteDialogOpen = ref(false)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const formError = ref<string | null>(null)
  const actionError = ref<string | null>(null)

  // New equipment form
  const newEquipmentDialog = ref(false)
  const newEquipment = ref<Partial<EquipmentProfileRow>>(
    newEquipmentProfileForm()
  )

  // A dialog opens without the last one's refusal (the New Profile button
  // opens its dialog itself, so this watches rather than the open functions).
  watch([newEquipmentDialog, editDialogOpen, deleteDialogOpen], (now, before) => {
    if (now.some((isOpen, i) => isOpen && !before[i])) formError.value = null
  })

  // Load equipment profiles
  const fetchEquipment = async () => {
    loading.value = true
    error.value = null

    try {
      equipment.value = await listEquipmentProfiles()
    } catch (err) {
      error.value = tx('Failed to load equipment profiles')
      console.error('Error fetching equipment:', err)
    } finally {
      loading.value = false
    }
  }

  // Reset new equipment form
  const resetNewEquipmentForm = () => {
    newEquipment.value = newEquipmentProfileForm()
  }

  // A refused save says why, in the dialog: the server's sentence (an
  // ApiError's message), else the page's own words when there was no answer.
  const refused = (err: unknown, fallback: string) => {
    formError.value = errorMessage(err, fallback)
    console.error(`${fallback}:`, err)
  }

  // Create new equipment profile
  const createEquipment = async () => {
    formError.value = null
    try {
      await postEquipment(equipmentWriteBody(newEquipment.value))
    } catch (err) {
      refused(err, tx('Failed to create equipment profile'))
      return
    }
    newEquipmentDialog.value = false
    resetNewEquipmentForm()
    await fetchEquipment()
  }

  // Update equipment profile
  const updateEquipment = async () => {
    if (!selectedEquipment.value?.id) return

    formError.value = null
    try {
      await putEquipment(
        selectedEquipment.value.id,
        // The dialog holds the fetched row: not its id or the measured
        // figures, which are read-only and would be a 422 (#430).
        equipmentWriteBody(selectedEquipment.value)
      )
    } catch (err) {
      refused(err, tx('Failed to update equipment profile'))
      return
    }
    editDialogOpen.value = false
    await fetchEquipment()
  }

  // Delete equipment profile
  const deleteEquipment = async () => {
    if (!selectedEquipment.value?.id) return

    formError.value = null
    try {
      await removeEquipment(selectedEquipment.value.id)
    } catch (err) {
      refused(err, tx('Failed to delete equipment profile'))
      return
    }
    deleteDialogOpen.value = false
    selectedEquipment.value = null
    await fetchEquipment()
  }

  // Duplicate equipment profile
  const duplicateEquipment = async (item: EquipmentProfileRow) => {
    // The settings only: not the id or the measured figures (#430).
    const duplicate = {
      ...equipmentWriteBody(item),
      name: `${item.name} (Copy)`,
    }

    actionError.value = null
    try {
      await postEquipment(duplicate)
    } catch (err) {
      actionError.value = errorMessage(
        err,
        tx('Failed to duplicate equipment profile')
      )
      console.error('Error duplicating equipment:', err)
      return
    }
    await fetchEquipment()
  }

  // Copy one measured figure into the profile (#457). Only that field is
  // sent -- the PUT writes only the keys it is given -- so nothing else on
  // the profile can be overwritten by a stale copy of the row. Asked for
  // from the card, after its own "Set it". A refusal is said above the list,
  // like a refused duplicate.
  const applyMeasured = async (item: EquipmentProfileRow, suggestion: MeasuredSuggestion) => {
    actionError.value = null
    try {
      await putEquipment(item.id, { [suggestion.field]: suggestion.value })
    } catch (err) {
      actionError.value = errorMessage(err, tx('Failed to update equipment profile'))
      console.error('Error applying a measured figure:', err)
      return
    }
    await fetchEquipment()
  }

  // Open edit dialog
  const openEditDialog = (equipmentItem: EquipmentProfileRow) => {
    selectedEquipment.value = { ...equipmentItem }
    editDialogOpen.value = true
  }

  // Open delete dialog
  const openDeleteDialog = (equipmentItem: EquipmentProfileRow) => {
    selectedEquipment.value = equipmentItem
    deleteDialogOpen.value = true
  }

  // Load data on mount
  onMounted(() => {
    fetchEquipment()
  })

  return {
    equipment,
    selectedEquipment,
    editDialogOpen,
    deleteDialogOpen,
    loading,
    error,
    formError,
    actionError,
    newEquipmentDialog,
    newEquipment,
    fetchEquipment,
    createEquipment,
    updateEquipment,
    deleteEquipment,
    duplicateEquipment,
    applyMeasured,
    openEditDialog,
    openDeleteDialog,
    resetNewEquipmentForm,
  }
}
