/**
 * The regulator pressure that holds a target carbonation at a keg
 * temperature, from `POST /calculators/carbonation`.
 *
 * Used by the conditioning page's carbonation guide and by the packaging
 * sheet's "Suggested" line under the keg pressure. Asked of the backend
 * rather than worked out here so there is one copy of the equilibrium formula
 * (`modules/brewing_calculations.py`, `calculate_carbonation`), the same one
 * the packaging sheet inverts for "That gives you N volumes".
 *
 * Asked 300 ms after the last change, like the packaging sheet's CO2 line,
 * and only the newest answer is applied (`useLatestRequest`): typing "2.4"
 * fires for "2", "2." and "2.4", and the replies need not arrive in order.
 * `psi` is null while the inputs cannot answer the question (empty, not a
 * number, out of the calculator's range).
 */
import { onBeforeUnmount, ref, watch, type WatchSource } from 'vue'
import { useApi } from '@/composables/useApi'
import { useLatestRequest } from '@/composables/useLatestRequest'

/** The calculator's own bounds (`CarbonationRequest`): °C and volumes. */
const TEMP_RANGE = { min: -10, max: 50 }
const MAX_VOLUMES = 6

const toNumber = (value: unknown): number | null => {
  if (value === null || value === undefined) return null
  const text = typeof value === 'string' ? value.trim().replace(',', '.') : value
  if (text === '') return null
  const n = Number(text)
  return Number.isFinite(n) ? n : null
}

/** The request body, or null when the inputs cannot be asked about. */
export function carbonationRequest(
  volumes: unknown,
  tempC: unknown
): { co2_volumes: number; temp_c: number } | null {
  const v = toNumber(volumes)
  const t = toNumber(tempC)
  if (v === null || t === null) return null
  if (v <= 0 || v > MAX_VOLUMES) return null
  if (t < TEMP_RANGE.min || t > TEMP_RANGE.max) return null
  return { co2_volumes: v, temp_c: t }
}

export function useCarbonationPressure(
  volumes: WatchSource<unknown>,
  tempC: WatchSource<unknown>,
  options: { delayMs?: number } = {}
) {
  const { post } = useApi()
  const latest = useLatestRequest()
  const psi = ref<number | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  let timer: ReturnType<typeof setTimeout> | undefined

  async function ask(v: unknown, t: unknown) {
    const body = carbonationRequest(v, t)
    if (!body) {
      latest.discardInFlight()
      psi.value = null
      error.value = null
      loading.value = false
      return
    }
    loading.value = true
    const { value, stale, latest: newest } = await latest.run(() =>
      post<{ psi: number; bar: number }>('/calculators/carbonation', body, {
        toastOnError: false,
      })
    )
    if (stale) return
    if (newest) loading.value = false
    error.value = value.error.value
    const answer = value.data.value?.psi
    psi.value = typeof answer === 'number' && Number.isFinite(answer) ? answer : null
  }

  watch(
    [volumes, tempC],
    ([v, t]) => {
      if (timer) clearTimeout(timer)
      timer = setTimeout(() => ask(v, t), options.delayMs ?? 300)
    },
    { immediate: true }
  )

  onBeforeUnmount(() => {
    if (timer) clearTimeout(timer)
    latest.discardInFlight()
  })

  return { psi, loading, error }
}
