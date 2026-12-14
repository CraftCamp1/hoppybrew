import { afterAll, describe, expect, it } from 'vitest'

import { calendarDay } from '@/composables/calendarDay'
import { toLocalDateInput } from '@/composables/batchInfoForm'
import { phaseStartDate } from '@/composables/useBatchPhase'

// Since #318 every API timestamp carries an offset. Pinned to Berlin, where
// the UTC day and the local day differ for the first hour (two in summer)
// after local midnight -- which is exactly where the old prefix-slicing went
// wrong. Node re-reads TZ when it changes.
const ORIGINAL_TZ = process.env.TZ
process.env.TZ = 'Europe/Berlin'

afterAll(() => {
  if (ORIGINAL_TZ === undefined) delete process.env.TZ
  else process.env.TZ = ORIGINAL_TZ
})

describe('calendarDay', () => {
  it('runs in Berlin', () => {
    expect(new Date('2026-12-06T23:30:00Z').getDate()).toBe(7)
  })

  it('reads an instant on the local calendar, not the UTC one', () => {
    // 23:30 UTC on the 6th is 00:30 on the 7th in winter.
    expect(calendarDay('2026-12-06T23:30:00Z')).toBe('2026-12-07')
    expect(calendarDay('2026-12-06T23:30:00+00:00')).toBe('2026-12-07')
    expect(calendarDay('2026-12-06T23:30:00.123456Z')).toBe('2026-12-07')
    // A morning stays on its day.
    expect(calendarDay('2026-12-07T09:38:04.806318Z')).toBe('2026-12-07')
  })

  it("puts the Brewfather import's local midnight back on the brew day", () => {
    // Stored as 22:00Z (summer) / 23:00Z (winter) on the day before.
    expect(calendarDay('2025-07-14T22:00:00Z')).toBe('2025-07-15')
    expect(calendarDay('2025-01-14T23:00:00Z')).toBe('2025-01-15')
  })

  it('keeps a day-only value stored as midnight UTC on its day', () => {
    expect(calendarDay('2026-12-06T00:00:00Z')).toBe('2026-12-06')
    expect(calendarDay('2026-12-06T00:00:00+00:00')).toBe('2026-12-06')
    expect(calendarDay('2026-12-06T00:00:00.000Z')).toBe('2026-12-06')
  })

  it('takes a bare date and a naive datetime as written', () => {
    expect(calendarDay('2026-12-06')).toBe('2026-12-06')
    expect(calendarDay('2026-12-06T23:59:00')).toBe('2026-12-06')
  })

  it('reads another offset as the instant it names', () => {
    expect(calendarDay('2026-12-06T20:00:00-05:00')).toBe('2026-12-07')
  })

  it('formats a Date on the local calendar', () => {
    expect(calendarDay(new Date(2026, 11, 6, 0, 30))).toBe('2026-12-06')
  })

  it('is null for nothing and for rubbish', () => {
    expect(calendarDay(null)).toBeNull()
    expect(calendarDay(undefined)).toBeNull()
    expect(calendarDay('')).toBeNull()
    expect(calendarDay('not a date')).toBeNull()
    expect(calendarDay(new Date('nope'))).toBeNull()
  })
})

describe('the brew-date form and the phase start use the same rule', () => {
  it('toLocalDateInput', () => {
    expect(toLocalDateInput('2025-07-14T22:00:00Z')).toBe('2025-07-15')
    expect(toLocalDateInput('2026-12-06T00:00:00Z')).toBe('2026-12-06')
  })

  it('phaseStartDate reads a late-evening status change on the local day', () => {
    const batch = { status: 'archived' as const }
    const history = [
      { id: 1, batch_id: 1, from_status: 'packaging', to_status: 'archived', changed_at: '2026-12-07T23:13:32.347282Z' },
    ]
    expect(phaseStartDate(batch as any, 'archived' as any, history as any)).toBe('2026-12-08')
  })
})
