/**
 * The conditioning page's rules, as pure functions (2.3.0).
 *
 * Kegging or bottling is the step from fermentation into conditioning, and
 * the beer conditions in the keg or the bottle. So the page follows how the
 * beer was packaged: a kegged beer gets the carbonation guide (regulator
 * pressure and keg temperature), a bottled one the priming record and when to
 * test a bottle, and a batch with no packaging record yet one prompt asking
 * how it was packaged. Those live in the page's Setup view; its header
 * counts the days and says kegs or bottles.
 */
import { plural } from '@/lib/plural'
import type { Batch } from '@/composables/useBatches'
import { showsCarbonationGuide } from '@/lib/carbonationGuide'
import { tx } from '@/lib/translate'

/** What the Setup view shows for the beer's carbonation. */
export type ConditioningGuide = 'prompt' | 'keg' | 'bottles' | null

type PackagingFacts = Pick<
  Batch,
  'status' | 'package_type' | 'carbonation_method' | 'packaging_date'
>

/** The beer is being conditioned now: conditioning, or the legacy packaging. */
export function isConditioningNow(batch: Pick<Batch, 'status'> | null | undefined): boolean {
  return batch?.status === 'conditioning' || batch?.status === 'packaging'
}

/** The packaging record is its date: `POST /batches/{id}/package` requires it. */
export function hasPackagingRecord(
  batch: Pick<Batch, 'packaging_date'> | null | undefined
): boolean {
  return Boolean(batch?.packaging_date)
}

/** Bottle-conditioned: bottled, or primed with sugar. */
export function isBottleConditioned(
  batch: Pick<Batch, 'package_type' | 'carbonation_method'> | null | undefined
): boolean {
  return batch?.package_type === 'bottles' || batch?.carbonation_method === 'priming'
}

/**
 * Which carbonation section the Setup view shows.
 *
 * Nothing for a batch that is not conditioning now (a finished batch viewed
 * here): its kegs are not on the regulator and its bottles are not warming.
 */
export function conditioningGuide(batch: PackagingFacts | null | undefined): ConditioningGuide {
  if (!batch || !isConditioningNow(batch)) return null
  if (!hasPackagingRecord(batch)) return 'prompt'
  if (showsCarbonationGuide(batch)) return 'keg'
  if (isBottleConditioned(batch)) return 'bottles'
  return null
}

const PACKAGE_TYPE_TEXT: Record<string, string> = {
  keg: tx('Kegs'),
  bottles: tx('Bottles'),
  both: tx('Kegs and bottles'),
}

const roundLitres = (value: number) => Math.round(value * 100) / 100

/**
 * "Kegs, 19 L", "Bottles", or null when nothing is recorded. A record that
 * lists its kegs counts them: "3 kegs, 47.5 L", "2 kegs and bottles, 40 L".
 */
export function packagedIntoText(
  batch: Pick<Batch, 'package_type' | 'packaged_volume_l' | 'kegs'> | null | undefined
): string | null {
  const type = batch?.package_type
  if (!type) return null
  const count = type === 'bottles' ? 0 : batch?.kegs?.length ?? 0
  const kegs = plural(count, 'keg')
  const label = !count
    ? PACKAGE_TYPE_TEXT[type] ?? type
    : type === 'both'
      ? tx('{0} and bottles', [kegs])
      : kegs
  const volume = Number(batch?.packaged_volume_l)
  if (batch?.packaged_volume_l == null || !Number.isFinite(volume)) return label
  return `${label}, ${Math.round(volume * 10) / 10} L`
}

/**
 * The kegs the record lists, as one line: "2 × 19 L, 9.5 L in a 19 L keg".
 * A keg that is not full says its size; a named keg leads with its name.
 * Null when the record lists none.
 */
export function kegsText(batch: Pick<Batch, 'package_type' | 'kegs'> | null | undefined): string | null {
  const kegs = batch?.package_type === 'bottles' ? [] : batch?.kegs ?? []
  if (!kegs.length) return null
  const counts = new Map<string, number>()
  for (const keg of kegs) {
    const volume = roundLitres(Number(keg.volume_l))
    const size = roundLitres(Number(keg.size_l))
    const held = volume < size ? tx('{0} L in a {1} L keg', [volume, size]) : `${volume} L`
    const text = keg.label ? `${keg.label}: ${held}` : held
    counts.set(text, (counts.get(text) ?? 0) + 1)
  }
  return [...counts].map(([text, count]) => (count > 1 ? `${count} × ${text}` : text)).join(', ')
}

export const SUGAR_TEXT: Record<string, string> = {
  table: tx('Table sugar (sucrose)'),
  corn: tx('Corn sugar (dextrose)'),
  dme: tx('Dry malt extract'),
  honey: tx('Honey'),
}

/** How long bottles usually need warm before the first test, in days. */
export const BOTTLE_TEST_DAYS = 14

/** A `YYYY-MM-DD` date `days` later, or null for no date. */
function addDays(day: string, days: number): string | null {
  const parsed = new Date(`${day}T00:00:00`)
  if (Number.isNaN(parsed.getTime())) return null
  parsed.setDate(parsed.getDate() + days)
  const y = parsed.getFullYear()
  const m = String(parsed.getMonth() + 1).padStart(2, '0')
  const d = String(parsed.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

/**
 * When to chill a bottle and test it: the recorded ready-to-drink date, or
 * two weeks after bottling. Null with neither.
 */
export function bottleTestDate(
  batch: Pick<Batch, 'ready_to_drink_date' | 'packaging_date'> | null | undefined
): string | null {
  const ready = batch?.ready_to_drink_date
  if (ready) return String(ready).slice(0, 10)
  const packaged = batch?.packaging_date
  if (!packaged) return null
  return addDays(String(packaged).slice(0, 10), BOTTLE_TEST_DAYS)
}

/**
 * Whole days from today to the recorded ready-to-drink date, or null when
 * there is no date to count to or it has come -- rather than 0, which would
 * read as "ready today" for every batch that has never been given one.
 */
export function daysUntil(day: unknown, today: Date = new Date()): number | null {
  if (!day) return null
  const target = new Date(`${String(day).slice(0, 10)}T00:00:00`)
  if (Number.isNaN(target.getTime())) return null
  const start = new Date(today)
  start.setHours(0, 0, 0, 0)
  const days = Math.round((target.getTime() - start.getTime()) / 86400000)
  return days > 0 ? days : null
}

/**
 * The day conditioning is counted from, as a date column (`YYYY-MM-DD`): the
 * recorded start, or the packaging date. Null with neither.
 */
export function conditioningStartDay(
  batch: Pick<Batch, 'conditioning_start_date' | 'packaging_date'> | null | undefined
): string | null {
  const recorded = batch?.conditioning_start_date ?? batch?.packaging_date
  return recorded ? String(recorded).slice(0, 10) : null
}

/**
 * Which day of conditioning today is, or null.
 *
 * Day 1 is the day the beer went in, which is how a brewer counts. Null --
 * so the page says nothing rather than "day 0" -- when there is no start
 * date, and for a start date in the future, which is a correction in
 * progress rather than a beer that has been conditioning for minus three
 * days.
 */
export function conditioningDay(
  batch: Pick<Batch, 'conditioning_start_date' | 'packaging_date'> | null | undefined,
  today: Date = new Date()
): number | null {
  const day = conditioningStartDay(batch)
  if (!day) return null
  const start = new Date(`${day}T00:00:00`)
  if (Number.isNaN(start.getTime())) return null
  const midnight = new Date(today)
  midnight.setHours(0, 0, 0, 0)
  const days = Math.round((midnight.getTime() - start.getTime()) / 86400000) + 1
  return days >= 1 ? days : null
}

/**
 * How the beer carbonates, as the page lays itself out: in kegs on gas, or
 * in bottles on priming sugar. Null without a packaging record. A batch
 * packaged into both follows its kegs, which are the ones with a regulator
 * to read.
 */
export function conditioningMethod(
  batch: Pick<Batch, 'package_type' | 'carbonation_method' | 'packaging_date'> | null | undefined
): 'keg' | 'bottles' | null {
  if (!hasPackagingRecord(batch)) return null
  return isBottleConditioned(batch) ? 'bottles' : 'keg'
}
