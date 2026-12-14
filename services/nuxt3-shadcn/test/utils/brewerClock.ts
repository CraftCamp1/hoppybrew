/**
 * Dates for tests of "how many days", and a clock to pin them with (#604).
 *
 * The app counts days on the reader's calendar (`composables/calendarDay`).
 * Four specs built their "today" with `new Date().toISOString().slice(0, 10)`,
 * which is the UTC day: between local midnight and UTC midnight that is
 * yesterday, so "conditioning since today" was day 2 and the specs failed for
 * an hour or two every night in Central Europe. `localDay` is the day the app
 * means.
 *
 * `atBrewerTime` makes that hour repeatable: it pins the zone and the instant,
 * so a spec can stand at 00:30 in Berlin (23:30 UTC the day before)
 * whatever the machine's zone and whenever it runs.
 */
import { vi } from 'vitest'
import { calendarDay } from '@/composables/calendarDay'

/** The local calendar day `offsetDays` from today, as `YYYY-MM-DD`. */
export function localDay(offsetDays = 0): string {
  const day = new Date()
  day.setDate(day.getDate() + offsetDays)
  return calendarDay(day)!
}

/** Half past midnight on 12 Dec 2026 in Berlin: still the 11th in UTC. */
export const JUST_AFTER_LOCAL_MIDNIGHT = '2026-12-11T23:30:00Z'

/**
 * Pin the zone and the clock. Only `Date` is faked, so timers and promises
 * run as usual. Undo with `restoreClock` in `afterEach`.
 */
export function atBrewerTime(
  instant: string = JUST_AFTER_LOCAL_MIDNIGHT,
  zone = 'Europe/Berlin'
): void {
  vi.stubEnv('TZ', zone)
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(instant))
}

export function restoreClock(): void {
  vi.useRealTimers()
  vi.unstubAllEnvs()
}
