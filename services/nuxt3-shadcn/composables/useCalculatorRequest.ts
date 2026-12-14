/**
 * Ask a backend calculator, live, as the brewer types (GitHub #428).
 *
 * Every brewing formula used to exist twice: in Python behind an endpoint
 * nothing called, and in TypeScript behind the Tools tabs. They agreed only
 * because somebody had checked by hand, and twice they had not (#398 priming,
 * #401 strike water). The browser copies are gone; a panel that needs a
 * number asks the endpoint through this.
 *
 * It is the Priming tab's request handling, which #398 and its reviews got
 * right, taken out of the page so that each panel does not grow its own:
 *
 *   - `body()` returns the request, or `null` while the form cannot be
 *     answered (an empty box). `null` blanks the panel and throws away any
 *     reply still in flight, so a late answer cannot refill it.
 *   - Changes are debounced: "19" is typed as "1" then "19".
 *   - Replies are ordered with `useLatestRequest`, so a slow answer to an old
 *     question never lands on top of a newer one, and the loading flag clears
 *     only when nothing newer is still out.
 *   - `loading` is true from the keystroke, not from the request, so a panel
 *     can dim a figure that no longer belongs to what is in the boxes.
 *   - When a request fails the last good answer stays in `result` and `error`
 *     carries the reason; the panel says the figures are from the previous
 *     entry. `toastOnError` is off because the panel shows the message inline.
 *
 * The request goes through `useApi`, so it carries the bearer token (#365).
 */
import { onBeforeUnmount, ref, watch } from 'vue'
import type { Ref } from 'vue'
import { useApi } from '@/composables/useApi'
import { useLatestRequest } from '@/composables/useLatestRequest'

export interface CalculatorRequest<TResult> {
  result: Ref<TResult | null>
  loading: Ref<boolean>
  error: Ref<string | null>
}

export const CALCULATOR_DEBOUNCE_MS = 300

export function useCalculatorRequest<TResult>(
  path: string,
  body: () => Record<string, unknown> | null,
  debounceMs: number = CALCULATOR_DEBOUNCE_MS
): CalculatorRequest<TResult> {
  const result = ref<TResult | null>(null) as Ref<TResult | null>
  const loading = ref(false)
  const error = ref<string | null>(null)

  const { post } = useApi()
  const latest = useLatestRequest()

  async function ask(payload: Record<string, unknown>) {
    const reply = await latest.run(() =>
      post<TResult>(path, payload, { toastOnError: false })
    )
    // A newer answer is already on screen, or the form has since gone
    // unanswerable; either way this one is about inputs the brewer left.
    if (reply.stale) return

    // Only the newest request clears the flag: this reply is worth
    // applying, but if a newer one is still out the panel is not settled.
    if (reply.latest) loading.value = false
    error.value = reply.value.error.value
    if (reply.value.data.value) result.value = reply.value.data.value
  }

  let timer: ReturnType<typeof setTimeout> | undefined

  watch(
    body,
    (payload) => {
      if (timer) clearTimeout(timer)
      if (payload === null) {
        // At once, not after the debounce: a reply landing in that window
        // would refill a panel the brewer has just emptied a box of.
        latest.discardInFlight()
        result.value = null
        error.value = null
        loading.value = false
        return
      }
      loading.value = true
      timer = setTimeout(() => ask(payload), debounceMs)
    },
    { immediate: true }
  )

  onBeforeUnmount(() => {
    if (timer) clearTimeout(timer)
  })

  return { result, loading, error }
}
