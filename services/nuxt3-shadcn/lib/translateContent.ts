/**
 * Content that is written as plain data (the flavour wheel, its questions) in
 * the chosen language. The content stays free of code; the fields below are
 * the ones somebody reads.
 */
import { tx } from './translate'

export const FLAVOUR_FIELDS: readonly string[] = [
  'name', 'short', 'about', 'like', 'from', 'belongs', 'word', 'meaning', 'cider', 'tell',
  'causes', 'safe', 'fades', 'now', 'next',
]
/** Its `next` is a list of keys, so not that one. */
export const FINDER_FIELDS: readonly string[] = ['label', 'hint', 'question', 'help']

const walk = (value: unknown, fields: readonly string[], text: (words: string) => string, field = ''): unknown => {
  if (typeof value === 'string') return fields.includes(field) ? text(value) : value
  if (Array.isArray(value)) return value.map((entry) => walk(entry, fields, text, field))
  if (!value || typeof value !== 'object') return value
  return Object.fromEntries(Object.entries(value).map(([key, entry]) => [key, walk(entry, fields, text, key)]))
}

export const inLanguage = <T>(content: T, fields: readonly string[]): T => walk(content, fields, (words) => tx(words)) as T

/** Every text of `content`, for scripts/translations.mjs. */
export const textsOf = (content: unknown, fields: readonly string[]): string[] => {
  const found: string[] = []
  walk(content, fields, (words) => {
    found.push(words)
    return words
  })
  return found
}
