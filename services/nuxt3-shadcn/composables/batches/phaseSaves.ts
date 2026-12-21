/**
 * The saves of the batch phases (an amount, a scale, the conditioning, volume,
 * tasting and packaging records) and the workflow reads.
 *
 * Internal to `composables/useBatches`, which is the public face of these
 * modules and re-exports what callers use. This folder is not auto-imported
 * by Nuxt (only the top level of `composables/` is).
 */

import type { Ref } from 'vue'
import type {
  Batch,
  BatchBrewVolumesPayload,
  BatchCarbonationPlanPayload,
  BatchConditioningPayload,
  BatchIngredientKind,
  BatchPackagePayload,
  BatchPackagedCo2Payload,
  BatchPackageResult,
  BatchSaveResult,
  BatchTastePayload,
  PackageDefaults,
  ValidTransitions,
  WorkflowHistoryEntry,
} from './types'

export interface BatchPhaseSavesContext {
  api: ReturnType<typeof useApi>
  batches: Ref<Batch[]>
  currentBatch: Ref<Batch | null>
  adoptSaved: (id: string | number, saved: Batch) => void
}

export function batchPhaseSaves({ api, batches, currentBatch, adoptSaved }: BatchPhaseSavesContext) {
  /**
   * Save one amount on one of the batch's own ingredient rows (#604).
   *
   * The planning card's malt and hop boxes changed the page only. The batch
   * route is used rather than `PUT /inventory/hops/{id}`, which replaces the
   * whole row and does not check that the row is this batch's.
   *
   * The shared `loading` and `error` are left alone, like `packageBatch`:
   * `loading` swaps the whole batch page for a spinner, which would unmount
   * the card -- and the next amount box, with the focus in it -- on every
   * save, and any value of `error` is rendered as a failed page load.
   * `toastOnError: false` because the caller words the toast and puts the old
   * amount back.
   */
  async function saveIngredientAmount(
    id: string | number,
    kind: BatchIngredientKind,
    ingredientId: number,
    amount: number
  ): Promise<BatchSaveResult> {
    const response = await api.patch<Batch>(
      `/batches/${id}/ingredients/${kind}/${ingredientId}`,
      { amount },
      { toastOnError: false }
    )
    const saved = response.data.value
    if (response.error.value || !saved) {
      return { batch: null, error: response.error.value || 'The amount was not saved.' }
    }
    adoptSaved(id, saved)
    return { batch: saved, error: null }
  }

  /**
   * Scale the batch to a new size (#604): the server multiplies every malt,
   * hop and misc amount and saves them with the size in one transaction.
   *
   * "Apply scaling" used to `PUT` the size alone, so the scaled amounts were
   * on the page only and a reload showed the recipe's amounts beside the new
   * size. `loading`, `error` and the toast are left alone for the reasons
   * given on `saveIngredientAmount`.
   */
  async function scale(
    id: string | number,
    targetBatchSize: number
  ): Promise<BatchSaveResult> {
    const response = await api.post<Batch>(
      `/batches/${id}/scale`,
      { target_batch_size: targetBatchSize },
      { toastOnError: false }
    )
    const saved = response.data.value
    if (response.error.value || !saved) {
      return { batch: null, error: response.error.value || 'The batch was not scaled.' }
    }
    adoptSaved(id, saved)
    return { batch: saved, error: null }
  }

  /**
   * Save the conditioning record.
   *
   * A plain field `PUT`, not a named endpoint like packaging's: nothing here
   * is coupled to the status, so there is no half-applied state to prevent
   * (design note 4.3). The server does keep the `keg_day` milestone task in
   * step with `planned_packaging_date`, which is why the caller refetches the
   * task list and not only the batch.
   *
   * `toastOnError: false` and the shared `batches:error` left alone, for the
   * same two reasons `packageBatch` does it: the sheet shows the refusal next
   * to the input that caused it, and the batch page renders a full-screen
   * "Error Loading Batch" card for any value of that shared state -- a refused
   * write is not a failed load (the lesson from #399).
   */
  async function updateConditioning(
    id: string,
    payload: BatchConditioningPayload
  ) {
    const response = await api.put<Batch>(`/batches/${id}`, payload, {
      toastOnError: false,
    })

    if (response.data.value) {
      const saved = response.data.value
      const index = batches.value.findIndex((b) => b.id === id)
      if (index !== -1) batches.value[index] = saved
      currentBatch.value = saved
    }

    return { data: response.data, error: response.error }
  }

  /**
   * Save the brew-day volumes (#457). `toastOnError: false` like the two
   * above: the sheet shows the server's sentence in its own action bar.
   */
  async function updateBrewVolumes(id: string, payload: BatchBrewVolumesPayload) {
    const response = await api.put<Batch>(`/batches/${id}`, payload, {
      toastOnError: false,
    })

    if (response.data.value) {
      const saved = response.data.value
      const index = batches.value.findIndex((b) => b.id === id)
      if (index !== -1) batches.value[index] = saved
      currentBatch.value = saved
    }

    return { data: response.data, error: response.error }
  }

  /**
   * Save the carbonation guide's target volumes and keg temperature
   * (conditioning page). The same two columns the packaging record writes, so
   * the packaging sheet pre-fills from what was saved here. Also the Setup
   * view's "CO2 in the beer at packaging". `toastOnError: false`: the page
   * shows the server's sentence under its Save button.
   */
  async function updateCarbonationPlan(
    id: string,
    payload: BatchCarbonationPlanPayload | BatchPackagedCo2Payload
  ) {
    const response = await api.put<Batch>(`/batches/${id}`, payload, {
      toastOnError: false,
    })

    if (response.data.value) {
      const saved = response.data.value
      const index = batches.value.findIndex((b) => b.id === id)
      if (index !== -1) batches.value[index] = saved
      currentBatch.value = saved
    }

    return { data: response.data, error: response.error }
  }

  /**
   * Save the tasting record.
   *
   * `toastOnError: false` like its conditioning sibling: the sheet shows the
   * server's sentence in its own action bar, where the person who pressed Save
   * is looking, rather than in a toast that can be missed above a full-screen
   * form.
   */
  async function updateTaste(id: string, payload: BatchTastePayload) {
    const response = await api.put<Batch>(`/batches/${id}`, payload, {
      toastOnError: false,
    })

    if (response.data.value) {
      const saved = response.data.value
      const index = batches.value.findIndex((b) => b.id === id)
      if (index !== -1) batches.value[index] = saved
      currentBatch.value = saved
    }

    return { data: response.data, error: response.error }
  }

  /**
   * Record a packaging run: the only way a batch reaches `packaging`.
   *
   * One request rather than a field save plus a status call, because the two
   * are coupled -- a packaging date with no status, or a status with no date,
   * is a record that cannot be read back (design note 4.3). The server writes
   * the fields, validates `conditioning -> packaging`, logs the history row
   * and points the `keg_day` and `ready` milestone tasks at the new dates, in
   * one transaction.
   *
   * `toastOnError: false`: the sheet stays open and shows the refusal next to
   * the inputs that caused it, so a toast on top would say it twice. The
   * shared `batches:error` state is deliberately left alone -- the batch page
   * renders a full-screen "Error Loading Batch" card for any value of it, and
   * a refused write is not a failed load (the lesson from #399).
   */
  async function packageBatch(id: string, payload: BatchPackagePayload) {
    const response = await api.post<BatchPackageResult>(
      `/batches/${id}/package`,
      payload,
      { toastOnError: false }
    )

    if (response.data.value) {
      const saved = response.data.value.batch
      const index = batches.value.findIndex((b) => b.id === id)
      if (index !== -1) batches.value[index] = saved
      currentBatch.value = saved
    }

    return { data: response.data, error: response.error }
  }

  /**
   * The day offsets for suggesting a ready-to-drink date.
   *
   * Read from the backend rather than hardcoded in the sheet, so there is one
   * definition of "forced is ready in a week, priming needs a fortnight". The
   * suggestion is pre-filled into an editable field -- never written behind
   * the brewer's back, which is the bug the calendar had (design note 4.2).
   */
  async function fetchPackageDefaults(): Promise<PackageDefaults | null> {
    const response = await api.get<PackageDefaults>('/batches/package-defaults')
    return response.data.value
  }

  /**
   * Get workflow history for a batch.
   *
   * Leaves the shared `loading` and `error` alone (#538). They are the batch
   * page's own: `loading` swaps the whole page for a spinner, so setting it
   * here, after the batch had loaded, unmounted the phase on screen and
   * mounted it again -- and the fermentation phase fetched its tracker data and
   * its plan a second time on every load. The caller has the response.
   */
  async function fetchWorkflowHistory(id: string) {
    return await api.get<WorkflowHistoryEntry[]>(`/batches/${id}/workflow`)
  }

  /**
   * Get valid status transitions for a batch. Leaves `loading` and `error`
   * alone, as `fetchWorkflowHistory` does.
   */
  async function fetchValidTransitions(id: string) {
    return await api.get<ValidTransitions>(`/batches/${id}/status/transitions`)
  }

  return {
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
  }
}
