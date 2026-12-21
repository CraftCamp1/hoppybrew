/**
 * The Brew Schedule card's pure helpers (#66), split out of
 * pages/batches/[id]/index.vue: the milestone kinds, the default tasks and
 * their dates, the task list's counts and the day a task is printed with.
 */
import { describe, expect, it } from 'vitest'

import {
  BATCH_MILESTONE_TYPES,
  BATCH_SEED_TASKS,
  batchCompletedTaskCount,
  batchDryHopOffset,
  batchMilestoneColor,
  batchMilestoneIcon,
  batchMilestoneLabel,
  batchSeedTaskBodies,
  batchSubtasksOf,
  batchTaskDayLabel,
  batchTaskOffsetDate,
  batchTopLevelTasks,
  replaceBatchTask,
} from '@/composables/batchSchedule'
import type { BatchTask } from '@/composables/useBatches'

const task = (id: number, extra: Partial<BatchTask> = {}): BatchTask => ({
  id,
  batch_id: 7,
  parent_id: null,
  title: `Task ${id}`,
  is_milestone: false,
  milestone_type: null,
  scheduled_date: null,
  duration_days: null,
  completed_at: null,
  notes: null,
  sort_order: id,
  ...extra,
})

describe('the milestone kinds', () => {
  it('are brew day, dry hop, cold crash, keg day and ready', () => {
    expect(BATCH_MILESTONE_TYPES.map((m) => m.key)).toEqual([
      'brew_day', 'dry_hop', 'cold_crash', 'keg_day', 'ready',
    ])
  })

  it('give a kind its icon, colour and label', () => {
    expect(batchMilestoneIcon('dry_hop')).toBe('mdi:leaf')
    expect(batchMilestoneColor('dry_hop')).toBe('text-green-500')
    expect(batchMilestoneLabel('dry_hop')).toBe('Dry Hop')
    expect(batchMilestoneIcon('keg_day')).toBe('mdi:keg')
    expect(batchMilestoneColor('ready')).toBe('text-yellow-500')
  })

  it('fall back to a star, amber and "Milestone" for an unknown or missing kind', () => {
    for (const kind of [null, 'something_else']) {
      expect(batchMilestoneIcon(kind)).toBe('mdi:star')
      expect(batchMilestoneColor(kind)).toBe('text-amber-500')
      expect(batchMilestoneLabel(kind)).toBe('Milestone')
    }
  })
})

describe('batchTaskOffsetDate', () => {
  it('counts whole calendar days from the brew day, across months and years', () => {
    expect(batchTaskOffsetDate('2026-12-20', 0)).toBe('2026-12-20')
    expect(batchTaskOffsetDate('2026-12-20', -1)).toBe('2026-12-19')
    expect(batchTaskOffsetDate('2026-12-20', 16)).toBe('2027-01-05')
    expect(batchTaskOffsetDate('2026-03-01', -1)).toBe('2026-02-28')
  })

  it('is empty when the batch has no brew date', () => {
    expect(batchTaskOffsetDate(null, 3)).toBe('')
    expect(batchTaskOffsetDate(undefined, 3)).toBe('')
    expect(batchTaskOffsetDate('', 3)).toBe('')
  })
})

describe('batchSeedTaskBodies', () => {
  it('is one body per default task, dated from the brew day and ordered after the existing tasks', () => {
    const bodies = batchSeedTaskBodies('2026-12-20', 4, [{ use: 'Dry Hop', time: 9 }])
    expect(bodies).toHaveLength(BATCH_SEED_TASKS.length)
    expect(bodies).toHaveLength(11)
    expect(bodies[0]).toEqual({
      title: 'Preparation Day',
      is_milestone: false,
      milestone_type: null,
      scheduled_date: '2026-12-19',
      duration_days: 1,
      sort_order: 4,
    })
    expect(bodies[3]).toEqual({
      title: 'Brew Day',
      is_milestone: true,
      milestone_type: 'brew_day',
      scheduled_date: '2026-12-20',
      duration_days: 1,
      sort_order: 7,
    })
    expect(bodies[10]).toEqual({
      title: 'Ready to Drink',
      is_milestone: true,
      milestone_type: 'ready',
      scheduled_date: '2027-01-19',
      duration_days: null,
      sort_order: 14,
    })
    // The order of the keys is the order the request has always been sent in.
    expect(Object.keys(bodies[0])).toEqual([
      'title', 'is_milestone', 'milestone_type', 'scheduled_date', 'duration_days', 'sort_order',
    ])
  })

  it('leaves the dates null when the batch has no brew date', () => {
    const bodies = batchSeedTaskBodies(null, 0)
    expect(bodies.every((b) => b.scheduled_date === null)).toBe(true)
    expect(bodies.map((b) => b.sort_order)).toEqual([0, 1, 2, 3, 4, 5, 6, 7, 8, 9])
  })

  it('leaves Dry Hop out when no hop addition is a dry hop', () => {
    for (const hops of [undefined, null, [], [{ use: 'Boil', time: 60 }, { use: 'Aroma', time: 0 }]]) {
      const titles = batchSeedTaskBodies('2026-12-20', 0, hops).map((b) => b.title)
      expect(titles).not.toContain('Dry Hop')
      expect(titles).toHaveLength(10)
    }
  })

  it('dates Dry Hop so the longest addition comes out at the cold crash', () => {
    const dryHop = (hops: Array<{ use?: string; time?: number | string | null }>) =>
      batchSeedTaskBodies('2026-12-20', 0, hops).find((b) => b.milestone_type === 'dry_hop')
    // 5 days in, cold crash on day 14: in on day 9 (29 Dec).
    expect(dryHop([{ use: 'Dry Hop', time: 5 }])?.scheduled_date).toBe('2026-12-29')
    // The longest of two additions decides; the spelling of the use does not.
    expect(dryHop([{ use: 'dry hop', time: 3 }, { use: 'Dry-hop', time: '7' }])?.scheduled_date).toBe('2026-12-27')
    // No time given: the old day 5.
    expect(dryHop([{ use: 'Dry Hop', time: null }])?.scheduled_date).toBe('2026-12-25')
  })
})

describe('batchDryHopOffset', () => {
  it('is null without a dry hop, and never earlier than day 2', () => {
    expect(batchDryHopOffset([{ use: 'Boil', time: 60 }])).toBeNull()
    expect(batchDryHopOffset([{ use: 'Dry Hop', time: 4 }])).toBe(10)
    expect(batchDryHopOffset([{ use: 'Dry Hop', time: 30 }])).toBe(2)
    expect(batchDryHopOffset([{ use: 'Dry Hop', time: 0 }])).toBe(5)
  })
})

describe('the task list', () => {
  const tasks = [
    task(1, { completed_at: '2026-12-10T08:00:00Z' }),
    task(2),
    task(3, { parent_id: 1, completed_at: '2026-12-10T09:00:00Z' }),
    task(4, { parent_id: 1 }),
    task(5, { parent_id: 2 }),
  ]

  it('separates top-level tasks from sub-tasks', () => {
    expect(batchTopLevelTasks(tasks).map((t) => t.id)).toEqual([1, 2])
    expect(batchSubtasksOf(tasks, 1).map((t) => t.id)).toEqual([3, 4])
    expect(batchSubtasksOf(tasks, 2).map((t) => t.id)).toEqual([5])
    expect(batchSubtasksOf(tasks, 9)).toEqual([])
  })

  it('counts only top-level tasks as done', () => {
    expect(batchCompletedTaskCount(tasks)).toBe(1)
    expect(batchCompletedTaskCount([])).toBe(0)
  })

  it('puts a saved task in the place of the one with its id', () => {
    const list = [task(1), task(2), task(3)]
    const saved = task(2, { title: 'Renamed' })
    replaceBatchTask(list, 2, saved)
    expect(list.map((t) => t.title)).toEqual(['Task 1', 'Renamed', 'Task 3'])
    expect(list[1]).toBe(saved)
  })

  it('leaves the list alone when the task is not in it', () => {
    const list = [task(1)]
    replaceBatchTask(list, 9, task(9))
    expect(list.map((t) => t.id)).toEqual([1])
  })
})

describe('batchTaskDayLabel', () => {
  it('prints the day and the short month', () => {
    expect(batchTaskDayLabel('2026-12-14')).toBe('14 Dec')
    expect(batchTaskDayLabel('2027-01-05')).toBe('5 Jan')
  })
})
