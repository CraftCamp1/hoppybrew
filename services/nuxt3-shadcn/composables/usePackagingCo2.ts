/**
 * The packaging sheet's live "That gives you N volumes of CO2" line (#66:
 * split out of `components/batch/BatchPackagingSheet.vue`).
 *
 * The figure is derived by the backend from the chosen branch's inputs and
 * never stored, so it cannot drift away from them. It is asked for 300 ms
 * after the last change to those inputs.
 *
 * Called from the sheet's setup, not from the carbonation fields: the figure
 * and its error must survive the branch's fields being swapped out, and the
 * pending timer is cleared when the sheet unmounts.
 */
import { onBeforeUnmount, ref, watch } from 'vue'
import { useApi } from '@/composables/useApi'
import { useLatestRequest } from '@/composables/useLatestRequest'
import {
  packagingCo2Request,
  type PackagingForm,
  type PackagingRaw,
} from '@/composables/packagingSheet'

export function usePackagingCo2(form: PackagingForm, raw: PackagingRaw) {
  const { post: apiPost } = useApi()

  const co2Volumes = ref<number | null>(null)
  const co2Error = ref<string | null>(null)
  const co2Loading = ref(false)

  /**
   * Only the newest answer is applied.
   *
   * Typing "1" then "9" fires two requests; a debounce thins them out but does
   * not order the replies, so without this the panel can settle on the answer
   * for 1 L after the answer for 19 L has already been rendered.
   */
  const latestCo2 = useLatestRequest()
  let co2Timer: ReturnType<typeof setTimeout> | undefined

  async function refreshCo2() {
    const request = packagingCo2Request(form, raw)
    if (!request) {
      // The inputs cannot answer the question. Discard anything in flight, or a
      // reply that is already on its way would refill a line that should be
      // blank.
      latestCo2.discardInFlight()
      co2Volumes.value = null
      co2Error.value = null
      co2Loading.value = false
      return
    }

    co2Loading.value = true
    // toastOnError: false -- the message belongs under the inputs that caused
    // it, not in a toast on top of the sheet.
    const { value, stale, latest } = await latestCo2.run(() =>
      apiPost<{ co2_volumes: number }>(request.path, request.body, {
        toastOnError: false,
      })
    )
    if (stale) return

    // Only the newest request clears the dimming.
    // Replies can arrive out of order, so this one can be worth applying while
    // a newer one is still out; clearing it here made the line look settled a
    // moment before it changed again.
    if (latest) co2Loading.value = false
    co2Error.value = value.error.value
    // Keep the last good figure rather than blanking the line; the error line
    // underneath says it belongs to the previous entry.
    if (value.data.value) co2Volumes.value = value.data.value.co2_volumes
  }

  watch(
    () => [
      form.carbonation_method,
      form.priming_sugar_type,
      raw.packaged_volume_l,
      raw.priming_sugar_g,
      raw.priming_temp_c,
      raw.carb_pressure_psi,
      raw.carb_temp_c,
    ],
    // Debounced, because every keystroke in a number box is a change and the
    // brewer types "19" as "1" then "19".
    () => scheduleCo2()
  )

  function scheduleCo2() {
    if (co2Timer) clearTimeout(co2Timer)
    co2Timer = setTimeout(refreshCo2, 300)
  }

  onBeforeUnmount(() => {
    if (co2Timer) clearTimeout(co2Timer)
  })

  /**
   * Drop the pending request and any reply still on its way (on close).
   *
   * A reply to a request made before this point counts as stale from here on,
   * so it can neither refill the line nor settle a newer request's dimming
   * (#587). Nothing of ours is in flight any more, so the line is not loading.
   */
  function stopCo2() {
    if (co2Timer) clearTimeout(co2Timer)
    co2Timer = undefined
    latestCo2.discardInFlight()
    co2Loading.value = false
  }

  /**
   * Blank the line, as on a fresh open of the sheet.
   *
   * Stops whatever the previous session left running first: the sheet can be
   * closed by its parent without going through `stopCo2`, and a request still
   * out from then would otherwise leave the line dimmed until the next answer,
   * or land its old figure in this session (#587).
   */
  function resetCo2() {
    stopCo2()
    co2Volumes.value = null
    co2Error.value = null
  }

  /**
   * Ask for the figure once pre-fill is done, if the inputs can answer it (#593).
   *
   * Reopening on the same batch blanks the line, but pre-fill writes back the
   * very values that were there, so the watcher above sees no change and the
   * line stayed on "Fill in the fields above" until an input was edited. This
   * goes through the same debounce, so on a first open -- where pre-fill does
   * change the inputs and the watcher fires too -- it is still one request.
   */
  function requestCo2OnOpen() {
    if (packagingCo2Request(form, raw)) scheduleCo2()
  }

  return { co2Volumes, co2Error, co2Loading, resetCo2, stopCo2, requestCo2OnOpen }
}
