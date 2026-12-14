/**
 * The brew day's saved state (`brew_day_state`) and its debounced save (#66).
 *
 * Extracted from BrewDayWorkflow.vue. The workflow calls this once in its own
 * setup, so the state outlives the phase cards: collapsing a card unmounts
 * its contents, never the state they show.
 */
import { reactive, watch } from 'vue'
import { onRefused } from '@/composables/useApi'
import { useBatches } from '@/composables/useBatches'
import {
  restoreBrewDayState,
  type BrewDayBatchSource,
  type BrewDayState,
} from '@/composables/brewDay'

/** How long the state must sit still before it is saved. */
export const BREW_DAY_SAVE_DEBOUNCE_MS = 600

export function useBrewDayState(batch: BrewDayBatchSource) {
  const state = reactive<BrewDayState>(restoreBrewDayState(batch()?.brew_day_state))

  // Persist brew_day_state with a lightweight, debounced PUT directly — NOT via
  // the parent's update handler, which refetches the whole batch and caused the
  // page to "refresh" (and the pH input to lose focus) on every change.
  const { saveBrewDayState } = useBatches()
  let persistTimer: ReturnType<typeof setTimeout> | null = null
  async function persistState() {
    const id = batch()?.id
    if (!id) return
    try {
      // The status was never checked (#403, T8 review). `brew_day_state` is
      // declared on `BatchUpdate`, so nothing is refused today -- but
      // `extra="forbid"` means the next key added to this body comes back as a
      // 422, and an unchecked response would swallow it exactly the way the
      // notes box swallowed its own loss for a year. A brew day is hours long
      // and this is the only thing persisting it, so a silent failure here
      // costs the whole session.
      await saveBrewDayState(id, JSON.parse(JSON.stringify(state))).catch(
        onRefused((refused) => {
          console.error(
            `Failed to persist brew day state: ${refused.status} ${refused.statusText}`,
            refused.body
          )
        })
      )
    } catch (e) {
      console.error('Failed to persist brew day state:', e)
    }
  }
  watch(
    state,
    () => {
      if (persistTimer) clearTimeout(persistTimer)
      persistTimer = setTimeout(persistState, BREW_DAY_SAVE_DEBOUNCE_MS)
    },
    { deep: true }
  )

  /** Drop a pending save; call from `onBeforeUnmount`. */
  function cancelPendingSave() {
    if (persistTimer) clearTimeout(persistTimer)
  }

  return { state, persistState, cancelPendingSave }
}
