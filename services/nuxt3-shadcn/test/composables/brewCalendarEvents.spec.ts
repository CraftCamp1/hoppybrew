/**
 * The calendar's date sources, GitHub #400.
 *
 * `pages/calendar.vue` built its "Package / Keg" and "Ready to Drink" events
 * from `brew_date + 16` and `brew_date + 30` whenever a batch had no milestone
 * task -- which was 32 of the 34 batches on live, including 28 archived ones
 * brewed in 2021-2023. Both dates were presented as fact with no source, and
 * the real bottling dates were sitting unread in `brewfather_data` the whole
 * time.
 *
 * What these tests hold in place is the rule, in both directions: a recorded
 * date wins, a milestone task is the fallback, and for those two steps there
 * is no third fallback. The brew-day / dry-hop / cold-crash offsets have to
 * keep working, because for a batch in planning those dates are the plan.
 */
import { describe, it, expect } from 'vitest'
import {
  BATCH_DATE_FIELDS,
  BREW_STEPS,
  buildBatchEvents,
} from '@/composables/useBrewCalendarEvents'
import type { BatchTask } from '@/composables/useBatches'

const task = (over: Partial<BatchTask>): BatchTask =>
  ({
    id: 1,
    batch_id: 1,
    parent_id: null,
    title: 'Keg day',
    is_milestone: true,
    milestone_type: 'keg_day',
    scheduled_date: null,
    duration_days: null,
    completed_at: null,
    notes: null,
    sort_order: 0,
    ...over,
  }) as BatchTask

const typesFor = (events: ReturnType<typeof buildBatchEvents>) =>
  events.map((e) => e.type)

const dateOf = (
  events: ReturnType<typeof buildBatchEvents>,
  type: string
) => events.find((e) => e.type === type)?.date

describe('buildBatchEvents (GitHub #400)', () => {
  it('shows no package or ready event when neither date is recorded', () => {
    // An archived 2021 import with no packaging columns and no milestones:
    // exactly the 28 rows the calendar used to invent two dates each for.
    const events = buildBatchEvents(
      [{ id: 1, batch_name: 'Old Ale', brew_date: '2021-12-10' }],
      {}
    )

    expect(typesFor(events)).toEqual(['brew-day', 'dry-hop', 'cold-crash'])
    expect(dateOf(events, 'package')).toBeUndefined()
    expect(dateOf(events, 'ready')).toBeUndefined()
  })

  it('keeps the brew-date offsets for brew day, dry hop and cold crash', () => {
    // These three are a plan, shown as a plan, for a batch still in planning.
    const events = buildBatchEvents(
      [{ id: 1, batch_name: 'Planned IPA', brew_date: '2026-10-01' }],
      {}
    )

    expect(dateOf(events, 'brew-day')).toBe('2026-10-01')
    expect(dateOf(events, 'dry-hop')).toBe('2026-10-06')
    expect(dateOf(events, 'cold-crash')).toBe('2026-10-15')
  })

  it('reads the recorded packaging and ready dates off the batch', () => {
    const events = buildBatchEvents(
      [
        {
          id: 4,
          batch_name: 'Christmas Ale',
          brew_date: '2021-12-10',
          packaging_date: '2021-12-27',
          ready_to_drink_date: '2022-01-10',
        },
      ],
      {}
    )

    expect(dateOf(events, 'package')).toBe('2021-12-27')
    expect(dateOf(events, 'ready')).toBe('2022-01-10')
    // Not brew_date + 16 (2021-12-26) and not brew_date + 30 (2022-01-09).
    expect(dateOf(events, 'package')).not.toBe('2021-12-26')
    expect(dateOf(events, 'ready')).not.toBe('2022-01-09')
  })

  it('prefers the recorded column over the milestone task', () => {
    // The packaging endpoint writes the column and upserts the task to match,
    // so if the two ever disagree the column is the one that was saved.
    const events = buildBatchEvents(
      [
        {
          id: 5,
          batch_name: 'Stout',
          brew_date: '2026-09-01',
          packaging_date: '2026-09-20',
        },
      ],
      {
        '5': [
          task({ id: 9, milestone_type: 'keg_day', scheduled_date: '2026-09-14' }),
        ],
      }
    )

    expect(dateOf(events, 'package')).toBe('2026-09-20')
  })

  // ── planned_packaging_date ──────────────────────────────────────────────
  //
  // The conditioning card records when the brewer *expects* to package, and
  // the calendar shows it until he actually does. Three rules, in order:
  // a real packaging date wins, then the plan, then the milestone task.

  it('shows the planned packaging date on a batch not yet packaged', () => {
    const events = buildBatchEvents(
      [
        {
          id: 20,
          batch_name: 'Helles',
          brew_date: '2026-10-01',
          planned_packaging_date: '2026-10-24',
        },
      ],
      {}
    )

    expect(dateOf(events, 'package')).toBe('2026-10-24')
    // Still no "Ready to Drink": conditioning records no ready date, and
    // inventing one is what #400 was about.
    expect(dateOf(events, 'ready')).toBeUndefined()
  })

  it('lets the real packaging date beat the plan', () => {
    // A batch kegged four days late keeps its plan on record -- that is worth
    // knowing -- but the calendar has to show the day it happened.
    const events = buildBatchEvents(
      [
        {
          id: 21,
          batch_name: 'Porter',
          brew_date: '2026-09-01',
          planned_packaging_date: '2026-09-20',
          packaging_date: '2026-09-24',
        },
      ],
      {}
    )

    expect(dateOf(events, 'package')).toBe('2026-09-24')
  })

  it('prefers the planned date over the milestone task', () => {
    // The column is authoritative and the write path upserts the task to
    // match, so when the two disagree the column is the one that was saved.
    const events = buildBatchEvents(
      [
        {
          id: 22,
          batch_name: 'Bitter',
          brew_date: '2026-09-01',
          planned_packaging_date: '2026-09-22',
        },
      ],
      {
        '22': [
          task({ id: 31, milestone_type: 'keg_day', scheduled_date: '2026-09-17' }),
        ],
      }
    )

    expect(dateOf(events, 'package')).toBe('2026-09-22')
  })

  it('falls back to the milestone task when no column is recorded', () => {
    const events = buildBatchEvents(
      [{ id: 6, batch_name: 'Saison', brew_date: '2026-09-01' }],
      {
        '6': [
          task({ id: 11, milestone_type: 'keg_day', scheduled_date: '2026-09-18' }),
          task({
            id: 12,
            title: 'Ready',
            milestone_type: 'ready',
            scheduled_date: '2026-10-02',
          }),
        ],
      }
    )

    expect(dateOf(events, 'package')).toBe('2026-09-18')
    expect(dateOf(events, 'ready')).toBe('2026-10-02')
  })

  it('drops the step but keeps the task when a milestone has no date', () => {
    // A `keg_day` milestone with no scheduled date is not a packaging date,
    // and must not become one -- nor silently vanish if it ever gets one.
    const events = buildBatchEvents(
      [{ id: 7, batch_name: 'Mild', brew_date: '2026-09-01' }],
      { '7': [task({ id: 13, milestone_type: 'keg_day', scheduled_date: null })] }
    )

    expect(dateOf(events, 'package')).toBeUndefined()
    expect(typesFor(events)).not.toContain('task')
  })

  it('still shows a packaging date on a batch with no brew date', () => {
    // The batch loop used to skip these outright, which after #400 would have
    // thrown away the one real date such a row has.
    const events = buildBatchEvents(
      [{ id: 8, batch_name: 'No Brew Date', packaging_date: '2026-10-05' }],
      {}
    )

    expect(dateOf(events, 'package')).toBe('2026-10-05')
    // And no offsets are invented from a brew date that does not exist.
    expect(dateOf(events, 'brew-day')).toBeUndefined()
    expect(dateOf(events, 'dry-hop')).toBeUndefined()
  })

  it('marks a completed milestone as done', () => {
    const events = buildBatchEvents(
      [
        {
          id: 9,
          batch_name: 'Kegged',
          brew_date: '2026-09-01',
          packaging_date: '2026-09-20',
        },
      ],
      {
        '9': [
          task({
            id: 14,
            milestone_type: 'keg_day',
            scheduled_date: '2026-09-20',
            completed_at: '2026-09-20T10:00:00',
          }),
        ],
      }
    )

    const packageEvent = events.find((e) => e.type === 'package')!
    expect(packageEvent.subtitle).toBe('✓ Package / Keg')
    expect(packageEvent.bgClass).toBe('bg-green-600')
  })

  it('declares no brew-date fallback for package and ready', () => {
    // The guard on the fix itself: giving either of these two an offset again
    // brings the invented dates straight back.
    const byType = Object.fromEntries(BREW_STEPS.map((s) => [s.type, s.days]))

    expect(byType.package).toBeNull()
    expect(byType.ready).toBeNull()
    expect(byType['brew-day']).toBe(0)
    expect(byType['dry-hop']).toBe(5)
    expect(byType['cold-crash']).toBe(14)
  })

  it('declares the package columns in precedence order', () => {
    // The guard on the planned-date rule: swapping these two would make a batch
    // that was kegged late show the day it was meant to be kegged instead.
    expect(BATCH_DATE_FIELDS.package).toEqual([
      'packaging_date',
      'planned_packaging_date',
    ])
    expect(BATCH_DATE_FIELDS.ready).toEqual(['ready_to_drink_date'])
  })

  /**
   * The live shape, counted.
   *
   * 33 of 34 batches on live carry a backfilled `packaging_date` and none
   * carries a `ready_to_drink_date`; two have milestone tasks. Before the fix
   * the calendar showed a package and a ready event for every batch with a
   * brew date; after it, a package event for every recorded date and a ready
   * event only where one exists.
   */
  it('counts out the live shape: every package date real, no invented ready', () => {
    const batches = Array.from({ length: 34 }, (_, i) => ({
      id: i + 1,
      batch_name: `Batch ${i + 1}`,
      brew_date: '2026-09-01',
      // Batch 34 is the one still fermenting: no packaging record.
      packaging_date: i < 33 ? '2026-09-20' : undefined,
    }))

    const events = buildBatchEvents(batches, {})
    const packageEvents = events.filter((e) => e.type === 'package')
    const readyEvents = events.filter((e) => e.type === 'ready')

    expect(packageEvents).toHaveLength(33)
    expect(readyEvents).toHaveLength(0)
    // Every package event traces back to a stored date.
    expect(packageEvents.every((e) => e.date === '2026-09-20')).toBe(true)
  })
})
