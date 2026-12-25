/**
 * What the AI read on a photo, next to what is in the entry. Pure.
 *
 * It is a suggestion: nothing in here writes over something that is there
 * unless that field was chosen.
 */
import type { JournalEntry, JournalFields, JournalPhoto, PhotoKind } from './entries'
import { readNumber, type JournalForm } from './form'
import { tx } from '@/lib/translate'

/** The fields that can be printed on a label, in the order of the sheet. */
export const READ_FIELDS = [
  { name: 'drink_name', label: tx('Name') },
  { name: 'beverage_type', label: tx('Beer or cider') },
  { name: 'brewery', label: tx('Brewery') },
  { name: 'style', label: tx('Style') },
  { name: 'abv', label: tx('ABV %') },
  { name: 'ibu', label: tx('Bitterness (IBU)') },
  { name: 'hops', label: tx('Hops') },
] as const
export type ReadField = (typeof READ_FIELDS)[number]['name']
export type ReadFields = Partial<Pick<JournalFields, ReadField>>

export interface DrinkReading {
  fields: ReadFields
  /** Flavour words that are printed on it. Not what somebody tasted. */
  label_says: string[]
}
export interface PhotoReading {
  drinks: DrinkReading[]
  /** There is more on the photo than is in `drinks`. */
  more: boolean
}

/** The server's answer; anything in it that is not a field is left out. */
export function readReading(sent: unknown): PhotoReading {
  const { drinks, more } = (sent ?? {}) as { drinks?: unknown; more?: unknown }
  return {
    drinks: (Array.isArray(drinks) ? drinks : []).map((drink) => ({
      fields: Object.fromEntries(
        READ_FIELDS.map(({ name }) => [name, drink?.fields?.[name]]).filter(
          ([, value]) => typeof value === 'string' || typeof value === 'number'
        )
      ) as ReadFields,
      label_says: (Array.isArray(drink?.label_says) ? drink.label_says : []).filter(
        (word: unknown): word is string => typeof word === 'string'
      ),
    })),
    more: more === true,
  }
}

export interface Suggestion {
  name: ReadField
  label: string
  /** As it goes into the box. */
  value: string
  /** What is in the box now; empty when there is nothing. */
  now: string
  same: boolean
}

const alike = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase()

export function suggestionsFor(fields: ReadFields, form: JournalForm): Suggestion[] {
  return READ_FIELDS.flatMap(({ name, label }) => {
    const read = fields[name]
    if (read === undefined || read === null) return []
    const now = (form[name] ?? '').trim()
    const same = name === 'abv' || name === 'ibu' ? readNumber(name, now) === read : alike(now, String(read))
    return [{ name, label, value: String(read), now, same }]
  })
}

/** Only what the entry does not say yet. */
export const fillsIn = (fields: ReadFields, entry: JournalFields): ReadFields =>
  Object.fromEntries(
    READ_FIELDS.filter(({ name }) => entry[name] === null && (fields[name] ?? null) !== null)
      .map(({ name }) => [name, fields[name]])
  )

/** "Example Brewing · German Pils · 4.9 %" */
export const readingLine = ({ brewery, style, abv }: ReadFields): string =>
  [brewery, style, abv === undefined || abv === null ? null : `${abv} %`].filter(Boolean).join(' · ')

const BEST: Record<PhotoKind, number> = { label: 0, bottle: 1, other: 2, tap_list: 3 }

/** The uploaded photos, the one that says most about a drink first. */
export const uploadedPhotos = (photos: readonly JournalPhoto[]): JournalPhoto[] =>
  photos.filter(({ thumb }) => thumb === null).sort((a, b) => BEST[a.kind] - BEST[b.kind])

/**
 * Drinks that have a photo and no name yet, each with the photo to read. A tap
 * list is not one drink; it is read in its own entry, where one can choose.
 */
export const toRead = (entries: readonly JournalEntry[]): { entry: JournalEntry; photo: JournalPhoto }[] =>
  entries.flatMap((entry) => {
    const photo = uploadedPhotos(entry.photos).find(({ kind }) => kind !== 'tap_list')
    return photo && !entry.drink_name ? [{ entry, photo }] : []
  })
