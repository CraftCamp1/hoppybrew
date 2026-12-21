/**
 * One definition of "when did this phase start" and "how long has it been in
 * it".
 *
 * There were **four** copies of this question in the app, and no two of them
 * agreed:
 *
 *  1. `BatchPhaseNavigation.getDaysInCurrentPhase()` -- read the phase's start
 *     date from a map that named two columns **which do not exist**
 *     (`fermentation_start_date`, `completion_date`), so the fermentation and
 *     complete pips had silently shown no date since the day they were
 *     written; counted `Math.ceil` of an absolute difference, so a date in the
 *     future counted *up*; and for `planning` read `created_at`, a timestamp,
 *     so a batch created three hours ago was "1 day in phase".
 *  2. `BatchConditioningPhase.daysInConditioning` -- the considered one: day 1
 *     is the day it went in, nothing shown when there is no date, nothing
 *     shown for a future date. Off by one from (1) wherever both appeared.
 *  3. `BatchCard.daysInStage` -- the same ghost column, the same `abs`/`ceil`,
 *     and a `brew_date || created_at` fallback that printed "1,847 days in
 *     stage" on a batch archived in 2021.
 *  4. `pages/batches/index.vue calculateDaysInStage` -- a copy of (3).
 *
 * The definition, settled on this task:
 *
 * - A phase starts on the date in **its own column** where the phase owns one
 *   (`brew_date`; `conditioning_start_date`, else `packaging_date`, since
 *   conditioning starts when the beer is kegged or bottled). Those are facts
 *   a brewer entered about the beer, and they stay authoritative.
 * - Otherwise it starts on the `changed_at` of the **latest
 *   `batch_workflow_history` row into that status**, read as a calendar date.
 *   That is what the history table is for, and it is why this task adds no new
 *   date columns: a `completed_date` would have been NULL on all 30 of live's
 *   finished batches with nothing honest to backfill it from.
 * - `planning` additionally falls back to `created_at`. A batch's creation
 *   *is* when its planning began, and that is a column rather than an
 *   inference -- the bug there was counting hours, not the source.
 * - Otherwise **null**, and every caller renders nothing. Not 0, not today,
 *   not `brew_date + 30`. On live that means the 28 archived and 2 complete
 *   batches show no "days in phase" at all, because there is no history row
 *   into `complete` or `archived` anywhere in the database and inventing one
 *   would be the same class of mistake as the calendar's fabricated
 *   "Ready to Drink" dates (design note 4.2).
 *
 * Day 1 is the day it went in, which is how a brewer counts and how (2)
 * already counted.
 */
import type { Batch, BatchStatus, WorkflowHistoryEntry } from '@/composables/useBatches'
import { calendarDay } from '@/composables/calendarDay'

/**
 * The five phases the navigation shows, in the order they happen (2.3.0).
 *
 * Packaging is not one of them: kegging or bottling is the step from
 * fermentation into conditioning, and the beer conditions in the keg or the
 * bottle.
 */
export const PHASE_ORDER: BatchStatus[] = [
  'planning',
  'brewing',
  'fermenting',
  'conditioning',
  'complete',
]

/**
 * The phase a status is shown as: itself, except the legacy `packaging`,
 * which is conditioning now (migration 0096 moved every such batch there).
 */
export function phaseOfStatus(status: BatchStatus): BatchStatus
export function phaseOfStatus(status: BatchStatus | null | undefined): BatchStatus | null
export function phaseOfStatus(status: BatchStatus | null | undefined): BatchStatus | null {
  if (!status) return null
  return status === 'packaging' ? 'conditioning' : status
}

/**
 * The batch columns that date each phase, where they exist, first one first.
 *
 * `fermenting` and `complete` are absent on purpose: no column dates them, and
 * the two that used to be named here never existed. `archived` is absent for
 * the same reason -- it is not one of the phases, but a batch can be in it,
 * and the history row is the only record of when it got there. Conditioning
 * falls back to the packaging date: it starts when the beer is kegged or
 * bottled.
 */
const PHASE_START_COLUMNS: Partial<Record<BatchStatus, (keyof Batch)[]>> = {
  brewing: ['brew_date'],
  conditioning: ['conditioning_start_date', 'packaging_date'],
}

/** A date, a datetime or a timestamp as a plain `YYYY-MM-DD`, or null. */
function toCalendarDate(value: unknown): string | null {
  if (!value) return null
  // A bare date, a naive datetime, or a day-only value stored as midnight UTC
  // is taken as written: formatting `2021-12-27T00:00:00Z` back in London's or
  // Oslo's zone must not move a brewer's own date. Any other timestamp is an
  // instant -- since #318 the API sends it with an offset -- and is read on
  // the reader's calendar: a status change at 23:30 UTC in December happened
  // the next day east of UTC. See `calendarDay`.
  return calendarDay(value instanceof Date ? value : String(value))
}

/**
 * The latest transition into `phase`, as a calendar date, or null.
 *
 * Latest rather than first: a batch moved back to conditioning to re-record a
 * packaging run started that conditioning stint on the day it went back, not
 * months earlier. `batch_workflow_history` is append-only, so the rows are the
 * whole record and the last one is the current one.
 */
function historyStart(
  phase: BatchStatus,
  history: WorkflowHistoryEntry[] | undefined
): string | null {
  if (!history?.length) return null
  let latest: string | null = null
  for (const entry of history) {
    if (entry.to_status !== phase) continue
    const changed = entry.changed_at
    if (!changed) continue
    if (latest === null || String(changed) > String(latest)) {
      latest = String(changed)
    }
  }
  return toCalendarDate(latest)
}

/**
 * The date `phase` started for this batch, as `YYYY-MM-DD`, or null.
 *
 * Null means "there is no record of it", and every caller must render nothing
 * rather than a guess.
 */
export function phaseStartDate(
  batch: Partial<Batch> | null | undefined,
  phase: BatchStatus,
  history?: WorkflowHistoryEntry[]
): string | null {
  if (!batch) return null

  for (const column of PHASE_START_COLUMNS[phase] ?? []) {
    const fromColumn = toCalendarDate((batch as Record<string, unknown>)[column])
    if (fromColumn) return fromColumn
  }

  const fromHistory = historyStart(phase, history)
  if (fromHistory) return fromHistory

  // A batch's creation is when its planning began. Only for planning: for any
  // other phase it would be a fabrication, which is the whole point of the
  // null below.
  if (phase === 'planning') return toCalendarDate(batch.created_at)

  return null
}

/** Local midnight for a `YYYY-MM-DD`, so day arithmetic is in whole days. */
function atLocalMidnight(day: string): Date | null {
  const parsed = new Date(`${day}T00:00:00`)
  return Number.isNaN(parsed.getTime()) ? null : parsed
}

/**
 * Whole days from `start` to today, counting the start day as day 1.
 *
 * Null -- so the caller shows nothing -- for no start date, an unreadable one,
 * and a start date in the future. A future start is a correction in progress,
 * not a beer that has been in a phase for minus three days, and the old
 * `Math.abs` turned exactly that into a confident positive number.
 */
export function daysSince(start: string | null | undefined): number | null {
  if (!start) return null
  const from = atLocalMidnight(start)
  if (!from) return null
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const days = Math.round((today.getTime() - from.getTime()) / 86400000) + 1
  return days >= 1 ? days : null
}

/**
 * How many days this batch has been in the phase it is actually in, or null.
 *
 * `batch.status`, never the phase being *viewed*: the phase icons let any
 * batch be looked at from any phase, and "days in phase" is a fact about the
 * batch rather than about what is on screen.
 */
export function daysInCurrentPhase(
  batch: Partial<Batch> | null | undefined,
  history?: WorkflowHistoryEntry[]
): number | null {
  if (!batch?.status) return null
  return daysSince(phaseStartDate(batch, phaseOfStatus(batch.status), history))
}

/** The same three functions, for components that prefer a composable. */
export const useBatchPhase = () => ({
  PHASE_ORDER,
  phaseOfStatus,
  phaseStartDate,
  daysSince,
  daysInCurrentPhase,
})
