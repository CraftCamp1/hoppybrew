/**
 * A batch's process steps as recorded (`GET /batches/{id}/steps`, 0100), and
 * what the pages read off a record: whether a step is done, how long its wait
 * still runs, and the day the wait ends on the brewer's calendar
 * (docs/beverage-types.md).
 *
 * Which steps a batch has is its beverage type's (`steps` in
 * lib/beverageTypes.ts). A record says one of them was done: when, how long
 * to wait before going on, and what was measured around it. What was added at
 * a step is not here: those are the batch's own ingredient rows.
 *
 * No Vue, no network.
 */
import { calendarDay } from '@/composables/calendarDay'
import { tx, uiLocale } from '@/lib/translate'

/** One step record, as the API returns it. */
export interface BatchStepRecord {
  id: number
  batch_id: number
  step_key: string
  done_at: string
  wait_hours: number | null
  /** `done_at + wait_hours`; null without a wait. */
  wait_until: string | null
  volume_before_l: number | null
  gravity_before: number | null
  gravity_after: number | null
  notes: string | null
  /** The Brew Schedule task that says the wait is over. */
  task_id: number | null
  created_at?: string
  updated_at?: string
}

/**
 * The body of `POST /batches/{id}/steps`. Posting a key that already has a
 * record changes that record: a key sent replaces what is stored, a key left
 * out keeps it.
 */
export interface BatchStepPayload {
  step_key: string
  /** When the step was done; now when left out. */
  done_at?: string | null
  /** Left out of a first record: the step's own wait. 0 or null: none. */
  wait_hours?: number | null
  volume_before_l?: number | null
  gravity_before?: number | null
  gravity_after?: number | null
  notes?: string | null
  /** The brewer's own calendar day the wait ends on, for the task's date. */
  wait_ends_on?: string | null
}

/** The longest wait the API takes: thirty days. */
export const WAIT_HOURS_MAX = 720

/** The latest record of a step, or null when it was not recorded. */
export function stepRecord(
  steps: readonly BatchStepRecord[] | null | undefined,
  key: string
): BatchStepRecord | null {
  let latest: BatchStepRecord | null = null
  for (const step of steps ?? []) {
    if (step.step_key === key) latest = step
  }
  return latest
}

/** Milliseconds of a record's wait still to run at `now`; 0 when over or none. */
export function waitRemainingMs(
  record: Pick<BatchStepRecord, 'wait_until'> | null | undefined,
  now: number = Date.now()
): number {
  if (!record?.wait_until) return 0
  const until = new Date(record.wait_until).getTime()
  if (Number.isNaN(until)) return 0
  return Math.max(0, until - now)
}

/**
 * A wait as a countdown: "23 h 12 min" from an hour up, "12 min 05 s" under
 * it, and null once nothing is left. Minutes are rounded down, so "0 min" is
 * never shown while seconds remain.
 */
export function formatCountdown(ms: number): string | null {
  if (!Number.isFinite(ms) || ms <= 0) return null
  const seconds = Math.ceil(ms / 1000)
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  if (hours >= 1) return tx('{0} h {1} min', [hours, String(minutes).padStart(2, '0')])
  return tx('{0} min {1} s', [minutes, String(seconds % 60).padStart(2, '0')])
}

/**
 * The calendar day, on this device, that a wait of `hours` from `doneAt`
 * ends on: what the API dates the wait's task with (`wait_ends_on`). Null
 * without a wait.
 */
export function waitEndsOn(doneAt: Date | string, hours: number | null | undefined): string | null {
  if (hours == null || !(hours > 0)) return null
  const start = new Date(doneAt).getTime()
  if (Number.isNaN(start)) return null
  return calendarDay(new Date(start + hours * 3_600_000)) ?? null
}

/** "Tue 22 Dec, 18:30": a moment as the step cards print it. */
export function formatStepMoment(iso: string | null | undefined, timeZone?: string): string | null {
  if (!iso) return null
  const when = new Date(iso)
  if (Number.isNaN(when.getTime())) return null
  const day = when.toLocaleDateString(uiLocale('en-GB'), {
    weekday: 'short', day: 'numeric', month: 'short', timeZone,
  })
  const clock = when.toLocaleTimeString('en-GB', {
    hour: '2-digit', minute: '2-digit', hour12: false, timeZone,
  })
  return `${day}, ${clock}`
}

/** What a typed wait is, in hours: a number from 0 to the API's ceiling, else null. */
export function parseWaitHours(raw: string | number | null | undefined): number | null {
  const text = String(raw ?? '').trim().replace(',', '.')
  if (text === '') return null
  const hours = Number(text)
  if (!Number.isFinite(hours) || hours < 0 || hours > WAIT_HOURS_MAX) return null
  return hours
}
