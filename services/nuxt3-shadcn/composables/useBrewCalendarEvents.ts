/**
 * The calendar's brew-cycle events, and where each one's date comes from.
 *
 * Extracted from `pages/calendar.vue` by T7b2 so the rule below can be tested
 * on its own rather than by mounting a page with three fetches, two grids and
 * a detail panel. The page still owns everything else it draws -- deliveries,
 * the month and week grids, the legend.
 *
 * The rule, from design note 4.2 and GitHub #400:
 *
 *   a recorded date on `batches`, then the `batch_tasks` milestone,
 *   then -- only for brew day, dry hop and cold crash -- `brew_date + days`.
 *
 * For "Package / Keg" the first line has two entries since the conditioning phase: the real
 * `packaging_date`, then the `planned_packaging_date` the conditioning card
 * records. A plan is still a date the brewer chose, which is what the rule
 * asks for -- unlike `brew_date + 16`, which nobody chose.
 *
 * What changed is the last line. "Package / Keg" used to fall back to
 * `brew_date + 16` and "Ready to Drink" to `brew_date + 30`, so the calendar
 * invented both for all 32 batches with no milestone tasks, including 28
 * archived batches brewed in 2021-2023 whose real bottling dates were sitting
 * unread in `brewfather_data` the whole time. A date presented as fact with no
 * source is the same class of bug as showing a missing value as 0, so those
 * two have no fallback at all now: **no recorded date, no event.**
 *
 * The three that keep their offsets keep them on purpose. For a batch still in
 * planning those dates *are* the plan, and showing a plan as a plan is honest.
 */
import type { BatchTask } from '~/composables/useBatches'
import { calendarDay, localDate } from '~/composables/calendarDay'
import { tx } from '@/lib/translate'

export type EventType =
  | 'brew-day'
  | 'dry-hop'
  | 'cold-crash'
  | 'package'
  | 'ready'
  | 'delivery'
  | 'task'

export interface CalendarEvent {
  id: string
  date: string // YYYY-MM-DD
  type: EventType
  title: string
  subtitle: string
  bgClass: string
  dotClass: string
  link?: string
}

export interface BrewStep {
  type: EventType
  /** Days after the brew date, or null for "there is no fallback". */
  days: number | null
  label: string
  bgClass: string
  dotClass: string
}

export const BREW_STEPS: BrewStep[] = [
  { type: 'brew-day', days: 0, label: tx('Brew Day'), bgClass: 'bg-stage-brewing', dotClass: 'bg-stage-brewing' },
  { type: 'dry-hop', days: 5, label: tx('Dry Hop'), bgClass: 'bg-hop', dotClass: 'bg-hop' },
  { type: 'cold-crash', days: 14, label: tx('Cold Crash'), bgClass: 'bg-stage-conditioning', dotClass: 'bg-stage-conditioning' },
  { type: 'package', days: null, label: tx('Package / Keg'), bgClass: 'bg-stage-packaging', dotClass: 'bg-stage-packaging' },
  // Gold, a beer in the glass: the green of a finished batch is the dry hop's.
  { type: 'ready', days: null, label: tx('Ready to Drink'), bgClass: 'bg-malt', dotClass: 'bg-malt' },
]

/** Step type -> `batch_tasks.milestone_type`. */
export const MILESTONE_TYPE: Record<string, string> = {
  'brew-day': 'brew_day',
  'dry-hop': 'dry_hop',
  'cold-crash': 'cold_crash',
  package: 'keg_day',
  ready: 'ready',
}

/** The `batches` columns that record a step's date. */
export type BatchDateField = 'packaging_date' | 'planned_packaging_date' | 'ready_to_drink_date'

/** The fields of a batch the calendar reads (`Batch` from useBatches fits). */
export interface CalendarBatch extends Partial<Record<BatchDateField, string | null>> {
  id: number | string
  batch_name?: string | null
  batch_number?: string | number | null
  brew_date?: string | null
}

/**
 * Step type -> the columns on `batches` that record a date for it, best first.
 *
 * Read before the milestone task because the write paths write the column and
 * upsert the task to match it, so of the two the column is the authoritative
 * one (design note 4.2 part 3).
 *
 * "Package / Keg" has two, and their order is the rule: **an actual
 * `packaging_date` always wins**, and `planned_packaging_date` only speaks for
 * a batch that has not been packaged yet. A batch keeps its plan on record
 * after it is packaged -- it is worth knowing you kegged four days late -- and
 * the calendar has to show the day it happened, not the day it was meant to.
 */
export const BATCH_DATE_FIELDS: Partial<Record<EventType, BatchDateField[]>> = {
  package: ['packaging_date', 'planned_packaging_date'],
  ready: ['ready_to_drink_date'],
}

/** The first of `fields` this batch has a value for, or null. */
function recordedDate(batch: CalendarBatch, fields: BatchDateField[]): string | null {
  for (const field of fields) {
    const value = batch[field]
    if (value) return calendarDay(String(value))
  }
  return null
}

export function toDateStr(d: Date): string {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

export function addDays(d: Date, days: number): Date {
  const r = new Date(d)
  r.setDate(r.getDate() + days)
  return r
}

/**
 * Every batch event the calendar shows, in batch order.
 *
 * Also emits one `task` event per scheduled `batch_tasks` row that is not
 * already represented by a brew-cycle event, so a milestone whose step was
 * dropped for want of a date is not silently lost -- it appears as the task it
 * is, on the date it actually has.
 */
export function buildBatchEvents(
  batches: CalendarBatch[],
  taskMap: Record<string, BatchTask[]>
): CalendarEvent[] {
  const events: CalendarEvent[] = []

  for (const batch of batches) {
    // A batch with no brew date used to be skipped outright, which after #400
    // would also drop its real packaging date. Only the offset fallbacks need
    // a brew date, so the guard moved down to them.
    //
    // The brew date is read as the calendar day it names (#628): `new Date()`
    // of a bare date, or of the `...T00:00:00Z` a day-only brew date is stored
    // as, is midnight UTC -- the day before west of Greenwich, which moved
    // every offset event a day early there.
    const brewDate = localDate(batch.brew_date)
    const name = batch.batch_name || tx('Batch #{0}', [batch.batch_number ?? batch.id])
    const batchTasks = taskMap[String(batch.id)] ?? []

    // Which task IDs are already represented by a brew-cycle event.
    const coveredTaskIds = new Set<number>()

    for (const step of BREW_STEPS) {
      const milestoneType = MILESTONE_TYPE[step.type]
      const task = milestoneType
        ? batchTasks.find(
            (t) => t.is_milestone && t.milestone_type === milestoneType
          )
        : null
      if (task) coveredTaskIds.add(task.id)

      const fields = BATCH_DATE_FIELDS[step.type]
      const recorded = fields ? recordedDate(batch, fields) : null
      const date =
        recorded ||
        (task?.scheduled_date
          ? calendarDay(task.scheduled_date)
          : step.days !== null && brewDate
            ? toDateStr(addDays(brewDate, step.days))
            : null)

      // The #400 fix: no real date and no fallback means no event.
      if (!date) continue

      events.push({
        id: `batch-${batch.id}-${step.type}`,
        date,
        type: step.type,
        title: name,
        subtitle: task?.completed_at ? `✓ ${step.label}` : step.label,
        bgClass: task?.completed_at ? 'bg-good' : step.bgClass,
        dotClass: task?.completed_at ? 'bg-good' : step.dotClass,
        link: `/batches/${batch.id}`,
      })
    }

    for (const task of batchTasks) {
      if (!task.scheduled_date || coveredTaskIds.has(task.id)) continue
      events.push({
        id: `task-${task.id}`,
        date: calendarDay(task.scheduled_date) ?? task.scheduled_date.slice(0, 10),
        type: 'task',
        title: name,
        subtitle: task.completed_at ? `✓ ${task.title}` : task.title,
        bgClass: task.completed_at ? 'bg-good' : 'bg-neutral',
        dotClass: task.completed_at ? 'bg-good' : 'bg-neutral',
        link: `/batches/${batch.id}`,
      })
    }
  }

  return events
}
