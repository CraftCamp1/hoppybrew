/**
 * A stored date or timestamp as a `YYYY-MM-DD` on the reader's calendar.
 *
 * Since #318 every timestamp the API sends carries an offset
 * (`2026-12-07T09:38:04Z`), so `new Date(value)` is the right instant and the
 * local day is simply that instant's day. Before, a naive UTC value was read as
 * local time, and taking the first ten characters gave the UTC day -- which in
 * east of UTC is the day before for the first hour or two after local midnight.
 *
 * Four shapes reach this:
 *
 * - a bare `YYYY-MM-DD` (a `date` column): as written;
 * - a timestamp with no offset (an old cached response): the day as written;
 * - a timestamp at exactly midnight UTC: the day as written. That is how a
 *   day-only value is stored -- a form that sends `2026-12-06` for a brew
 *   date gets `2026-12-06T00:00:00Z` back -- and moving it into the reader's
 *   zone would put it on the 5th for anyone west of Greenwich;
 * - any other instant: the reader's local day. The Brewfather import stored
 *   local midnight as `22:00Z` (summer) or `23:00Z` (winter) on the day
 *   before, so this is also what puts those brew dates back on the right day.
 */
const pad = (n: number) => String(n).padStart(2, '0')

const BARE_DATE = /^(\d{4}-\d{2}-\d{2})$/
const WITH_TIME = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)(Z|[+-]\d{2}:?\d{2})?$/
const UTC_MIDNIGHT = /^00:00(?::00(?:\.0+)?)?$/

export function calendarDay(value: string | Date | null | undefined): string | null {
  if (value == null || value === '') return null
  if (value instanceof Date) {
    if (Number.isNaN(value.getTime())) return null
    return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}`
  }
  const text = String(value).trim()
  const bare = BARE_DATE.exec(text)
  if (bare) return bare[1]

  const stamp = WITH_TIME.exec(text)
  if (stamp) {
    const [, day, time, offset] = stamp
    if (!offset) return day
    const isUtc = offset === 'Z' || /^[+-]00:?00$/.test(offset)
    if (isUtc && UTC_MIDNIGHT.test(time)) return day
  }

  const parsed = new Date(text)
  if (Number.isNaN(parsed.getTime())) return null
  return calendarDay(parsed)
}

/**
 * A stored date as a `Date` at local midnight of its `calendarDay` (#628).
 *
 * For showing a day with `toLocaleDateString` or counting days from it.
 * `new Date('2027-03-15')` is midnight UTC, which west of Greenwich is the
 * afternoon before: a `date` column formatted that way, or a brew date stored
 * as `...T00:00:00Z`, showed a day early in the Americas. Null for an empty or
 * unreadable value.
 */
export function localDate(value: string | Date | null | undefined): Date | null {
  const day = calendarDay(value)
  if (!day) return null
  const [year, month, date] = day.split('-').map(Number)
  return new Date(year, month - 1, date)
}
