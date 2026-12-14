/**
 * Mash profiles: one profile and its steps, adding a step, and the
 * built-in templates a new profile can start from.
 *
 * Moved out of the mash profile page, the template picker, the profiles hub
 * and the brew day (#5) with the requests unchanged. Each function rejects with an `ApiError`
 * (see `useApi.ts`) on a non-2xx answer and with fetch's own error when there
 * is no answer; the screens word their own messages from that.
 */
import { requestApiJson, sendApiRequest } from '@/composables/useApi'

export interface NewMashStep {
  name: string
  type?: string
  step_temp?: number
  step_time?: number
  ramp_time?: number
  description?: string
}

const acceptJson = (): RequestInit => ({
  method: 'GET',
  headers: { Accept: 'application/json' },
})

export const useMashProfiles = () => {
  const { buildUrl } = useApiConfig()

  /** One mash profile, without its steps. */
  const getMashProfile = async <T = unknown>(id: number | string) =>
    await requestApiJson<T>(buildUrl(`/api/mash/${id}`), acceptJson())

  /** The steps of one mash profile, asking for JSON (the profile page). */
  const getMashSteps = async <T = unknown>(id: number | string) =>
    await requestApiJson<T>(buildUrl(`/api/mash/${id}/steps`), acceptJson())

  /**
   * The steps of one mash profile, asked for with the URL alone, as the brew
   * day asks for them.
   */
  const listMashSteps = async <T = unknown>(id: number | string) =>
    await requestApiJson<T[]>(buildUrl(`/mash/${id}/steps`))

  /** Add a step to a mash profile. */
  const addMashStep = async (id: number | string, step: NewMashStep) => {
    await sendApiRequest(buildUrl(`/api/mash/${id}/steps`), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(step),
    })
  }

  /** The built-in mash templates (single infusion, step mash, ...). */
  const listMashTemplates = async <T = unknown>() =>
    await requestApiJson<T[]>(buildUrl('/api/mash/templates'), acceptJson())

  return {
    getMashProfile,
    getMashSteps,
    listMashSteps,
    addMashStep,
    listMashTemplates,
  }
}
