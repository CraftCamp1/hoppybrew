/**
 * Dates and times, one way across the app (2.1.1). Every page shows them
 * through the functions below, in the **browser's locale** (`Intl`, no locale named), so one
 * browser sees one style everywhere -- "15 Dec 2026, 09:04" in a British
 * browser, "Dec 15, 2026, 09:04 AM" in an American one. The pages used to
 * mix four (`09:04 AM`, `12/15/2026`, `22/12/2026`, `21 Nov 2026`). The
 * month is a word, so a date never reads two ways (is 03/04 March or April?).
 *
 * Machine fields -- what goes back to the API, a CSV export, an
 * `<input type="date">` -- stay ISO and do not come through here.
 *
 * A day-only value (a `date` column, or a timestamp at exactly midnight UTC,
 * how a day is stored) is shown as the day it was written, in any zone;
 * an instant is shown on the reader's clock (`calendarDay`, #628).
 */
import { calendarDay } from '@/composables/calendarDay'
import { uiLocale } from '@/lib/translate'

export type DateInput = string | number | Date | null | undefined

export interface DateFormatOptions {
  /** A BCP 47 locale; the browser's when left out. For tests and exports. */
  locale?: string
  /** An IANA zone for an instant; the browser's when left out. */
  timeZone?: string
  /** What an empty or unreadable value shows. */
  empty?: string
}

const DAY: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short', year: 'numeric' }
const DAY_MONTH: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short' }
const CLOCK: Intl.DateTimeFormatOptions = { hour: '2-digit', minute: '2-digit' }

/** The default for an empty value: a dash, as the lists show it. */
export const NO_DATE = '–'

const toInstant = (value: DateInput): Date | null => {
  if (value === null || value === undefined || value === '') return null
  const date = value instanceof Date ? value : new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

/**
 * The day `value` stands for as a UTC midnight `Date`, so formatting it in
 * UTC can never move it: the written day for a day-only value, else the
 * day of the instant in `timeZone` (the reader's when left out).
 */
const dayOf = (value: DateInput, timeZone?: string): Date | null => {
  if (value === null || value === undefined || value === '') return null
  let day: string | null
  if (timeZone && !(typeof value === 'string' && isDayOnly(value))) {
    const instant = toInstant(value)
    if (!instant) return null
    // en-CA writes YYYY-MM-DD.
    day = new Intl.DateTimeFormat('en-CA', {
      timeZone, year: 'numeric', month: '2-digit', day: '2-digit',
    }).format(instant)
  } else {
    day = calendarDay(typeof value === 'number' ? new Date(value) : value)
  }
  if (!day) return null
  const [y, m, d] = day.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1, d))
}

const BARE_DATE = /^\d{4}-\d{2}-\d{2}$/
const UTC_MIDNIGHT = /^\d{4}-\d{2}-\d{2}[T ]00:00(?::00(?:\.0+)?)?(?:Z|[+-]00:?00)$/

/** A `date` column, or a timestamp at midnight UTC: a day, not an instant. */
export const isDayOnly = (value: string): boolean =>
  BARE_DATE.test(value.trim()) || UTC_MIDNIGHT.test(value.trim())

// The locale a call that names none uses: `undefined`, which `Intl` reads as
// the browser's. The unit tests pin it (test/setupTests.ts), so a spec reads
// the same on every machine whatever its LANG.
let defaultLocale: string | undefined

/** Pin what "the browser's locale" means; `undefined` puts the browser's back. Tests only. */
export const setDefaultDateLocale = (locale: string | undefined): void => {
  defaultLocale = locale
}

const format = (date: Date, options: Intl.DateTimeFormatOptions, locale?: string): string =>
  new Intl.DateTimeFormat(locale ?? uiLocale(defaultLocale), options).format(date)

/** "15 Dec 2026" (en-GB), "Dec 15, 2026" (en-US). */
export function formatDate(value: DateInput, opts: DateFormatOptions = {}): string {
  const day = dayOf(value, opts.timeZone)
  return day ? format(day, { ...DAY, timeZone: 'UTC' }, opts.locale) : (opts.empty ?? NO_DATE)
}

/** "15 Dec" (en-GB), "Dec 15" (en-US): a day this year, in a tight space. */
export function formatShortDate(value: DateInput, opts: DateFormatOptions = {}): string {
  const day = dayOf(value, opts.timeZone)
  return day ? format(day, { ...DAY_MONTH, timeZone: 'UTC' }, opts.locale) : (opts.empty ?? NO_DATE)
}

/** "09:04" (en-GB), "09:04 AM" (en-US), on the reader's clock. */
export function formatTime(value: DateInput, opts: DateFormatOptions = {}): string {
  const instant = toInstant(value)
  return instant ? format(instant, { ...CLOCK, timeZone: opts.timeZone }, opts.locale) : (opts.empty ?? NO_DATE)
}

/** "15 Dec 2026, 09:04" (en-GB), "Dec 15, 2026, 09:04 AM" (en-US). */
export function formatDateTime(value: DateInput, opts: DateFormatOptions = {}): string {
  const instant = toInstant(value)
  return instant
    ? format(instant, { ...DAY, ...CLOCK, timeZone: opts.timeZone }, opts.locale)
    : (opts.empty ?? NO_DATE)
}

/** "15 Dec, 09:04" (en-GB), "Dec 15, 09:04 AM" (en-US): a recent moment. */
export function formatShortDateTime(value: DateInput, opts: DateFormatOptions = {}): string {
  const instant = toInstant(value)
  return instant
    ? format(instant, { ...DAY_MONTH, ...CLOCK, timeZone: opts.timeZone }, opts.locale)
    : (opts.empty ?? NO_DATE)
}
