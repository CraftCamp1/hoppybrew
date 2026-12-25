/**
 * A dated tasting of a batch (`/batches/{id}/tastings`), and its day.
 * No Vue, no network. The requests are in `composables/useBatchTastings.ts`.
 */
import { calendarDay } from '@/composables/calendarDay'
import { formatDate } from '@/lib/dates'
import { readTastedFlavours, type TastedFlavour } from '@/lib/flavours/tasted'
import { tx } from '@/lib/translate'

export interface Tasting {
  id: number
  /** An instant, or midnight UTC for a day without a time. Null: not known. */
  tasted_at: string | null
  /** Out of 100. Null: not rated, never 0. */
  rating: number | null
  notes: string | null
  flavours: TastedFlavour[]
}

export interface TastingPayload {
  tasted_at: string | null
  /** As typed when it is not a number: the server says what is wrong with it. */
  rating: number | string | null
  notes: string | null
  flavours: TastedFlavour[]
}

/** What the server sent, in its order (the latest first). */
export function readTastings(body: unknown): Tasting[] {
  if (!Array.isArray(body)) return []
  return body.map((row) => ({
    id: row.id,
    tasted_at: row.tasted_at ?? null,
    rating: row.rating ?? null,
    notes: row.notes || null,
    flavours: readTastedFlavours(row.flavours),
  }))
}

/** "12 Dec 2026", or "Date unknown". */
export const tastingDate = (tasting: Pick<Tasting, 'tasted_at'>): string =>
  formatDate(tasting.tasted_at, { empty: tx('Date unknown') })

/**
 * What to store for the day in the date box.
 *
 * The same day keeps the time it has, today is this moment, and any other day
 * is only a day: nobody said what time it was.
 */
export function tastedAt(day: string, before: string | null = null, now: Date = new Date()): string | null {
  if (!day) return null
  if (before && calendarDay(before) === day) return before
  return calendarDay(now) === day ? now.toISOString() : `${day}T00:00:00Z`
}
