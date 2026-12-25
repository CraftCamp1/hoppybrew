/**
 * Pure helpers of the batch page's Brew Schedule card: the milestone kinds
 * with their icon and colour, the default tasks "Seed Defaults" adds and
 * their dates, the task list's counts, and the day a task is printed with.
 *
 * Extracted from pages/batches/[id]/index.vue with the logic unchanged (#66).
 */
import { calendarDay } from '~/composables/calendarDay'
import type { BatchTask, BatchTaskCreate } from '~/composables/useBatches'
import { beverageTypeDefinition } from '~/lib/beverageTypes'
import { tx, uiLocale } from '@/lib/translate'

export const BATCH_MILESTONE_TYPES = [
  { key: 'brew_day',   icon: 'mdi:fire',             label: tx('Brew Day'),   color: 'text-stage-brewing'  },
  { key: 'dry_hop',    icon: 'mdi:leaf',              label: tx('Dry Hop'),    color: 'text-hop'  },
  { key: 'cold_crash', icon: 'mdi:snowflake',         label: tx('Cold Crash'), color: 'text-stage-conditioning'   },
  { key: 'keg_day',    icon: 'mdi:keg',               label: tx('Keg Day'),    color: 'text-stage-packaging' },
  { key: 'ready',      icon: 'mdi:glass-mug-variant', label: tx('Ready'),      color: 'text-stage-complete' },
]

export function batchMilestoneIcon(type: string | null) {
  return BATCH_MILESTONE_TYPES.find(m => m.key === type)?.icon ?? 'mdi:star'
}
export function batchMilestoneColor(type: string | null) {
  return BATCH_MILESTONE_TYPES.find(m => m.key === type)?.color ?? 'text-neutral'
}
/** The milestone button's tooltip. */
export function batchMilestoneLabel(type: string | null) {
  return BATCH_MILESTONE_TYPES.find(m => m.key === type)?.label ?? tx('Milestone')
}

/**
 * The default schedule; `offset` is whole days from the brew day.
 *
 * The Dry Hop milestone is only added for a batch that has a dry-hop addition
 * (`batchSeedTaskBodies`): it used to be added to every batch, so a recipe
 * with all its hops in the boil got a "Dry Hop" day nobody had planned.
 */
export const BATCH_SEED_TASKS = [
  { title: 'Preparation Day',       is_milestone: false, milestone_type: null,         offset: -1, duration_days: 1   },
  { title: 'Sanitation & Cleaning', is_milestone: false, milestone_type: null,         offset: -1, duration_days: 0.5 },
  { title: 'Water Collection',      is_milestone: false, milestone_type: null,         offset: -1, duration_days: 1   },
  { title: 'Brew Day',              is_milestone: true,  milestone_type: 'brew_day',   offset:  0, duration_days: 1   },
  { title: 'Cleanup Day',           is_milestone: false, milestone_type: null,         offset:  1, duration_days: 0.5 },
  { title: 'Dry Hop',               is_milestone: true,  milestone_type: 'dry_hop',    offset:  5, duration_days: null},
  { title: 'Cold Crash',            is_milestone: true,  milestone_type: 'cold_crash', offset: 14, duration_days: 2   },
  { title: 'Kegging Prep',          is_milestone: false, milestone_type: null,         offset: 15, duration_days: 0.5 },
  { title: 'Kegging Day',           is_milestone: true,  milestone_type: 'keg_day',    offset: 16, duration_days: 1   },
  { title: 'Conditioning',          is_milestone: false, milestone_type: null,         offset: 16, duration_days: 14  },
  { title: 'Ready to Drink',        is_milestone: true,  milestone_type: 'ready',      offset: 30, duration_days: null},
]

/** The calendar day `days` after the brew day, or '' when there is no brew date. */
export function batchTaskOffsetDate(
  brewDate: string | Date | null | undefined,
  days: number
): string {
  // The brew day on the brewer's calendar, then whole local days from it. It
  // was `toISOString().slice(0, 10)`, the UTC day, which put every task for an
  // imported batch (brew date stored as 22:00Z, local midnight) a day early.
  const brewDay = calendarDay(brewDate)
  if (!brewDay) return ''
  const d = new Date(`${brewDay}T12:00:00`)
  d.setDate(d.getDate() + days)
  return calendarDay(d) ?? ''
}

/** Day of the default Cold Crash, counted from the brew day. */
const COLD_CRASH_OFFSET = 14
/** Dry Hop's day when the addition says nothing about how long it stays in. */
const DRY_HOP_DEFAULT_OFFSET = 5

/** A hop addition as the batch carries it: its use, and its time (days for a dry hop). */
export interface ScheduleHop {
  use?: string | null
  time?: number | string | null
}

/** "Dry Hop", "dry hop", "Dry-hop": the use of a dry-hop addition. */
export const isDryHopUse = (use: string | null | undefined): boolean =>
  !!use && /dry[\s-]?hop/i.test(use)

/**
 * When the default Dry Hop goes in, in days from the brew day, or null when
 * the batch has no dry-hop addition (and so gets no Dry Hop milestone).
 *
 * A dry hop's time is how many days the hops stay in, and they come out at
 * the cold crash; so the longest addition starts that many days before it.
 * With no usable time it keeps the old day 5, and never earlier than day 2.
 */
export function batchDryHopOffset(hops: readonly ScheduleHop[] | null | undefined): number | null {
  const dry = (hops ?? []).filter(h => isDryHopUse(h.use))
  if (!dry.length) return null
  const days = dry
    .map(h => Number(h.time))
    .filter(n => Number.isFinite(n) && n > 0)
  if (!days.length) return DRY_HOP_DEFAULT_OFFSET
  return Math.max(2, COLD_CRASH_OFFSET - Math.round(Math.max(...days)))
}

/**
 * The bodies of the `POST /batches/{id}/tasks` calls "Seed Defaults" makes,
 * dated from the brew day and ordered after the `taskCount` tasks already there.
 * `hops` are the batch's hop additions: Dry Hop is only included when one of
 * them is a dry hop. `beverageType` is the batch's; none is a beer.
 */
export function batchSeedTaskBodies(
  brewDate: string | Date | null | undefined,
  taskCount: number,
  hops?: readonly ScheduleHop[] | null,
  beverageType?: string | null
): BatchTaskCreate[] {
  const dryHopOffset = batchDryHopOffset(hops)
  // What the drink leaves out or calls something else (lib/beverageTypes.ts):
  // a cider has no water to collect and a must day for a brew day.
  const { skip, rename } = beverageTypeDefinition(beverageType).schedule
  return BATCH_SEED_TASKS
    .filter(s => s.milestone_type !== 'dry_hop' || dryHopOffset !== null)
    .filter(s => !skip.includes(s.title))
    .map((s, i) => ({
      title: rename[s.title] ?? s.title, is_milestone: s.is_milestone, milestone_type: s.milestone_type,
      scheduled_date:
        batchTaskOffsetDate(brewDate, s.milestone_type === 'dry_hop' ? dryHopOffset! : s.offset) || null,
      duration_days: s.duration_days,
      sort_order: taskCount + i,
    }))
}

/** The tasks that are not sub-tasks. */
export const batchTopLevelTasks = (tasks: BatchTask[]) => tasks.filter(t => !t.parent_id)

/** The sub-tasks of one task. */
export const batchSubtasksOf = (tasks: BatchTask[], parentId: number) =>
  tasks.filter(t => t.parent_id === parentId)

/** How many top-level tasks are done. */
export const batchCompletedTaskCount = (tasks: BatchTask[]) =>
  tasks.filter(t => !!t.completed_at && !t.parent_id).length

/** Put a saved task in the place of the one with its id (in place). */
export function replaceBatchTask(tasks: BatchTask[], id: number, updated: BatchTask) {
  const i = tasks.findIndex(t => t.id === id)
  if (i !== -1) tasks[i] = updated
}

/** A task's `YYYY-MM-DD` as the card prints it: "14 Dec". */
export const batchTaskDayLabel = (scheduledDate: string) =>
  new Date(scheduledDate + 'T12:00:00').toLocaleDateString(uiLocale('en-GB'), { day:'numeric', month:'short' })
