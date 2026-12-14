/**
 * Water profiles: the list, all of it or one kind (`source` water as it comes
 * out of the tap, `target` water a style calls for), and one profile.
 *
 * Moved out of the planning phase's water card, the profiles hub and the brew
 * day (#5) with the requests unchanged. Rejects with an `ApiError` (see
 * `useApi.ts`) on a non-2xx answer and with fetch's own error when there is no
 * answer.
 */
import { requestApiJson } from '@/composables/useApi'

export type WaterProfileType = 'source' | 'target'

export const useWaterProfiles = () => {
  const { buildUrl } = useApiConfig()

  /** Every water profile, or only the source or target ones. */
  const listWaterProfiles = async <T = unknown>(profileType?: WaterProfileType) =>
    await requestApiJson<T[]>(
      profileType
        ? buildUrl(`/water-profiles?profile_type=${profileType}`)
        : buildUrl('/water-profiles')
    )

  /** One water profile, asked for with the URL alone (the brew day). */
  const getWaterProfile = async <T = unknown>(id: number | string) =>
    await requestApiJson<T>(buildUrl(`/water-profiles/${id}`))

  return { listWaterProfiles, getWaterProfile }
}
