/**
 * The forecast in words, and the days on its slider. No Vue, no figures but
 * days: "about 6 weeks after packaging".
 */
import { formatDate } from '@/lib/dates'
import type { ComparedTasting } from './tasted'
import { LAST_DAY, YOUNG_DAYS, type BeerKind, type BestWindow, type FlavourNote } from './ageing'

export interface AgeStop {
  day: number
  /** Under the slider, where there is little room. */
  short: string
  /** In a sentence, before "after packaging". */
  long: string
}

export const AGE_STOPS: readonly AgeStop[] = [
  { day: 0, short: 'Packaged', long: '' },
  { day: 14, short: '2 weeks', long: '2 weeks' },
  { day: 30, short: '1 month', long: '1 month' },
  { day: 60, short: '2', long: '2 months' },
  { day: 90, short: '3', long: '3 months' },
  { day: LAST_DAY, short: '6 months', long: '6 months' },
]

/**
 * Where a day is on the slider, 0 to 100. The stops are evenly spaced: most
 * happens in the first weeks, and on a phone they would lie on each other.
 */
export function dayToPosition(day: number): number {
  const last = AGE_STOPS.length - 1
  const next = AGE_STOPS.findIndex((stop) => stop.day >= day)
  if (next === 0) return 0
  if (next < 0) return 100
  const [a, b] = [AGE_STOPS[next - 1].day, AGE_STOPS[next].day]
  return ((next - 1 + (day - a) / (b - a)) / last) * 100
}

export function positionToDay(position: number): number {
  const at = (Math.min(100, Math.max(0, position)) / 100) * (AGE_STOPS.length - 1)
  const from = Math.min(Math.floor(at), AGE_STOPS.length - 2)
  const [a, b] = [AGE_STOPS[from].day, AGE_STOPS[from + 1].day]
  return Math.round(a + (at - from) * (b - a))
}

const count = (n: number, unit: string) => `${n} ${unit}${n === 1 ? '' : 's'}`

/** "10 days", "6 weeks", "4 months": rounded, the further away the more. */
function roundAge(day: number): string {
  const stop = AGE_STOPS.find((entry) => entry.day === day)
  if (stop?.long) return stop.long
  if (day < 21) return count(day, 'day')
  return day < 75 ? count(Math.round(day / 7), 'week') : count(Math.round(day / 30), 'month')
}

/** "10 days", "about 6 weeks". */
export const ageText = (day: number): string => (day < 21 || AGE_STOPS.some((stop) => stop.day === day) ? roundAge(day) : `about ${roundAge(day)}`)

/** "Today, 10 days after packaging". */
export function momentText(day: number, today: number | null): string {
  const after = day === 0 ? 'the day it was packaged' : `${ageText(day)} after packaging`
  if (day === today) return `Today, ${after}`
  return after.charAt(0).toUpperCase() + after.slice(1)
}

const KIND: Readonly<Record<BeerKind, string>> = {
  hoppy: 'A very hoppy beer',
  wheat: 'A wheat beer',
  malty: 'A malty beer',
  strong: 'A strong beer',
  sour: 'A sour beer',
  cider: 'A cider',
  other: 'A beer',
}

/** "A wheat beer like this is best from about 2 weeks to about 3 months after packaging." */
export function bestText(kind: BeerKind, { from, to }: BestWindow): string {
  const start = `${KIND[kind]} like this is best from about ${roundAge(from)}`
  return to === null ? `${start} after packaging, and keeps for more than 6 months.` : `${start} to about ${roundAge(to)} after packaging.`
}

/** What else the first weeks do, or null when they are over. A wheat beer and many hoppy beers stay cloudy. */
export function firstWeeksText(kind: BeerKind, day: number): string | null {
  if (day >= YOUNG_DAYS) return null
  if (kind === 'wheat' || kind === 'hoppy') return 'In the first weeks the bubbles build up and the taste rounds off.'
  // Not every cider has bubbles.
  if (kind === 'cider') return 'In the first weeks the cider gets clearer and rounder.'
  return 'In the first weeks the bubbles build up and the beer gets clearer.'
}

/** Where a tasting stands on the slider: without a date, or before packaging, at its start. */
export const tastingPlace = ({ day }: ComparedTasting): number => Math.min(LAST_DAY, Math.max(0, day ?? 0))

/** Which tasting this is, and what it is held against. */
export function tastingText({ tasted_at, day }: ComparedTasting): string {
  if (!tasted_at || day === null) return 'Tasted on an unknown day, compared with the day it was packaged.'
  const tasted = `Tasted ${formatDate(tasted_at)}`
  if (day < 0) return `${tasted}, before it was packaged. Compared with the day it was packaged.`
  if (day > LAST_DAY) return `${tasted}. Compared with 6 months, as far as this forecast goes.`
  return `${tasted}, compared with what was expected then.`
}

/** Notes with the same reason, together: one sentence for all the hops. */
export function byReason(notes: readonly FlavourNote[]): { keys: string[]; reason: string }[] {
  const groups = new Map<string, string[]>()
  for (const { key, reason } of notes) groups.set(reason, [...(groups.get(reason) ?? []), key])
  return [...groups].map(([reason, keys]) => ({ reason, keys }))
}
