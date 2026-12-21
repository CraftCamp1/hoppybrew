/**
 * The conditioning page's carbonation estimate, from
 * `GET /batches/{id}/conditioning/carbonation`: how much CO2 the beer holds
 * by now, where the conditions it is kept at take it, and when it gets there
 * (`modules/carbonation_estimate.py` has the model).
 *
 * `targetVolumes` is the page's suggestion (the style's usual level) for a
 * batch that has no target of its own; the server uses the batch's when it
 * has one. The URL is spelled out in full so the backend's route-contract
 * test can read it.
 */
import { ref } from 'vue'
import { requestApiJson } from '@/composables/useApi'
import type { CarbonationEstimate } from '@/composables/fermentationSeries/conditioning'

export const useCarbonationEstimate = (batchId: () => number | string) => {
  const { buildUrl } = useApiConfig()
  const estimate = ref<CarbonationEstimate | null>(null)

  const fetchEstimate = async (targetVolumes?: number | null) => {
    const query =
      targetVolumes != null && Number.isFinite(targetVolumes) && targetVolumes > 0
        ? `?target_co2_volumes=${encodeURIComponent(String(targetVolumes))}`
        : ''
    try {
      estimate.value = await requestApiJson<CarbonationEstimate>(
        buildUrl(`/batches/${batchId()}/conditioning/carbonation`) + query
      )
    } catch (err) {
      // The estimate explains the readings; without it they still show.
      console.error('Error fetching the carbonation estimate:', err)
      estimate.value = null
    }
    return estimate.value
  }

  return { estimate, fetchEstimate }
}
