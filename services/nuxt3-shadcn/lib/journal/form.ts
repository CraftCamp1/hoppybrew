/**
 * An entry as text boxes, and back. Pure.
 */
import { calendarDay } from '@/composables/calendarDay'
import type { TastedFlavour } from '@/lib/flavours/tasted'
import { tastedAt } from '@/lib/tastings'
import { FIELD_NAMES, type DrinkAgain, type JournalFields } from './entries'
import { tx } from '@/lib/translate'

export interface JournalForm {
  day: string
  drink_name: string
  drink_again: DrinkAgain | null
  notes: string
  flavours: TastedFlavour[]
  rating: string
  beverage_type: 'beer' | 'cider' | null
  brewery: string
  style: string
  abv: string
  ibu: string
  hops: string
  place: string
  trip: string
}

const shown = (value: string | number | null) => (value === null ? '' : String(value))

export const formOf = (entry: JournalFields): JournalForm => ({
  day: calendarDay(entry.tasted_at) ?? '',
  drink_name: shown(entry.drink_name),
  drink_again: entry.drink_again,
  notes: shown(entry.notes),
  flavours: [...entry.flavours],
  rating: shown(entry.rating),
  beverage_type: entry.beverage_type,
  brewery: shown(entry.brewery),
  style: shown(entry.style),
  abv: shown(entry.abv),
  ibu: shown(entry.ibu),
  hops: shown(entry.hops),
  place: shown(entry.place),
  trip: shown(entry.trip),
})

/** The number boxes, with what may be in them. As the server checks it. */
const NUMBERS = {
  rating: { min: 1, max: 100, whole: true, says: tx('A whole number from 1 to 100.') },
  abv: { min: 0, max: 100, whole: false, says: tx('A number from 0 to 100.') },
  ibu: { min: 0, max: 1000, whole: false, says: tx('A number from 0 to 1000.') },
} as const

export type NumberBox = keyof typeof NUMBERS

/** "4,9 %" is 4.9; empty is null; anything that cannot be right is undefined. */
export function readNumber(box: NumberBox, typed: string): number | null | undefined {
  const text = typed.trim().replace(/\s*%$/, '').replace(',', '.')
  if (!text) return null
  const { min, max, whole } = NUMBERS[box]
  const value = Number(text)
  return value >= min && value <= max && (!whole || Number.isInteger(value)) ? value : undefined
}

export interface ReadForm {
  fields: Partial<JournalFields>
  /** What is wrong, by box. Its value is not in `fields`. */
  problems: Partial<Record<NumberBox, string>>
}

/** `before` keeps the time of a day that was not changed. */
export function readForm(form: JournalForm, before: string | null): ReadForm {
  const text = (value: string) => value.trim() || null
  const fields: Partial<JournalFields> = {
    tasted_at: tastedAt(form.day, before),
    drink_name: text(form.drink_name),
    drink_again: form.drink_again,
    notes: text(form.notes),
    flavours: form.flavours.map(({ key, strength }) => ({ key, strength })),
    beverage_type: form.beverage_type,
    brewery: text(form.brewery),
    style: text(form.style),
    hops: text(form.hops),
    place: text(form.place),
    trip: text(form.trip),
  }
  const problems: ReadForm['problems'] = {}
  for (const box of Object.keys(NUMBERS) as NumberBox[]) {
    const value = readNumber(box, form[box])
    if (value === undefined) problems[box] = NUMBERS[box].says
    else fields[box] = value
  }
  return { fields, problems }
}

/** The fields that are not what they were. */
export function changedFields(now: Partial<JournalFields>, before: Partial<JournalFields>): Partial<JournalFields> {
  return Object.fromEntries(
    FIELD_NAMES.filter((name) => name in now && JSON.stringify(now[name]) !== JSON.stringify(before[name]))
      .map((name) => [name, now[name]])
  )
}
