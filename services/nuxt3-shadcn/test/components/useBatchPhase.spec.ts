/**
 * The one definition of a phase start and "days in phase" (#368).
 *
 * There were four copies of this in the app and no two agreed. What these
 * tests hold down is the three decisions in `composables/useBatchPhase.ts`:
 *
 *  1. **The column first, the history second, and nothing third.** A phase
 *     with no column and no history row shows nothing -- not 0, not today, not
 *     `brew_date + 30`. That is why this task adds no `completed_date` column:
 *     there is no `-> complete` or `-> archived` row anywhere in live's
 *     `batch_workflow_history`, so such a column would be NULL on all 30
 *     finished batches with nothing honest to backfill it from.
 *  2. **Day 1 is the day it went in**, which is how a brewer counts and how
 *     the conditioning card already counted. The nav's old counter was
 *     `Math.ceil` of an absolute difference, so it disagreed by one wherever
 *     both appeared.
 *  3. **A future start date is null**, not a confident positive number. The
 *     `Math.abs` made a correction in progress look like a beer that had been
 *     conditioning for three days when the date said it starts on Friday.
 */
import { afterEach, beforeEach, describe, it, expect } from 'vitest'
import {
  PHASE_ORDER,
  daysInCurrentPhase,
  daysSince,
  phaseOfStatus,
  phaseStartDate,
} from '@/composables/useBatchPhase'
import type { WorkflowHistoryEntry } from '@/composables/useBatches'
import { atBrewerTime, localDay, restoreClock } from '../utils/brewerClock'

/**
 * `n` days ago as a `YYYY-MM-DD`, in local time like the component.
 *
 * The local day itself (#604): this was local noon read back as a UTC day,
 * which is the day before in a zone more than 12 hours ahead of UTC.
 */
const daysAgo = (n: number): string => localDay(-n)

const historyRow = (
  to: string,
  changed: string,
  from: string | null = null
): WorkflowHistoryEntry =>
  ({
    id: `${to}-${changed}`,
    batch_id: '11',
    from_status: from,
    to_status: to,
    changed_at: changed,
  }) as WorkflowHistoryEntry

describe('phaseStartDate', () => {
  it('reads the phase column where the phase has one', () => {
    const batch = {
      status: 'conditioning' as const,
      brew_date: '2026-09-01T12:00:00',
      conditioning_start_date: '2026-10-10',
      packaging_date: '2026-10-24',
      created_at: '2026-08-20T09:30:00',
    }

    expect(phaseStartDate(batch as any, 'brewing')).toBe('2026-09-01')
    expect(phaseStartDate(batch as any, 'conditioning')).toBe('2026-10-10')
  })

  it('starts conditioning on the packaging date when it has no date of its own', () => {
    // Kegging or bottling is the step into conditioning (2.3.0).
    const batch = { status: 'conditioning' as const, packaging_date: '2026-10-24' }
    expect(phaseStartDate(batch as any, 'conditioning')).toBe('2026-10-24')
  })

  it('has five phases, without packaging', () => {
    expect(PHASE_ORDER).toEqual(['planning', 'brewing', 'fermenting', 'conditioning', 'complete'])
  })

  it('shows a legacy packaging batch as conditioning', () => {
    expect(phaseOfStatus('packaging')).toBe('conditioning')
    expect(phaseOfStatus('fermenting')).toBe('fermenting')
    expect(phaseOfStatus(null)).toBeNull()
    const batch = { status: 'packaging' as const, packaging_date: localDay(-2) }
    expect(daysInCurrentPhase(batch as any)).toBe(3)
  })

  it('falls back to the workflow history where no column dates the phase', () => {
    // `fermenting` and `complete` are the two the old map claimed columns for.
    // Neither column has ever existed, so both pips had silently shown nothing
    // since the day that map was written.
    const batch = { status: 'complete' as const, created_at: '2026-08-20' }
    const history = [
      historyRow('fermenting', '2026-09-05T18:00:00', 'brewing'),
      historyRow('complete', '2026-10-20T08:15:00', 'packaging'),
    ]

    expect(phaseStartDate(batch as any, 'fermenting', history)).toBe('2026-09-05')
    expect(phaseStartDate(batch as any, 'complete', history)).toBe('2026-10-20')
  })

  it('prefers the column over the history when both exist', () => {
    // The column is a fact the brewer entered about the beer; the history row
    // is when the status was last changed. A batch moved back to conditioning
    // to re-record a packaging run keeps the date it really went in.
    const batch = {
      status: 'conditioning' as const,
      conditioning_start_date: '2026-10-10',
    }
    const history = [historyRow('conditioning', '2026-10-18T10:00:00')]

    expect(phaseStartDate(batch as any, 'conditioning', history)).toBe(
      '2026-10-10'
    )
  })

  it('takes the latest transition into a phase, not the first', () => {
    // `batch_workflow_history` is append-only, so a batch that went into
    // fermenting twice has two rows and the current stint is the later one.
    const batch = { status: 'fermenting' as const }
    const history = [
      historyRow('fermenting', '2026-09-05T18:00:00'),
      historyRow('brewing', '2026-09-20T09:00:00'),
      historyRow('fermenting', '2026-09-21T11:00:00'),
    ]

    expect(phaseStartDate(batch as any, 'fermenting', history)).toBe(
      '2026-09-21'
    )
  })

  it('dates planning from created_at when there is no history row', () => {
    // A batch's creation *is* when its planning began, and that is a column
    // rather than an inference. The bug there was counting hours off it
    // through `Math.ceil`, not the source.
    const batch = { status: 'planning' as const, created_at: '2026-08-20T09:30:00' }

    expect(phaseStartDate(batch as any, 'planning')).toBe('2026-08-20')
  })

  it('prefers planning\'s own history row over created_at', () => {
    const batch = { status: 'planning' as const, created_at: '2026-08-20T09:30:00' }
    const history = [historyRow('planning', '2026-09-30T14:00:00', 'brewing')]

    expect(phaseStartDate(batch as any, 'planning', history)).toBe('2026-09-30')
  })

  it('returns null for a phase with neither a column nor a history row', () => {
    // Live's state for every one of its 30 finished batches: no `-> complete`
    // or `-> archived` row exists anywhere in the table.
    const batch = { status: 'archived' as const, created_at: '2021-05-01' }

    expect(phaseStartDate(batch as any, 'complete')).toBeNull()
    expect(phaseStartDate(batch as any, 'archived')).toBeNull()
    expect(phaseStartDate(batch as any, 'fermenting')).toBeNull()
    // And it does not reach for `created_at` outside planning, which would be
    // a fabrication dressed up as a date.
    expect(phaseStartDate(batch as any, 'complete', [])).toBeNull()
  })

  it('returns null for no batch at all', () => {
    expect(phaseStartDate(null, 'complete')).toBeNull()
    expect(phaseStartDate(undefined, 'planning')).toBeNull()
  })

  it('takes a date-shaped string as written rather than re-parsing it', () => {
    // These are a brewer's own calendar days, not instants. Parsing
    // `2021-12-27T00:00:00` recorded in Oslo and formatting it back would show
    // the 26th to a reader in London.
    const batch = { status: 'conditioning' as const, packaging_date: '2021-12-27' }
    expect(phaseStartDate(batch as any, 'conditioning')).toBe('2021-12-27')
  })
})

describe('daysSince', () => {
  it('counts the start day as day 1', () => {
    expect(daysSince(daysAgo(0))).toBe(1)
    expect(daysSince(daysAgo(1))).toBe(2)
    expect(daysSince(daysAgo(13))).toBe(14)
  })

  it('is null for a start date in the future', () => {
    // Not a positive number. The old `Math.abs` turned a correction in
    // progress into "3 days in phase" when the date said it starts on Friday.
    expect(daysSince(localDay(3))).toBeNull()
    // Tomorrow is the future too, however close UTC's day is to it.
    expect(daysSince(localDay(1))).toBeNull()
  })

  it('is null for nothing, and for something unreadable', () => {
    expect(daysSince(null)).toBeNull()
    expect(daysSince(undefined)).toBeNull()
    expect(daysSince('')).toBeNull()
    expect(daysSince('not a date')).toBeNull()
  })

  describe('just after midnight, while UTC is still on the day before', () => {
    beforeEach(() => atBrewerTime())
    afterEach(restoreClock)

    it('counts on the local calendar', () => {
      // 00:30 on the 12th in Central Europe; 23:30 on the 11th in UTC (#604).
      expect(daysSince('2026-12-12')).toBe(1)
      expect(daysSince('2026-12-11')).toBe(2)
      expect(daysSince('2026-12-13')).toBeNull()
    })
  })
})

describe('daysInCurrentPhase', () => {
  it('uses the batch status, not a phase being viewed', () => {
    const batch = {
      status: 'conditioning' as const,
      brew_date: daysAgo(40),
      conditioning_start_date: daysAgo(6),
    }

    // 7, from the conditioning column -- not 41 from the brew date, which is
    // what `BatchCard` used to print for every batch regardless of its phase.
    expect(daysInCurrentPhase(batch as any)).toBe(7)
  })

  it('is null on a finished batch with no history', () => {
    const batch = { status: 'archived' as const, brew_date: '2021-05-01' }
    expect(daysInCurrentPhase(batch as any)).toBeNull()
  })

  it('answers from the history on a phase with no column', () => {
    const batch = { status: 'fermenting' as const }
    const history = [historyRow('fermenting', `${daysAgo(9)}T18:00:00`)]
    expect(daysInCurrentPhase(batch as any, history)).toBe(10)
  })

  it('is null for a batch with no status', () => {
    expect(daysInCurrentPhase({} as any)).toBeNull()
    expect(daysInCurrentPhase(null)).toBeNull()
  })
})
