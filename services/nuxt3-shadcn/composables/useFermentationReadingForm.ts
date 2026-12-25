/**
 * The fermentation tracker's Add/Edit Reading dialog: its open state, the
 * reading being edited, the form, and saving or deleting a reading.
 *
 * Extracted from `FermentationTracker.vue` (#66) with the requests and the
 * messages unchanged. The form's request body is `readingPayload` in
 * `fermentationTracker.ts`.
 */
import { fromServer } from '@/lib/translateServer'
import { computed, ref, watch, type Ref } from 'vue'
import { onRefused, refusedAs } from '@/composables/useApi'
import { toLocalInput } from '@/composables/batchAnnotations'
import { useFermentationReadings } from '@/composables/useFermentationReadings'
import {
  emptyReadingForm,
  readingFormFrom,
  readingPayload,
  type EditableReading,
  type ReadingForm,
} from '@/composables/fermentationTracker'
import { errorMessage } from '@/lib/errors'
import { tx } from '@/lib/translate'

export interface FermentationReadingFormOptions {
  batchId: () => number | string
  readings: Ref<EditableReading[]>
  feedingDevices: Ref<unknown[]>
  refreshData: () => Promise<void>
  /**
   * A new reading need not name a fermenter even with devices assigned: on
   * the conditioning page the beer is in kegs, and a keg reading belongs to
   * none of the fermenters' devices.
   */
  fermenterOptional?: () => boolean
}

export function useFermentationReadingForm(o: FermentationReadingFormOptions) {
  const {
    addReading,
    updateReading,
    deleteReading: deleteOneReading,
  } = useFermentationReadings()

  const showReadingDialog = ref(false)
  const editingReading = ref<EditableReading | null>(null)
  const formData = ref<ReadingForm>(emptyReadingForm())

  // Only a new reading asks: an edit keeps the fermenter it was filed under.
  const fermenterRequired = computed(
    () =>
      !editingReading.value &&
      o.feedingDevices.value.length > 0 &&
      !(o.fermenterOptional?.() ?? false)
  )

  const resetForm = () => {
    editingReading.value = null
    formData.value = emptyReadingForm()
  }

  const saveReading = async () => {
    try {
      if (fermenterRequired.value && !formData.value.device_id) {
        alert(tx('Choose the fermenter this reading was taken from.'))
        return
      }
      const data = readingPayload(formData.value, editingReading.value)

      const save = editingReading.value
        ? updateReading(editingReading.value.id, data)
        : addReading(o.batchId(), data)
      await save.catch(
        onRefused((refused) => {
          // The backend explains a refusal (wrong fermenter, a reading already
          // at that exact time); show that rather than a bare "failed".
          const detail = (refused.body as { detail?: unknown } | null)?.detail
          throw new Error(
            typeof detail === 'string' ? fromServer(detail) : tx('Failed to save reading')
          )
        })
      )

      showReadingDialog.value = false
      resetForm()
      await o.refreshData()
    } catch (err) {
      alert(tx('Error saving reading: {0}', [errorMessage(err, String(err))]))
    }
  }

  const editReading = (reading: EditableReading) => {
    editingReading.value = reading
    formData.value = readingFormFrom(reading)
    showReadingDialog.value = true
  }

  /** A click on a chart point opens the reading behind it (edit, hide, delete). */
  const openReadingById = (readingId: number) => {
    const reading = o.readings.value.find((r) => r.id === readingId)
    if (reading) editReading(reading)
  }

  const deleteReading = async (readingId: number) => {
    if (!confirm(tx('Are you sure you want to delete this reading?'))) return

    try {
      await deleteOneReading(readingId).catch(
        refusedAs(tx('Failed to delete reading'))
      )

      if (editingReading.value?.id === readingId) showReadingDialog.value = false
      await o.refreshData()
    } catch (err) {
      alert(tx('Error deleting reading: {0}', [errorMessage(err, String(err))]))
    }
  }

  watch(showReadingDialog, (newVal) => {
    if (!newVal) {
      resetForm()
    } else if (!editingReading.value) {
      // "Now" is when the dialog opens, not when the form was last reset: the
      // page stays open for days during a fermentation.
      formData.value.timestamp = toLocalInput(Date.now())
    }
  })

  return {
    showReadingDialog,
    editingReading,
    formData,
    fermenterRequired,
    saveReading,
    editReading,
    openReadingById,
    deleteReading,
    resetForm,
  }
}
