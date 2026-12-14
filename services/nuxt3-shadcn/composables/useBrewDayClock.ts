/**
 * The brew day's one-second clock and the timers read from it (#66).
 *
 * Extracted from BrewDayWorkflow.vue. The brew, mash, boil and whirlpool
 * timers are start times in the saved state; this turns them into what the
 * cards show. The tick lives with the workflow, not with a phase card, so a
 * collapsed card cannot stop it.
 */
import { computed, ref } from 'vue'
import {
  WHIRLPOOL_DEFAULT_MIN,
  brewDayElapsedMinutes,
  brewDayElapsedSeconds,
  formatBrewDayElapsed,
  type BrewDayState,
} from '@/composables/brewDay'

export function useBrewDayClock(state: BrewDayState) {
  const now = ref(Date.now())
  let tick: ReturnType<typeof setInterval> | null = null
  function startTicking() {
    tick = setInterval(() => (now.value = Date.now()), 1000)
  }
  function stopTicking() {
    if (tick) clearInterval(tick)
  }

  const elapsed = computed(() => formatBrewDayElapsed(state.brewStartedAt, now.value))
  const mashElapsed = computed(() => formatBrewDayElapsed(state.mashStartedAt, now.value))
  const boilElapsed = computed(() => formatBrewDayElapsed(state.boilStartedAt, now.value))
  const whirlpoolElapsed = computed(() => formatBrewDayElapsed(state.whirlpoolStartedAt, now.value))
  const boilElapsedSec = computed(() => brewDayElapsedSeconds(state.boilStartedAt, now.value))
  const mashElapsedMin = computed(() => brewDayElapsedMinutes(state.mashStartedAt, now.value))
  // Boil timeline: additions placed along 0..boilTime; marker tracks the timer.
  const boilElapsedMin = computed(() => brewDayElapsedMinutes(state.boilStartedAt, now.value))
  const whirlpoolMins = computed(() => Number(state.whirlpoolMinutes) || WHIRLPOOL_DEFAULT_MIN)
  const whirlpoolDone = computed(() => {
    const sec = brewDayElapsedSeconds(state.whirlpoolStartedAt, now.value)
    if (sec == null) return false
    return sec >= whirlpoolMins.value * 60
  })

  return {
    now,
    startTicking,
    stopTicking,
    elapsed,
    mashElapsed,
    boilElapsed,
    whirlpoolElapsed,
    boilElapsedSec,
    mashElapsedMin,
    boilElapsedMin,
    whirlpoolMins,
    whirlpoolDone,
  }
}
