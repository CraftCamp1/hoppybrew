/**
 * One date format across the app, in the browser's locale (2.1.1).
 *
 * Every case names its locale and, for an instant, its zone, so the
 * results are the same on any machine. The suite runs under TZ=UTC; the
 * zone cases below pin the zone through `timeZone` instead.
 */
import { describe, expect, it } from 'vitest'
import {
  formatDate,
  formatDateTime,
  formatShortDate,
  formatShortDateTime,
  formatTime,
  isDayOnly,
  setDefaultDateLocale,
} from '@/lib/dates'
import { useFormatters } from '@/composables/useHelpers'

const GB = { locale: 'en-GB' }
const US = { locale: 'en-US' }
const DE = { locale: 'de-DE' }

describe('formatDate', () => {
  it('writes the month as a word, in the locale’s order', () => {
    expect(formatDate('2026-12-15T09:04:00Z', GB)).toBe('15 Dec 2026')
    expect(formatDate('2026-12-15T09:04:00Z', US)).toBe('Dec 15, 2026')
    expect(formatDate('2026-12-15T09:04:00Z', DE)).toBe('15. Dez. 2026')
  })

  it('shows a day-only value as the day written, in any zone', () => {
    for (const timeZone of ['UTC', 'America/Los_Angeles', 'Pacific/Auckland']) {
      expect(formatDate('2026-11-21', { ...GB, timeZone })).toBe('21 Nov 2026')
      expect(formatDate('2026-11-21T00:00:00Z', { ...GB, timeZone })).toBe('21 Nov 2026')
    }
  })

  it('shows an instant on the reader’s day', () => {
    // 23:30 UTC on the 11th is the 12th in Berlin.
    expect(formatDate('2026-12-11T23:30:00Z', { ...GB, timeZone: 'UTC' })).toBe('11 Dec 2026')
    expect(formatDate('2026-12-11T23:30:00Z', { ...GB, timeZone: 'Europe/Berlin' })).toBe('12 Dec 2026')
  })

  it('takes a Date and a number too', () => {
    const at = new Date('2026-12-15T12:00:00Z')
    expect(formatDate(at, { ...GB, timeZone: 'UTC' })).toBe('15 Dec 2026')
    expect(formatDate(at.getTime(), { ...GB, timeZone: 'UTC' })).toBe('15 Dec 2026')
  })

  it('shows a dash, or the caller’s word, for nothing', () => {
    expect(formatDate(null)).toBe('–')
    expect(formatDate(undefined)).toBe('–')
    expect(formatDate('')).toBe('–')
    expect(formatDate('not a date')).toBe('–')
    expect(formatDate(null, { empty: 'Never' })).toBe('Never')
  })

  it('uses the browser’s locale when none is named', () => {
    // The specs pin it to en-GB (setupTests); unpinned it is Intl's default.
    expect(formatDate('2026-12-15')).toBe('15 Dec 2026')
    setDefaultDateLocale(undefined)
    try {
      const browser = new Intl.DateTimeFormat().resolvedOptions().locale
      expect(formatDate('2026-12-15')).toBe(formatDate('2026-12-15', { locale: browser }))
      expect(formatTime('2026-12-15T09:04:00Z')).toBe(formatTime('2026-12-15T09:04:00Z', { locale: browser }))
    } finally {
      setDefaultDateLocale('en-GB')
    }
  })
})

describe('formatTime and formatDateTime', () => {
  const at = '2026-12-15T09:04:00Z'

  it('writes the clock the locale’s way', () => {
    expect(formatTime(at, { ...GB, timeZone: 'UTC' })).toBe('09:04')
    expect(formatTime(at, { ...US, timeZone: 'UTC' })).toBe('09:04 AM')
    expect(formatTime(at, { ...GB, timeZone: 'Europe/Prague' })).toBe('10:04')
  })

  it('puts the day before the time', () => {
    expect(formatDateTime(at, { ...GB, timeZone: 'UTC' })).toBe('15 Dec 2026, 09:04')
    expect(formatDateTime(at, { ...US, timeZone: 'UTC' })).toBe('Dec 15, 2026, 09:04 AM')
  })

  it('has a short form for a tight space', () => {
    expect(formatShortDate('2026-12-15', GB)).toBe('15 Dec')
    expect(formatShortDate('2026-12-15', US)).toBe('Dec 15')
    expect(formatShortDateTime(at, { ...GB, timeZone: 'UTC' })).toBe('15 Dec, 09:04')
  })

  it('shows a dash for nothing', () => {
    expect(formatTime(undefined)).toBe('–')
    expect(formatDateTime('garbage')).toBe('–')
  })
})

describe('isDayOnly', () => {
  it('knows a day from an instant', () => {
    expect(isDayOnly('2026-12-15')).toBe(true)
    expect(isDayOnly('2026-12-15T00:00:00Z')).toBe(true)
    expect(isDayOnly('2026-12-15T00:00:00+00:00')).toBe(true)
    expect(isDayOnly('2026-12-15T09:04:00Z')).toBe(false)
    expect(isDayOnly('2026-12-14T23:00:00Z')).toBe(false)
  })
})

describe('useFormatters().formatDate', () => {
  it('is the same formatter, with "N/A" for no date', () => {
    const { formatDate: fromComposable } = useFormatters()
    expect(fromComposable('2026-12-15', 'en-GB')).toBe(formatDate('2026-12-15', GB))
    expect(fromComposable(undefined)).toBe('N/A')
  })
})
