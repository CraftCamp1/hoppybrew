/**
 * Batch management composable
 * Handles brewing batch lifecycle and fermentation tracking
 */

// The phase saves, the tasks and schedule, and the writes that bypass the
// shared cache live in `composables/batches/` (#66). This module holds the
// shared state and the batch list's own requests, puts the rest together and
// re-exports every name it always exported, so callers and Nuxt's
// auto-imports are unchanged.

import { calendarDay } from '@/composables/calendarDay'
import type { Batch, BatchCreate, BatchSaveResult, BatchStatus, BatchStatusUpdate, BatchUpdate } from './batches/types'
import { batchPhaseSaves } from './batches/phaseSaves'
import { batchTaskRequests } from './batches/tasks'
import { batchDirectWrites } from './batches/directWrites'

export type {
  BatchTask,
  BatchTaskCreate,
  BatchTaskUpdate,
  BatchStatus,
  Batch,
  BatchUpdate,
  BatchCreate,
  BatchStatusUpdate,
  BatchIngredientKind,
  BatchSaveResult,
  BatchConditioningPayload,
  BatchCarbonationPlanPayload,
  BatchTastePayload,
  BatchBrewVolumesPayload,
  BatchPackagePayload,
  BatchPackageResult,
  PackageDefaults,
  WorkflowHistoryEntry,
  ValidTransitions,
  BatchReading,
  BatchScheduleItem,
} from './batches/types'

export const useBatches = () => {
  const api = useApi()
  const { buildUrl } = useApiConfig()

  // Shared, SSR-safe state (keyed via Nuxt's useState) so every useBatches()
  // call returns the same reactive instances. See FRONTEND_ARCHITECTURE.md.
  const batches = useState<Batch[]>('batches', () => [])
  const currentBatch = useState<Batch | null>('batches:current', () => null)
  const loading = useState('batches:loading', () => false)
  const error = useState<string | null>('batches:error', () => null)

  /**
   * Fetch all batches from backend
   */
  async function fetchAll() {
    loading.value = true
    error.value = null

    const response = await api.get<Batch[]>('/batches')

    if (response.error.value) {
      error.value = response.error.value
    } else {
      batches.value = response.data.value || []
    }

    loading.value = false
    return { data: batches, loading, error }
  }

  /**
   * Fetch single batch by ID
   */
  async function fetchOne(id: string) {
    loading.value = true
    error.value = null

    const response = await api.get<Batch>(`/batches/${id}`)

    if (response.error.value) {
      error.value = response.error.value
    } else {
      currentBatch.value = response.data.value
    }

    loading.value = false
    return { data: currentBatch, loading, error }
  }

  /**
   * Create new batch from recipe
   */
  async function create(batchData: BatchCreate) {
    loading.value = true
    error.value = null

    const response = await api.post<Batch>('/batches', batchData)

    if (response.error.value) {
      error.value = response.error.value
      loading.value = false
      return { data: null, error }
    }

    if (response.data.value) {
      batches.value.push(response.data.value)
    }

    loading.value = false
    return { data: response.data, error }
  }

  /**
   * Fetch the batch on the page again, quietly (#628).
   *
   * `fetchOne` sets the shared `loading` and `error`, and the batch page swaps
   * everything for a spinner while `loading` is true -- which unmounted every
   * phase, the planning card's half-typed boxes and any open dialog with them
   * (#636). This is for a batch that is already on screen: the page stays as
   * it is while the request runs and takes the answer when it arrives. A
   * failed reload keeps what is shown; `useApi` toasts why.
   */
  async function reloadOne(id: string | number): Promise<boolean> {
    const response = await api.get<Batch>(`/batches/${id}`)
    const fresh = response.data.value
    if (response.error.value || !fresh) return false
    adoptSaved(id, fresh)
    return true
  }

  /**
   * Save batch details (`PUT /batches/{id}`).
   *
   * Leaves the shared `loading` and `error` alone, like the planning card's
   * other saves (#628): `loading` swapped the whole batch page for a spinner
   * on every save of a name, a note or a profile, remounting the planning
   * card, and a refusal left `error` set, which the page rendered as a failed
   * load ("Error Loading Batch") over a batch that was still there. `useApi`
   * toasts the server's reason; the caller gets it too.
   */
  async function update(id: string | number, batchData: BatchUpdate): Promise<BatchSaveResult> {
    const response = await api.put<Batch>(`/batches/${id}`, batchData)
    const saved = response.data.value
    if (response.error.value || !saved) {
      return { batch: null, error: response.error.value || 'The batch was not saved.' }
    }
    adoptSaved(id, saved)
    return { batch: saved, error: null }
  }

  /**
   * Update batch status (workflow progression)
   *
   * `toastOnError: false` because both callers render the refusal themselves:
   * the batch detail page raises a toast from `error.value`, and
   * `BatchStatusUpdate.vue` shows it inline. Left on, `useApi` toasted as well,
   * so a rejected transition arrived twice in the status dialog. The message
   * callers get has already been through `errorMessageFrom`, so it is the
   * server's own sentence -- "Invalid status transition from fermenting to
   * packaging. Valid transitions: ..." -- not `[object Object]`.
   */
  async function updateStatus(id: string, statusUpdate: BatchStatusUpdate) {
    loading.value = true
    error.value = null

    // `today` is the brewer's calendar day (#604). The server's clock is UTC,
    // so for the first hour or two after local midnight east of UTC its "today"
    // is still yesterday -- and that is the day a batch entering conditioning
    // was dated with.
    const response = await api.put<Batch>(
      `/batches/${id}/status`,
      { ...statusUpdate, today: calendarDay(new Date()) },
      { toastOnError: false }
    )

    if (response.error.value) {
      error.value = response.error.value
      loading.value = false
      return { data: null, error }
    }

    if (response.data.value) {
      const index = batches.value.findIndex((b) => b.id === id)
      if (index !== -1) {
        batches.value[index] = response.data.value
      }
      currentBatch.value = response.data.value
    }

    loading.value = false
    return { data: response.data, error }
  }

  /**
   * Show what a planning-card save answered with, if that batch is still the
   * one on the page. The answer can arrive after the brewer has opened
   * another batch, and must not replace it.
   */
  function adoptSaved(id: string | number, saved: Batch) {
    const index = batches.value.findIndex((b) => String(b.id) === String(id))
    if (index !== -1) batches.value[index] = saved
    if (currentBatch.value && String(currentBatch.value.id) === String(id)) {
      currentBatch.value = saved
    }
  }

  /**
   * Delete batch
   */
  async function remove(id: string) {
    loading.value = true
    error.value = null

    const response = await api.delete(`/batches/${id}`)

    if (response.error.value) {
      error.value = response.error.value
      loading.value = false
      return { success: false, error }
    }

    batches.value = batches.value.filter((b) => b.id !== id)
    if (currentBatch.value?.id === id) {
      currentBatch.value = null
    }

    loading.value = false
    return { success: true, error: null }
  }

  /**
   * Get active batches (in fermentation/conditioning)
   */
  function getActiveBatches() {
    return batches.value.filter((b) =>
      ['brewing', 'fermenting', 'conditioning'].includes(b.status)
    )
  }

  /**
   * Get batches by status
   */
  function getBatchesByStatus(status: BatchStatus) {
    return batches.value.filter((b) => b.status === status)
  }

  const {
    updateConditioning,
    updateCarbonationPlan,
    updateTaste,
    updateBrewVolumes,
    saveIngredientAmount,
    scale,
    packageBatch,
    fetchPackageDefaults,
    fetchWorkflowHistory,
    fetchValidTransitions,
  } = batchPhaseSaves({ api, batches, currentBatch, adoptSaved })

  const {
    fetchTasks,
    fetchAllTasks,
    createTask,
    updateTask,
    deleteTask,
    reorderTasks,
    fetchSchedule,
    saveSchedule,
  } = batchTaskRequests(api)

  const { startBatch, createBatchFromForm, saveBrewDayState } = batchDirectWrites(buildUrl)

  // Force a refetch of the shared list (e.g. after a mutation elsewhere).
  const refresh = () => fetchAll()

  return {
    batches,
    currentBatch,
    loading,
    error,
    refresh,
    fetchAll,
    fetchOne,
    reloadOne,
    create,
    update,
    updateStatus,
    updateConditioning,
    updateCarbonationPlan,
    updateTaste,
    updateBrewVolumes,
    saveIngredientAmount,
    scale,
    packageBatch,
    fetchPackageDefaults,
    fetchWorkflowHistory,
    fetchValidTransitions,
    remove,
    getActiveBatches,
    getBatchesByStatus,
    fetchTasks,
    fetchAllTasks,
    createTask,
    updateTask,
    deleteTask,
    reorderTasks,
    fetchSchedule,
    saveSchedule,
    startBatch,
    createBatchFromForm,
    saveBrewDayState,
  }
}
