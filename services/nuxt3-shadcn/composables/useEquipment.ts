/**
 * Equipment profiles: the list, one profile, and create / update / delete.
 *
 * Moved out of the equipment page, the profiles hub, the planning phase's
 * equipment picker and the brew day (#5) with the requests unchanged. Each
 * function rejects with an `ApiError` (see `useApi.ts`) on a non-2xx answer and
 * with fetch's own error when there is no answer; the callers decide what the
 * brewer sees, as they did before.
 *
 * The equipment router is mounted at /equipment-profiles (#233), beside
 * /water-profiles and /fermentation-profiles. Until then it was /equipment,
 * which still answers for one release, for a browser on the old bundle. The
 * backend's route-contract test reads the literals below.
 */
import { requestApiJson, sendApiRequest } from '@/composables/useApi'

export const useEquipment = () => {
  const { buildUrl } = useApiConfig()

  /** Every equipment profile, asked for with the URL alone. */
  const listEquipment = async <T = unknown>() =>
    await requestApiJson<T[]>(buildUrl('/equipment-profiles'))

  /** Every equipment profile, asking for JSON (the equipment page). */
  const listEquipmentProfiles = async <T = unknown>() =>
    await requestApiJson<T[]>(buildUrl('/equipment-profiles'), {
      method: 'GET',
      headers: {
        Accept: 'application/json',
      },
    })

  /** One equipment profile, asked for with the URL alone (the brew day). */
  const getEquipment = async <T = unknown>(id: number | string) =>
    await requestApiJson<T>(buildUrl(`/equipment-profiles/${id}`))

  /** Create an equipment profile (the page's new and duplicate). */
  const createEquipment = async (data: unknown) => {
    await sendApiRequest(buildUrl('/equipment-profiles'), {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify(data),
    })
  }

  /**
   * Replace an equipment profile with `data` (the page's edit dialog), or
   * change only the fields `data` carries (the brew day's `heat_profile`).
   */
  const updateEquipment = async (id: string | number, data: unknown) => {
    await sendApiRequest(buildUrl(`/equipment-profiles/${id}`), {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify(data),
    })
  }

  /** Delete an equipment profile (the equipment page). Answers 204, no body. */
  const deleteEquipment = async (id: string | number) => {
    await sendApiRequest(buildUrl(`/equipment-profiles/${id}`), {
      method: 'DELETE',
      headers: {
        Accept: 'application/json',
      },
    })
  }

  return {
    listEquipment,
    listEquipmentProfiles,
    getEquipment,
    createEquipment,
    updateEquipment,
    deleteEquipment,
  }
}
