/**
 * A drink in the Tasting Journal, and what can be counted or found in a list of
 * them. No Vue, no network, no storage.
 */
import { calendarDay } from '@/composables/calendarDay'
import { flavourName } from '@/lib/flavours'
import { readTastedFlavours, type TastedFlavour } from '@/lib/flavours/tasted'
import { tx } from '@/lib/translate'

export type DrinkAgain = 'yes' | 'maybe' | 'no'
export type PhotoKind = 'bottle' | 'label' | 'tap_list' | 'other'

/** What the person fills in; every key as the API names it. Null: not said. */
export interface JournalFields {
  /** An instant, or midnight UTC for a day without a time. */
  tasted_at: string | null
  rating: number | null
  notes: string | null
  flavours: TastedFlavour[]
  beverage_type: 'beer' | 'cider' | null
  drink_name: string | null
  brewery: string | null
  style: string | null
  abv: number | null
  ibu: number | null
  hops: string | null
  place: string | null
  trip: string | null
  drink_again: DrinkAgain | null
}

export interface ServerPhoto {
  client_id: string
  kind: PhotoKind
}

/** An entry as the server has it. */
export interface ServerEntry extends JournalFields {
  client_id: string
  photos: ServerPhoto[]
}

/** A photo on screen. With `thumb` it is still only on this phone. */
export interface JournalPhoto {
  id: string
  kind: PhotoKind
  thumb: ArrayBuffer | null
  /** Why the server refused it. */
  problem: string | null
}

/** An entry on screen: what the server has, with what this phone still has to send. */
export interface JournalEntry extends JournalFields {
  id: string
  photos: JournalPhoto[]
  /** Something of it is only on this phone. */
  waiting: boolean
  /** Why the server refused it. */
  problem: string | null
}

export const DRINK_AGAIN: readonly { value: DrinkAgain; label: string; icon: string }[] = [
  { value: 'yes', label: tx('Yes'), icon: 'lucide:thumbs-up' },
  { value: 'maybe', label: tx('Maybe'), icon: 'lucide:circle-help' },
  { value: 'no', label: tx('No'), icon: 'lucide:thumbs-down' },
]

export const PHOTO_KINDS: readonly { value: PhotoKind; label: string }[] = [
  { value: 'bottle', label: tx('Bottle') },
  { value: 'label', label: tx('Label') },
  { value: 'tap_list', label: tx('Tap list') },
  { value: 'other', label: tx('Other') },
]

export const noFields = (): JournalFields => ({
  tasted_at: null,
  rating: null,
  notes: null,
  flavours: [],
  beverage_type: null,
  drink_name: null,
  brewery: null,
  style: null,
  abv: null,
  ibu: null,
  hops: null,
  place: null,
  trip: null,
  drink_again: null,
})

export const FIELD_NAMES = Object.keys(noFields()) as (keyof JournalFields)[]

/** Only the fields of an entry, for sending it whole. */
export const fieldsOf = (entry: JournalFields): JournalFields =>
  Object.fromEntries(FIELD_NAMES.map((name) => [name, entry[name]])) as unknown as JournalFields

/** One entry of an answer, or null when it is not one: a login page, say. */
export function readEntry(row: unknown): ServerEntry | null {
  const sent = row as Partial<ServerEntry> | null
  if (!sent || typeof sent !== 'object' || typeof sent.client_id !== 'string') return null
  const fields = Object.fromEntries(
    FIELD_NAMES.map((name) => [name, sent[name] ?? null])
  ) as unknown as JournalFields
  return {
    ...fields,
    flavours: readTastedFlavours(sent.flavours),
    client_id: sent.client_id,
    photos: (Array.isArray(sent.photos) ? sent.photos : []).map(({ client_id, kind }) => ({ client_id, kind })),
  }
}

/** An entry has to have one of these; the server refuses it otherwise. */
export const saysSomething = (entry: Partial<JournalFields>, photos: number): boolean =>
  photos > 0 || !!entry.drink_name?.trim() || !!entry.notes?.trim()

/** The latest first, and one without a date last, as the server sorts them. */
export function latestFirst<T extends Pick<JournalFields, 'tasted_at'>>(entries: readonly T[]): T[] {
  const when = (entry: T) => (entry.tasted_at ? Date.parse(entry.tasted_at) || 0 : -Infinity)
  return [...entries].sort((a, b) => when(b) - when(a) || 0)
}

// -- finding -----------------------------------------------------------------

export interface JournalFilter {
  search: string
  /** 'all', an answer, or 'unsaid'. */
  again: string
  /** 'all' or a flavour's key. */
  flavour: string
}

const plain = (text: string) =>
  text.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase()

/** Every word of the search is somewhere in the entry; accents do not matter. */
export function filterEntries<T extends JournalFields>(entries: readonly T[], filter: JournalFilter): T[] {
  const words = plain(filter.search).split(/\s+/).filter(Boolean)
  return entries.filter((entry) => {
    if (filter.again !== 'all' && (entry.drink_again ?? 'unsaid') !== filter.again) return false
    if (filter.flavour !== 'all' && !entry.flavours.some(({ key }) => key === filter.flavour)) return false
    if (!words.length) return true
    const text = plain(
      [
        entry.drink_name, entry.brewery, entry.style, entry.place, entry.trip, entry.hops,
        entry.notes, entry.beverage_type, ...entry.flavours.map(({ key }) => flavourName(key)),
      ].join(' ')
    )
    return words.every((word) => text.includes(word))
  })
}

/** The last different values of a field, the latest first: for one-tap suggestions. */
export function lastUsed(entries: readonly JournalFields[], field: 'trip' | 'place', most = 3): string[] {
  const values = latestFirst(entries).map((entry) => entry[field]).filter((value): value is string => !!value)
  return [...new Set(values)].slice(0, most)
}

// -- grouping ----------------------------------------------------------------

export interface JournalDay<T> {
  /** `YYYY-MM-DD`, or null when the date is not known. */
  day: string | null
  entries: T[]
}
export interface JournalGroup<T> {
  /** Null: entries without a trip. */
  trip: string | null
  days: JournalDay<T>[]
  count: number
}

/**
 * By trip, then by day. A trip is one group, where its latest drink is; what
 * has no trip stands between the trips, by date.
 */
export function groupEntries<T extends JournalFields>(entries: readonly T[]): JournalGroup<T>[] {
  const groups: JournalGroup<T>[] = []
  const trips = new Map<string, JournalGroup<T>>()
  for (const entry of latestFirst(entries)) {
    const last = groups[groups.length - 1]
    let group = entry.trip ? trips.get(entry.trip) : last && last.trip === null ? last : undefined
    if (!group) {
      group = { trip: entry.trip, days: [], count: 0 }
      groups.push(group)
      if (entry.trip) trips.set(entry.trip, group)
    }
    const day = calendarDay(entry.tasted_at)
    const lastDay = group.days[group.days.length - 1]
    if (lastDay && lastDay.day === day) lastDay.entries.push(entry)
    else group.days.push({ day, entries: [entry] })
    group.count += 1
  }
  return groups
}

// -- a trip, counted ----------------------------------------------------------

/** From here a rated drink counts as liked, and up to here as not liked. */
export const LIKED_FROM = 70
export const DISLIKED_TO = 40

/** What they said about drinking it again; the rating when they did not say. */
export function verdictOf({ drink_again: again, rating }: JournalFields): 'liked' | 'disliked' | null {
  if (again) return again === 'yes' ? 'liked' : again === 'no' ? 'disliked' : null
  if (rating === null) return null
  return rating >= LIKED_FROM ? 'liked' : rating <= DISLIKED_TO ? 'disliked' : null
}

export interface FlavourCount {
  key: string
  count: number
}
export interface TripSummary<T> {
  drinks: number
  breweries: number
  days: number
  /** The first and the last day. */
  from: string | null
  to: string | null
  liked: number
  disliked: number
  /** The liked ones, the best rated first. */
  favourites: T[]
  likedFlavours: FlavourCount[]
  dislikedFlavours: FlavourCount[]
}

function countFlavours(entries: readonly JournalFields[]): FlavourCount[] {
  const counts = new Map<string, number>()
  for (const entry of entries) {
    for (const { key } of entry.flavours) counts.set(key, (counts.get(key) ?? 0) + 1)
  }
  return [...counts]
    .map(([key, count]) => ({ key, count }))
    .sort((a, b) => b.count - a.count || flavourName(a.key).localeCompare(flavourName(b.key)))
}

export function summarise<T extends JournalFields>(entries: readonly T[]): TripSummary<T> {
  const liked = entries.filter((entry) => verdictOf(entry) === 'liked')
  const disliked = entries.filter((entry) => verdictOf(entry) === 'disliked')
  const days = [...new Set(entries.map((entry) => calendarDay(entry.tasted_at)).filter((day): day is string => !!day))].sort()
  return {
    drinks: entries.length,
    breweries: new Set(entries.map((entry) => entry.brewery && plain(entry.brewery)).filter(Boolean)).size,
    days: days.length,
    from: days[0] ?? null,
    to: days[days.length - 1] ?? null,
    liked: liked.length,
    disliked: disliked.length,
    favourites: [...liked].sort((a, b) => (b.rating ?? 0) - (a.rating ?? 0)),
    likedFlavours: countFlavours(liked),
    dislikedFlavours: countFlavours(disliked),
  }
}
