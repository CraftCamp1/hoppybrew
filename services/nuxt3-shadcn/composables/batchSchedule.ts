/**
 * Pure helpers of the batch page's Brew Schedule card: the milestone kinds
 * with their icon and colour, the default tasks "Seed Defaults" adds and
 * their dates, the task list's counts, and the day a task is printed with.
 *
 * Extracted from pages/batches/[id]/index.vue with the logic unchanged (#66).
 */
import { calendarDay } from '~/composables/calendarDay'
import type { BatchTask, BatchTaskCreate } from '~/composables/useBatches'

export const BATCH_MILESTONE_TYPES = [
  { key: 'brew_day',   icon: 'mdi:fire',             label: 'Brew Day',   color: 'text-amber-500'  },
  { key: 'dry_hop',    icon: 'mdi:leaf',              label: 'Dry Hop',    color: 'text-green-500'  },
  { key: 'cold_crash', icon: 'mdi:snowflake',         label: 'Cold Crash', color: 'text-cyan-500'   },
  { key: 'keg_day',    icon: 'mdi:keg',               label: 'Keg Day',    color: 'text-purple-500' },
  { key: 'ready',      icon: 'mdi:glass-mug-variant', label: 'Ready',      color: 'text-yellow-500' },
]

export function batchMilestoneIcon(type: string | null) {
  return BATCH_MILESTONE_TYPES.find(m => m.key === type)?.icon ?? 'mdi:star'
}
export function batchMilestoneColor(type: string | null) {
  return BATCH_MILESTONE_TYPES.find(m => m.key === type)?.color ?? 'text-amber-500'
}
/** The milestone button's tooltip. */
export function batchMilestoneLabel(type: string | null) {
  return BATCH_MILESTONE_TYPES.find(m => m.key === type)?.label ?? 'Milestone'
}

/** The default schedule; `offset` is whole days from the brew day. */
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

/**
 * The bodies of the `POST /batches/{id}/tasks` calls "Seed Defaults" makes,
 * dated from the brew day and ordered after the `taskCount` tasks already there.
 */
export function batchSeedTaskBodies(
  brewDate: string | Date | null | undefined,
  taskCount: number
): BatchTaskCreate[] {
  return BATCH_SEED_TASKS.map((s, i) => ({
    title: s.title, is_milestone: s.is_milestone, milestone_type: s.milestone_type,
    scheduled_date: batchTaskOffsetDate(brewDate, s.offset) || null, duration_days: s.duration_days,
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
  new Date(scheduledDate + 'T12:00:00').toLocaleDateString('en-GB', { day:'numeric', month:'short' })
