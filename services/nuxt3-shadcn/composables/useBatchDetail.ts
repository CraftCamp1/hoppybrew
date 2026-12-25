/**
 * State and actions of the batch page (pages/batches/[id]/index.vue): the
 * batch, which phase is being viewed, the status history, the phase
 * transitions, the edit dialog, the header menu's note, Delete and Duplicate,
 * and the task list (useBatchTasks).
 *
 * Everything lives on the page, so nothing is lost when a kept-alive phase is
 * switched away from. Extracted from pages/batches/[id]/index.vue (#66).
 */
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useBatchAnnotationsApi, type AnnotationPayload } from '~/composables/batchAnnotations'
import { batchDeleteConfirmation } from '~/composables/batchDelete'
import { useBatchStock } from '~/composables/useBatchStock'
import { useBatchTasks } from '~/composables/useBatchTasks'
import type { Batch, BatchStatus, BatchUpdate, WorkflowHistoryEntry } from '~/composables/useBatches'
import { pickWriteFields } from '~/composables/writePayload'
import { phaseOfStatus } from '~/composables/useBatchPhase'
import { tx } from '@/lib/translate'

/** The id of the Brew Schedule card, which the header's "Schedule" scrolls to. */
export const BREW_SCHEDULE_ID = 'batch-brew-schedule'

export function useBatchDetail() {
  const route = useRoute()
  const router = useRouter()
  const { fetchOne, reloadOne, currentBatch, error, update: updateBatch, scale: scaleBatch,
          updateStatus, fetchTasks, createTask, updateTask, deleteTask,
          fetchWorkflowHistory, remove: removeBatch } = useBatches()
  const toast = useToast()
  const { canWrite, readOnly } = useCurrentUser()

  const batchId = route.params.id as string

  /**
   * The batch this page is for, once it has loaded (#628).
   *
   * `currentBatch` is shared state: on arriving from another batch it still
   * holds that one until this page's request answers. The page renders from
   * this instead, and only this decides between the batch, the error card and
   * the spinner -- not the shared `loading`, which every write used to set
   * and which swapped the whole page (and the open dialog, #636) for a
   * spinner on each save.
   */
  const batch = computed(() =>
    currentBatch.value && String(currentBatch.value.id) === String(batchId)
      ? currentBatch.value
      : null
  )
  // A refusal left over from another page is not this batch's.
  if (!batch.value) error.value = null

  // Which phase the user is *viewing* (UI only), distinct from the batch's actual
  // brew status. Clicking a phase icon changes this — no API call, no state change.
  // It follows the real status on load and after an explicit transition.
  const viewingPhase = ref<BatchStatus | null>(null)
  watch(
    () => batch.value?.status,
    (status) => {
      // A legacy `packaging` batch is shown as conditioning (2.3.0).
      if (status) viewingPhase.value = phaseOfStatus(status as BatchStatus)
    },
    { immediate: true }
  )

  /**
   * The batch's status history.
   *
   * Loaded here because it is the only record of when the fermentation,
   * complete and archived phases started -- none of the three has a date column,
   * and this task deliberately adds none: a `completed_date` would have been
   * NULL on all 30 of live's finished batches with nothing honest to backfill it
   * from. `composables/useBatchPhase.ts` is what reads it.
   */
  const history = ref<WorkflowHistoryEntry[]>([])

  async function loadHistory() {
    const response = await fetchWorkflowHistory(batchId)
    history.value = response.data.value ?? []
    // A failed *history* fetch is not a failed batch load. This page renders a
    // full-screen "Error Loading Batch" card for any non-null value of the
    // shared `error` state, and losing the whole batch page because a day
    // counter could not be worked out is the same mistake #399 fixed for a
    // refused transition.
    if (response.error.value && batch.value) error.value = null
  }

  /** True while the archive transition is in flight, so the button can wait. */
  const archiving = ref(false)

  // Dialog states
  const showEditDialog    = ref(false)

  const taskList = useBatchTasks({
    batchId,
    brewDate: () => batch.value?.brew_date,
    hops: () => batch.value?.inventory_hops,
    beverageType: () => batch.value?.beverage_type,
    fetchTasks,
    createTask,
    updateTask,
    deleteTask,
  })
  const { loadTasks } = taskList

  /**
   * Load the batch, or fetch it again after a change made elsewhere.
   *
   * Once the batch is on screen this is a quiet reload (`reloadOne`): the page
   * stays as it is and takes the answer when it comes. Only the first load,
   * and "Try Again" after a failed one, go through `fetchOne` and its error.
   */
  const fetchBatch = async () => {
    if (!batchId) return
    if (batch.value) await reloadOne(batchId)
    else await fetchOne(batchId)
  }

  // View a phase without mutating the real brew state (no API call). Used by the
  // timeline / header phase icons so the user can freely review any phase.
  const handleViewPhase = (newPhase: BatchStatus) => {
    viewingPhase.value = newPhase
  }

  // Phase transition handlers - change the ACTUAL brew state (explicit actions
  // only, e.g. "Start Brew Day"); still governed by the backend state machine.
  // Resolves whether the batch moved.
  const handlePhaseChange = async (newPhase: BatchStatus): Promise<boolean> => {
    if (!batch.value) return false

    const currentStatus = batch.value.status

    // Don't process if clicking current status
    if (currentStatus === newPhase) {
      return false
    }

    const result = await updateStatus(String(batch.value.id), {
      status: newPhase,
    })

    // `result.error` is the composable's Ref, which is a truthy object on every
    // call -- so the old `if (result.error)` took the failure branch even when
    // the transition succeeded, and `fetchBatch()` below had never once run. The
    // page kept showing the old phase until something else refetched it, while
    // the console claimed every successful change had failed. Read `.value`.
    const message = result.error.value
    if (message) {
      // `error` is the shared `batches:error` state, and this page renders a
      // full-screen "Error Loading Batch" card for any non-null value of it. A
      // refused *write* is not a failed *load*: left set, a 400 on a transition
      // replaced the whole batch page with an error card and a "Try Again"
      // button, which is not what went wrong and not what to do about it.
      // Clear it, and let the toast carry the message.
      error.value = null
      // The server explains which transitions are actually valid from here;
      // `useApi` has already unwrapped that sentence through `errorMessageFrom`,
      // so show it rather than dropping it into the console (#399).
      toast.error(message, { title: tx('Could not change phase') })
      return false
    }

    await fetchBatch() // Refresh to show updated state
    // The transition just wrote a `batch_workflow_history` row, and that row is
    // what dates the phase the batch has moved into -- so the day counters and
    // the phase pips are stale until this runs.
    await loadHistory()
    return true
  }

  /** What this batch takes out of stock, on Start Brew Day or from the menu. */
  const stock = useBatchStock(batchId)
  let startingBrewDay = false

  /**
   * Start Brew Day: first the list of what comes out of stock, whose button is
   * `confirmStock`; straight on when there is nothing to take. Stock never
   * stops the brew: a list that cannot be read is said afterwards.
   */
  const startBrewDay = async () => {
    if (startingBrewDay) return
    startingBrewDay = true
    try {
      const offered = await stock.offer()
      if (offered === 'list') return
      const started = await handlePhaseChange('brewing')
      if (started && offered === 'failed') {
        stock.notTaken(tx('The brew day has started, but your stock could not be read, so nothing was taken from it.'))
      }
    } finally {
      startingBrewDay = false
    }
  }

  /** The stock list's button: start the brew day and take, or only take. */
  const confirmStock = async () => {
    if (stock.mode.value === 'menu') return await stock.takeNow()
    if (stock.busy.value) return
    // As ticked now: the page is read again before anything is taken.
    const lines = stock.toTake.value
    stock.busy.value = true
    try {
      // The brew first. If that is refused, nothing leaves the stock.
      const started = await handlePhaseChange('brewing')
      stock.open.value = false
      if (started) await stock.take(lines, true)
    } finally {
      stock.busy.value = false
    }
  }

  const startFermentation = async () => {
    await handlePhaseChange('fermenting')
  }

  const startConditioning = async () => {
    await handlePhaseChange('conditioning')
  }

  /**
   * A packaging run was saved by the sheet (T7b2, 2.3.0).
   *
   * There is deliberately no status call here. Kegging or bottling a
   * fermenting batch goes through `POST /batches/{id}/package`, which writes
   * the record, moves it into conditioning and logs the history row in one
   * transaction; on a conditioning batch the same call records how it was
   * packaged without moving it. So the page's job afterwards is to refetch
   * the batch (the phase watcher follows it into its new status), the tasks
   * (`keg_day` moved to the real date) and the history, whose new row dates
   * the phase. It used to be the same function as `handleConditioningSaved`
   * (#637) and left the history, and with it the phase pips, stale.
   */
  const handlePackaged = async () => {
    await fetchBatch()
    await loadTasks()
    await loadHistory()
  }

  /** The conditioning record (or the keg temperature) was saved (T7c). */
  const handleConditioningSaved = async () => {
    await fetchBatch()
  }

  const completeBatch = async () => {
    await handlePhaseChange('complete')
  }

  /**
   * The confirmed archive (T7d).
   *
   * The confirmation itself lives in the card; by the time this runs the brewer
   * has said yes twice. One validated transition, which writes the history row,
   * and `archived` has no transitions out of it -- so `handlePhaseChange`'s
   * refusal path is what shows the server's sentence if anything goes wrong, and
   * the batch stays `complete` with the button still there.
   */
  const archiveBatch = async () => {
    archiving.value = true
    try {
      await handlePhaseChange('archived')
    } finally {
      archiving.value = false
    }
  }

  /** The tasting record was saved (T7d). */
  const handleTasteSaved = async () => {
    await fetchBatch()
  }

  /**
   * Save fields from a phase or a card (`update-batch`): one `PUT`, whose
   * answer is the batch, so there is nothing to refetch. Returns whether it
   * was saved; a refusal is toasted by `useApi` and the page stays (#628).
   */
  const handleBatchUpdate = async (updatedData: BatchUpdate): Promise<boolean> => {
    const shown = batch.value
    if (!shown) return false
    const { error: refusal } = await updateBatch(shown.id, updatedData)
    return refusal === null
  }

  /** True while Edit Batch Details is saving, so its Save button waits. */
  const editSaving = ref(false)

  /**
   * Save the Edit Batch Details dialog (#636, #628).
   *
   * A new size scales the batch, as "Apply scaling" on the planning card does:
   * the server multiplies every malt, hop and misc amount and saves them with
   * the size. The dialog used to `PUT` the size alone, so the amounts stayed
   * the old size's. A batch with no size has nothing to scale from, and gets
   * the size alone. The rest of the fields follow in one `PUT`.
   *
   * The dialog closes only when everything was saved; on a refusal it stays
   * open with what was typed, and the toast says why.
   */
  const saveEditDialog = async (data: Partial<Batch>) => {
    const shown = batch.value
    if (!shown || editSaving.value) return
    editSaving.value = true
    try {
      const { batch_size: size, ...rest } = data
      const current = Number(shown.batch_size) || 0
      // An emptied or non-positive box keeps the size: there is no batch of
      // nothing, and 0 would leave nothing to scale from next time.
      const typed = Number(size)
      const wanted = typed > 0 ? typed : current
      const fields: Partial<Batch> = { ...rest }
      if (wanted !== current) {
        if (current > 0 && wanted > 0) {
          const { error: refusal } = await scaleBatch(shown.id, wanted)
          if (refusal) {
            toast.error(refusal, { title: tx('The batch was not scaled') })
            return
          }
        } else {
          fields.batch_size = wanted
        }
      }
      if (Object.keys(fields).length && !(await handleBatchUpdate(fields))) return
      showEditDialog.value = false
    } finally {
      editSaving.value = false
    }
  }

  // ── The header menu's "Notes" (#550) ──────────────────────────────────────────
  const notesApi = useBatchAnnotationsApi(() => batchId)
  const noteDialog = ref({ open: false, busy: false, error: null as string | null })
  /** Bumped after a note is saved here, so the Brew Log (kept alive) shows it. */
  const notesRevision = ref(0)

  const addNote = () => {
    noteDialog.value = { open: true, busy: false, error: null }
  }

  /** Save the dialog's note; on a refusal the dialog stays open with the reason. */
  const saveNote = async (payload: AnnotationPayload) => {
    const state = noteDialog.value
    state.busy = true
    state.error = null
    try {
      await notesApi.create(payload)
      state.open = false
      notesRevision.value++
      toast.success(tx('Note saved'))
    } catch (err: unknown) {
      state.error = (err as { message?: string } | null)?.message ?? tx('The note was not saved')
    } finally {
      state.busy = false
    }
  }

  /**
   * The header menu's "Schedule" (#637): the Brew Schedule card is on the
   * planning phase, so view that phase and bring the card into view. It did
   * nothing at all: the handler was empty.
   */
  const openSchedule = async () => {
    viewingPhase.value = 'planning'
    await nextTick()
    document
      .getElementById(BREW_SCHEDULE_ID)
      ?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  /**
   * "Delete Batch" in the header menu (#497).
   *
   * The same path as the batch list: the browser's confirm, then
   * `useBatches().remove`, whose `useApi` call toasts the server's reason if the
   * delete is refused. The menu item is not offered to a viewer at all
   * (BatchHeader), and this checks again so nothing else can call it for one.
   */
  const confirmDeleteBatch = () => {
    if (!canWrite.value || !batch.value) return
    if (confirm(batchDeleteConfirmation(batch.value))) {
      deleteBatch()
    }
  }

  const deleteBatch = async () => {
    const shown = batch.value
    if (!shown) return
    const result = await removeBatch(String(shown.id))
    if (!result.success) {
      // The toast has said why. `remove` also wrote the reason into the shared
      // `error`, which this page renders as a full-screen "Error Loading Batch"
      // -- but the batch is still there, so keep showing it (as #399 did for a
      // refused transition).
      error.value = null
      return
    }
    router.push('/batches')
  }

  const duplicateBatch = async () => {
    if (batch.value) {
      // Create a new batch based on the current one: only what POST /batches
      // takes (#430) -- the recipe, profiles and settings, not this batch's
      // readings, volumes, tasting or inventory, which would be a 422 (and do
      // not belong to a new brew anyway).
      const newBatchData = {
        ...pickWriteFields(batch.value, 'BatchCreate'),
        batch_name: `${batch.value.batch_name} (Copy)`,
        batch_number: batch.value.batch_number + 1,
        status: 'planning',
        brew_date: new Date().toISOString(),
      }

      // Navigate to create batch with pre-filled data
      router.push({
        path: '/batches/newBatch',
        query: { duplicate: JSON.stringify(newBatchData) },
      })
    }
  }

  // Load batch on mount
  onMounted(async () => {
    await fetchBatch()
    await loadTasks()
    await loadHistory()
  })

  return {
    currentBatch: batch,
    readOnly,
    error,
    viewingPhase,
    history,
    archiving,
    showEditDialog,
    fetchBatch,
    handleViewPhase,
    startBrewDay,
    stock,
    confirmStock,
    startFermentation,
    startConditioning,
    handlePackaged,
    handleConditioningSaved,
    completeBatch,
    archiveBatch,
    handleTasteSaved,
    handleBatchUpdate,
    editSaving,
    saveEditDialog,
    noteDialog,
    notesRevision,
    addNote,
    saveNote,
    openSchedule,
    confirmDeleteBatch,
    duplicateBatch,
    ...taskList,
  }
}
