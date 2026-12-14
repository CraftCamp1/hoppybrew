/**
 * The hop schedule tool's two backend calculators: the IBU schedule for a list
 * of hops, and substitutes for one hop.
 *
 * Moved out of `components/tools/HopScheduleOptimizer.vue` (#5) with the
 * requests unchanged. Both reject with an `ApiError` (see `useApi.ts`) on a
 * non-2xx answer and with fetch's own error when there is no answer, and
 * resolve the backend's JSON answer. The URLs are spelled out in full so the
 * backend's route-contract test can read them.
 */
import { requestApiJson } from '@/composables/useApi'

const postJson = <T>(url: string, body: Record<string, unknown>) =>
  requestApiJson<T>(url, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
  })

export const useHopSchedule = () => {
  const { buildUrl } = useApiConfig()

  /**
   * IBU contributions and the total for `{ hops, batch_size_l, boil_gravity }`.
   */
  const calculateHopSchedule = <T = unknown>(body: Record<string, unknown>) =>
    postJson<T>(buildUrl('/api/calculators/hop-schedule'), body)

  /** Substitutes for `{ hop_name, alpha_acid }`. Resolves `{ substitutes }`. */
  const findHopSubstitutions = <T = unknown>(body: Record<string, unknown>) =>
    postJson<T>(buildUrl('/api/calculators/hop-substitutions'), body)

  return { calculateHopSchedule, findHopSubstitutions }
}
