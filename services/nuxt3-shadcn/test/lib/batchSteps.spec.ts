/**
 * What the pages read off a batch's step records (lib/batchSteps.ts): the
 * record of a step, how long its wait still runs, the countdown's text and
 * the calendar day a wait ends on.
 */
import { describe, expect, it } from 'vitest'

import {
  formatCountdown,
  formatStepMoment,
  parseWaitHours,
  stepRecord,
  waitEndsOn,
  waitRemainingMs,
  type BatchStepRecord,
} from '@/lib/batchSteps'

const record = (over: Partial<BatchStepRecord>): BatchStepRecord => ({
  id: 1,
  batch_id: 4,
  step_key: 'treat_must',
  done_at: '2026-12-21T18:00:00Z',
  wait_hours: 24,
  wait_until: '2026-12-22T18:00:00Z',
  volume_before_l: null,
  gravity_before: null,
  gravity_after: null,
  notes: null,
  task_id: null,
  ...over,
})

describe('stepRecord', () => {
  it('finds a step by its key, and nothing for one not recorded', () => {
    const steps = [record({ id: 1, step_key: 'prepare_must' }), record({ id: 2 })]
    expect(stepRecord(steps, 'treat_must')?.id).toBe(2)
    expect(stepRecord(steps, 'pitch')).toBeNull()
    expect(stepRecord(null, 'pitch')).toBeNull()
    expect(stepRecord(undefined, 'pitch')).toBeNull()
  })

  it('takes the latest when a key is there twice', () => {
    const steps = [record({ id: 1 }), record({ id: 9 })]
    expect(stepRecord(steps, 'treat_must')?.id).toBe(9)
  })
})

describe('waitRemainingMs', () => {
  const at = (iso: string) => new Date(iso).getTime()

  it('counts down to the end of the wait', () => {
    expect(waitRemainingMs(record({}), at('2026-12-21T18:00:00Z'))).toBe(24 * 3_600_000)
    expect(waitRemainingMs(record({}), at('2026-12-22T17:59:00Z'))).toBe(60_000)
  })

  it('is 0 once the wait is over, never negative', () => {
    expect(waitRemainingMs(record({}), at('2026-12-22T18:00:00Z'))).toBe(0)
    expect(waitRemainingMs(record({}), at('2026-12-25T00:00:00Z'))).toBe(0)
  })

  it('is 0 for a step with no wait, no record or an unreadable time', () => {
    expect(waitRemainingMs(record({ wait_hours: null, wait_until: null }), 0)).toBe(0)
    expect(waitRemainingMs(null, 0)).toBe(0)
    expect(waitRemainingMs(record({ wait_until: 'soon' }), 0)).toBe(0)
  })
})

describe('formatCountdown', () => {
  it.each([
    [24 * 3_600_000, '24 h 00 min'],
    [23 * 3_600_000 + 12 * 60_000, '23 h 12 min'],
    [3_600_000, '1 h 00 min'],
    [59 * 60_000 + 59_000, '59 min 59 s'],
    [12 * 60_000 + 5_000, '12 min 05 s'],
    [1_000, '0 min 01 s'],
    // A started second is shown whole: the last one reads "01 s", not "00 s".
    [400, '0 min 01 s'],
  ])('%d ms is %s', (ms, text) => {
    expect(formatCountdown(ms)).toBe(text)
  })

  it('says nothing once nothing is left', () => {
    expect(formatCountdown(0)).toBeNull()
    expect(formatCountdown(-5)).toBeNull()
    expect(formatCountdown(Number.NaN)).toBeNull()
  })
})

describe('waitEndsOn', () => {
  it("is the brewer's own calendar day the wait ends on", () => {
    // Specs run in UTC (TZ=UTC), so the local day is the UTC day.
    expect(waitEndsOn('2026-12-21T18:00:00Z', 24)).toBe('2026-12-22')
    expect(waitEndsOn('2026-12-21T18:00:00Z', 5)).toBe('2026-12-21')
    expect(waitEndsOn('2026-12-21T18:00:00Z', 6)).toBe('2026-12-22')
    expect(waitEndsOn(new Date('2026-12-31T12:00:00Z'), 48)).toBe('2027-01-02')
  })

  it('is nothing without a wait', () => {
    expect(waitEndsOn('2026-12-21T18:00:00Z', 0)).toBeNull()
    expect(waitEndsOn('2026-12-21T18:00:00Z', null)).toBeNull()
    expect(waitEndsOn('not a time', 24)).toBeNull()
  })
})

describe('formatStepMoment', () => {
  it('prints the day and the time of day', () => {
    expect(formatStepMoment('2026-12-22T18:30:00Z', 'UTC')).toBe('Tue 22 Dec, 18:30')
    expect(formatStepMoment('2026-12-22T18:30:00Z', 'Europe/Bratislava')).toBe('Tue 22 Dec, 19:30')
  })

  it('is nothing for no time or an unreadable one', () => {
    expect(formatStepMoment(null)).toBeNull()
    expect(formatStepMoment('')).toBeNull()
    expect(formatStepMoment('later')).toBeNull()
  })
})

describe('parseWaitHours', () => {
  it.each([
    ['24', 24],
    [' 12.5 ', 12.5],
    ['12,5', 12.5],
    ['0', 0],
    [720, 720],
  ])('%j is %j hours', (raw, hours) => {
    expect(parseWaitHours(raw)).toBe(hours)
  })

  it.each([[''], ['a day'], ['-1'], ['721'], [null], [undefined]])('%j is not a wait', (raw) => {
    expect(parseWaitHours(raw)).toBeNull()
  })
})
