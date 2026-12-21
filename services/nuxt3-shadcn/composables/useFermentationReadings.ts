/**
 * A batch's fermentation readings: the list, the chart series, the plan drawn
 * behind them, adding / editing / deleting one reading, and hiding, showing or
 * deleting several at once.
 *
 * Moved out of `FermentationReadingsTable.vue`, `FermentationTracker.vue` and
 * `BatchFermentationPhase.vue` (#5) with the requests unchanged. Every function
 * rejects with an `ApiError` (see `useApi.ts`) on a non-2xx answer and with
 * fetch's own error when there is no answer; the screens word their own
 * messages from that. The URLs are spelled out in full so the backend's
 * route-contract test can read them.
 */
import { requestApiJson, sendApiRequest } from '@/composables/useApi'

/**
 * One reading as `GET /batches/{id}/fermentation/readings` returns it (the
 * backend's `FermentationReading` schema). Times are ISO strings.
 */
export interface FermentationReading {
  id: number
  batch_id: number
  timestamp: string
  gravity?: number | null
  temperature?: number | null
  ph?: number | null
  /** Spunding gauge, bar (0074). */
  pressure_bar?: number | null
  notes?: string | null
  /** Null for a reading typed in by hand. */
  device_id?: number | null
  /** What wrote it: manual, device or import. */
  source?: string
  /** Hidden from the chart (0075). */
  excluded?: boolean
  raw?: Record<string, unknown> | null
  created_at?: string
}

/** What `listReadings` can narrow the list to (query parameters). */
export interface ReadingsFilter {
  /** Only readings written this way. */
  source?: 'manual' | 'device' | 'import'
  /** Only readings at or after this moment (an ISO timestamp). */
  since?: string | null
}

export interface ReadingsChangeResult {
  /** How many readings the request changed. */
  count: number
  [key: string]: unknown
}

export const useFermentationReadings = () => {
  const { buildUrl } = useApiConfig()

  const postJson = (url: string, body: Record<string, unknown>) =>
    requestApiJson<ReadingsChangeResult>(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })

  /**
   * Every reading of a batch, or with a `filter` only those of one source
   * and from a moment on (the conditioning page: typed in by hand, since the
   * beer was packaged).
   */
  const listReadings = <T = FermentationReading>(
    batchId: number | string,
    filter: ReadingsFilter = {}
  ) => {
    const query = new URLSearchParams()
    if (filter.source) query.set('source', filter.source)
    if (filter.since) query.set('since', filter.since)
    const suffix = query.toString() ? `?${query.toString()}` : ''
    return requestApiJson<T[]>(buildUrl(`/batches/${batchId}/fermentation/readings`) + suffix)
  }

  /** The chart's series for a batch. */
  const getChartData = <T = unknown>(batchId: number | string) =>
    requestApiJson<T>(buildUrl(`/batches/${batchId}/fermentation/chart-data`))

  /**
   * The fermentation plan the server works out from the batch's profile and
   * pitch time. Resolves the body as it came; the caller decides whether it is
   * a plan.
   */
  const getFermentationPlan = <T = unknown>(batchId: number | string) =>
    requestApiJson<T>(buildUrl(`/batches/${batchId}/fermentation/plan`))

  /** Add a reading to a batch. The answer's body is not read. */
  const addReading = async (
    batchId: number | string,
    data: Record<string, unknown>
  ) => {
    await sendApiRequest(buildUrl(`/batches/${batchId}/fermentation/readings`), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    })
  }

  /** Change one reading. The answer's body is not read. */
  const updateReading = async (
    readingId: number | string,
    data: Record<string, unknown>
  ) => {
    await sendApiRequest(buildUrl(`/fermentation/readings/${readingId}`), {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    })
  }

  /** Delete one reading. */
  const deleteReading = async (readingId: number | string) => {
    await sendApiRequest(buildUrl(`/fermentation/readings/${readingId}`), {
      method: 'DELETE',
    })
  }

  /**
   * Hide readings from the chart, or show them again (`excluded: false`).
   * `body` names them by `reading_ids`, or by a `start`..`end` window with an
   * optional `device_id` / `manual_only`.
   */
  const excludeReadings = (
    batchId: number | string,
    body: Record<string, unknown>
  ) =>
    postJson(buildUrl(`/batches/${batchId}/fermentation/readings/exclude`), body)

  /** Delete readings permanently. `body` is `{ reading_ids }`. */
  const deleteReadings = (
    batchId: number | string,
    body: Record<string, unknown>
  ) =>
    postJson(buildUrl(`/batches/${batchId}/fermentation/readings/delete`), body)

  return {
    listReadings,
    getChartData,
    getFermentationPlan,
    addReading,
    updateReading,
    deleteReading,
    excludeReadings,
    deleteReadings,
  }
}
