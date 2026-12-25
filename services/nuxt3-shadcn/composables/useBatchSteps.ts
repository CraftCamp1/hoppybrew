/**
 * A batch's process steps: the records of `/batches/{id}/steps` (0100) and
 * the calls that write them (docs/beverage-types.md).
 *
 * `useBatchStepsApi` is the three requests, through `sendApiRequest` like the
 * batch's notes (`useBatchAnnotationsApi`): a refused request is an
 * `ApiError` carrying the server's sentence. `useBatchSteps` is what a
 * workflow holds: the list, loading it, recording a step and taking a record
 * back, with the failure as a sentence to show.
 *
 * The pure parts -- finding a step's record, its countdown, the day a wait
 * ends -- are in `lib/batchSteps.ts`.
 */
import { ref } from 'vue'
import { errorMessage } from '@/lib/errors'
import { refusedAs, requestApiJson, sendApiRequest } from '@/composables/useApi'
import { useApiConfig } from '@/composables/useApiConfig'
import {
  stepRecord,
  type BatchStepPayload,
  type BatchStepRecord,
} from '@/lib/batchSteps'
import { tx } from '@/lib/translate'

export function useBatchStepsApi(batchId: () => number | string) {
  const { buildUrl } = useApiConfig()
  const base = () => `/batches/${batchId()}/steps`
  return {
    list: async (): Promise<BatchStepRecord[]> => {
      const body = await requestApiJson(buildUrl(base())).catch(refusedAs(tx('Failed to fetch the steps')))
      return Array.isArray(body) ? body : []
    },
    /** Record a step, or change the record its key already has. */
    record: async (payload: BatchStepPayload): Promise<BatchStepRecord> => {
      const response = await sendApiRequest(buildUrl(base()), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      return response.json()
    },
    remove: async (id: number): Promise<void> => {
      await sendApiRequest(buildUrl(`${base()}/${id}`), { method: 'DELETE' })
    },
  }
}

export function useBatchSteps(batchId: () => number | string | null | undefined) {
  const api = useBatchStepsApi(() => batchId() ?? '')

  const steps = ref<BatchStepRecord[]>([])
  const loading = ref(false)
  /** Why the list could not be read, as a sentence; null when it was. */
  const loadError = ref<string | null>(null)
  /** The key of the step being saved or taken back, so its button can wait. */
  const busyKey = ref<string | null>(null)
  /** Why the last save was refused, by step key. */
  const errors = ref<Record<string, string>>({})

  // A reply for a batch the page has since left is dropped.
  let requested: unknown = null
  async function load() {
    const id = batchId()
    if (id == null || id === '') return
    requested = id
    loading.value = true
    loadError.value = null
    try {
      const list = await api.list()
      if (requested !== id) return
      steps.value = list
    } catch (err) {
      if (requested !== id) return
      loadError.value = errorMessage(err, tx('The steps could not be loaded.'))
    } finally {
      if (requested === id) loading.value = false
    }
  }

  const recordOf = (key: string) => stepRecord(steps.value, key)

  /** Record a step (or change its record). Resolves the record, or null when refused. */
  async function record(payload: BatchStepPayload): Promise<BatchStepRecord | null> {
    const key = payload.step_key
    busyKey.value = key
    const { [key]: _cleared, ...others } = errors.value
    errors.value = others
    try {
      const saved = await api.record(payload)
      const at = steps.value.findIndex((step) => step.id === saved.id)
      if (at === -1) steps.value = [...steps.value, saved]
      else steps.value = steps.value.map((step) => (step.id === saved.id ? saved : step))
      return saved
    } catch (err) {
      errors.value = { ...errors.value, [key]: errorMessage(err, tx('The step was not saved.')) }
      return null
    } finally {
      busyKey.value = null
    }
  }

  /** Take a step's record back. Resolves whether it is gone. */
  async function undo(key: string): Promise<boolean> {
    const existing = recordOf(key)
    if (!existing) return true
    busyKey.value = key
    const { [key]: _cleared, ...others } = errors.value
    errors.value = others
    try {
      await api.remove(existing.id)
      steps.value = steps.value.filter((step) => step.id !== existing.id)
      return true
    } catch (err) {
      errors.value = { ...errors.value, [key]: errorMessage(err, tx('The step was not changed.')) }
      return false
    } finally {
      busyKey.value = null
    }
  }

  return { steps, loading, loadError, busyKey, errors, load, recordOf, record, undo }
}
