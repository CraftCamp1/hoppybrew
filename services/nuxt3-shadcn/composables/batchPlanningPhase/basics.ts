/**
 * The planning phase's own state, the part above the ingredient rows: the
 * notes box, the saves and the size, the brewhouse, the mash and fermentation
 * profiles, and the info row. Moved out of BatchPlanningPhase.vue (#66) in
 * the order it ran there, so the composables are called, and their watchers
 * registered, as before. `usePlanningPhaseIngredients` takes it from here.
 */
import { computed } from 'vue'
import { batchInfoUpdates, useBatchInfoForm } from '@/composables/batchInfoForm'
import { useBatchScaling } from '@/composables/useBatchScaling'
import { createSaveQueue } from '@/composables/saveQueue'
import { useBatches } from '@/composables/useBatches'
import type { Batch, BatchUpdate } from '@/composables/useBatches'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { useToast } from '@/composables/useToast'
import { planningStorageKey } from '@/composables/batchPlanningStorage'
import { useBatchMashProfile } from '@/composables/useBatchMashProfile'
import { useBatchFermentationProfile } from '@/composables/useBatchFermentationProfile'
import { useEquipment } from '@/composables/useEquipment'
import { tx } from '@/lib/translate'

/**
 * The batch, and three older spellings the card still falls back to. The
 * API's `Batch` sends none of them (its boil time is `recipe.boil_time`, its
 * style `recipe.style_name`, its colour `recipe.est_color`), so they read
 * `undefined` and the fallback after them wins (#239).
 */
export type PlanningBatch = Batch & {
  boil_time?: number
  recipe?: (Batch['recipe'] & { style?: string; srm?: number }) | null
}

export interface PlanningPhaseProps {
  batch: PlanningBatch
  /** Bumped by the page when the batch took from stock or put back. */
  stockRevision?: number
}

/** The phase's `update-batch` event: the fields to save on the batch. */
export type PlanningPhaseEmit = (event: 'update-batch', data: BatchUpdate) => void

export function usePlanningPhaseBasics(props: PlanningPhaseProps, emit: PlanningPhaseEmit) {
  // Inventory ledger for shopping list integration
  const inventoryLedger = useInventoryLedger()

  // The batch's notes (#403, T8).
  //
  // Until `0069` there was no column and no `notes` field on `BatchUpdate`, so
  // `props.batch.notes` was always undefined and the box was always empty on
  // load, however many notes had been "saved" into it.
  //
  // The rules the box follows -- track the prop without eating an unsaved edit,
  // trim, send null for empty, write nothing when nothing changed -- live in
  // `useBatchNotesBox` so they can be tested without mounting this file.
  const { text: batchNotes, flush: updateNotes } = useBatchNotesBox(
    computed(() => props.batch),
    (notes) => { if (canEdit()) emit('update-batch', { notes }) }
  )

  const { buildUrl } = useApiConfig()
  const { listEquipment } = useEquipment()

  // What the planning card saves on the batch's own ingredient rows (#604): an
  // amount when its box is left, and every amount with the size when the batch
  // is scaled. Both go through `useBatches`, which leaves the page-wide spinner
  // alone, and through one queue, so they reach the server in the order they
  // were made. A viewer's boxes are disabled; the API refuses a viewer's write.
  const { saveIngredientAmount, scale: scaleBatch } = useBatches()
  const { readOnly } = useCurrentUser()
  const toast = useToast()
  const saveInOrder = createSaveQueue()
  const canEdit = () => !readOnly.value

  // The target size, in `useBatchScaling` so its rules can be tested without
  // mounting this file. The saved size is the batch's own: there is no second
  // "original" size kept here, which is what let the page show scaled amounts
  // that were never saved.
  const { targetBatchSize, scaleFactor, scaling, applyScaling, resetScaling } =
    useBatchScaling(
      computed(() => props.batch),
      {
        scale: (size) => {
          const batchId = props.batch.id
          return saveInOrder(async () => {
            const { error } = await scaleBatch(batchId, size)
            return error ? tx('The batch was not scaled: {0}', [error]) : null
          })
        },
        // A batch with no size has nothing to scale from: the size alone.
        setSize: (size) => emit('update-batch', { batch_size: size }),
        canEdit,
        toast,
      }
    )

  // Which brewhouse this batch is planned on.
  //
  // `GET /equipment` sends `id` as a number and this file compared it against
  // `String(props.batch.equipment_id)`, so a saved selection never matched on the
  // next load: the card said "No equipment selected" over a batch that had
  // equipment, and the water and boil figures fell back to defaults. The rules --
  // normalise ids at the boundary, re-derive the selection whenever the batch or
  // the list changes, write `equipment_id` as a number -- live in
  // `useBatchEquipmentSelection` so they can be tested without mounting this file.
  const {
    dialogOpen: equipmentDialogOpen,
    profiles: equipmentProfiles,
    loading: loadingEquipment,
    selected: selectedEquipment,
    selectedId: selectedEquipmentId,
    select: selectEquipment,
    confirm: confirmEquipmentSelection,
    refresh: fetchEquipmentProfiles,
  } = useBatchEquipmentSelection(
    computed(() => props.batch),
    (payload) => emit('update-batch', payload),
    () => listEquipment()
  )

  // Shared with the planning cards split out of this file (#66).
  function batchStorageKey(suffix: string) {
    return planningStorageKey(props.batch?.id, suffix)
  }

  // Mash and fermentation profiles (#25, #99). The lists, the selection and the
  // step maths live in their composables (#66); this file still loads them and
  // restores the selection from `onMounted`, in the same order as before.
  const {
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
  } = useBatchMashProfile(
    computed(() => props.batch),
    (payload) => emit('update-batch', payload),
    buildUrl,
    batchStorageKey
  )

  const {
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
  } = useBatchFermentationProfile(
    computed(() => props.batch),
    (payload) => emit('update-batch', payload),
    buildUrl,
    batchStorageKey
  )

  // The recipe this batch was made from, for the read-only Recipe row (#403,
  // T8). `batch.recipe` is the frozen `is_batch` copy, which carries the
  // original's name -- so this needs no extra request, where the dropdown it
  // replaces fetched every recipe in the database to populate itself.
  const recipeName = computed<string>(() => props.batch?.recipe?.name || '')

  // Batch info - always editable in planning phase
  //
  // `recipe_id` is gone from here (#403, T8). It was in the form, the watcher
  // and the saved payload, and `BatchUpdate` has never declared it -- so it rode
  // along on every blur and was dropped by pydantic every time. The Recipe row
  // above now reads rather than writes; see the comment there for why
  // re-pointing a batch at another recipe is not a thing this endpoint should
  // accept. Each box follows its own saved value, so the answer to one box's
  // save leaves the next box's typing alone (#628); see `useBatchInfoForm`.
  const editForm = useBatchInfoForm(computed(() => props.batch))

  function saveInfo() {
    // Name, number and brewer only. This row has no brew-date input, and it used
    // to echo the date back on every blur after converting it to the UTC day --
    // which, for a brew date stored as local midnight, is the day before. Each
    // save of the name moved the brew date one day earlier.
    emit('update-batch', batchInfoUpdates(editForm.value))
  }

  return {
    inventoryLedger, batchNotes, updateNotes, buildUrl, saveIngredientAmount, readOnly, toast,
    saveInOrder, canEdit,
    targetBatchSize, scaleFactor, scaling, applyScaling, resetScaling,
    equipmentDialogOpen, equipmentProfiles, loadingEquipment, selectedEquipment,
    selectedEquipmentId, selectEquipment, confirmEquipmentSelection, fetchEquipmentProfiles,
    mashProfiles, loadingMashProfiles, selectedMashProfileId, mashSteps, mashChartSteps,
    totalMashTime, fetchMashProfiles, handleMashProfileSelection, refreshMashProfiles,
    restoreMashSelection,
    fermentationProfiles, loadingFermentationProfiles, selectedFermentationProfileId,
    fermentationStepsView, fermentationChartSteps, fermentationIsPressurized,
    fermentationTotalDays, fetchFermentationProfiles, handleFermentationProfileSelection,
    refreshFermentationProfiles, restoreFermentationSelection,
    recipeName, editForm, saveInfo,
  }
}
