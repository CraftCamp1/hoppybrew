/**
 * Reading the flavour wheel: lookups, search and the stored keys.
 *
 * The content is in `data.ts`; nothing here knows a flavour by name.
 * No Vue, no network.
 */
import { FLAVOUR_SOURCES } from './data'
import type { Flavour, FlavourVerdict } from './types'

export { FLAVOUR_SOURCES }
export type { Confusion, Flavour, FlavourGroup, FlavourSource, FlavourVerdict, Trouble } from './types'

/** Every flavour, in the order of the wheel. */
export const FLAVOURS: readonly Flavour[] = FLAVOUR_SOURCES.flatMap((source) =>
  source.groups.flatMap((group) =>
    group.flavours.map((flavour) => ({
      ...flavour,
      sourceKey: source.key,
      sourceName: source.name,
      groupKey: group.key,
      groupName: group.name,
    }))
  )
)

const BY_KEY = new Map(FLAVOURS.map((flavour) => [flavour.key, flavour]))

/** The flavour a key names, or null: a key from a newer HoppyBrew is no error. */
export const flavourByKey = (key: unknown): Flavour | null => (typeof key === 'string' ? BY_KEY.get(key) ?? null : null)

/** The verdict in words and as an icon: never told by colour alone. */
export const VERDICTS: Readonly<Record<FlavourVerdict, { label: string; icon: string; mark: string }>> = {
  welcome: { label: 'Welcome', icon: 'lucide:circle-check', mark: '' },
  depends: { label: 'Depends on the style', icon: 'lucide:circle-help', mark: '?' },
  fault: { label: 'A fault', icon: 'lucide:triangle-alert', mark: '!' },
}

/**
 * The keys a batch stores, as far as they can be read: strings, each once, in
 * their order. Anything else in the column is left out, never an error.
 */
export function storedFlavourKeys(value: unknown): string[] {
  if (!Array.isArray(value)) return []
  return [...new Set(value.filter((key): key is string => typeof key === 'string' && key !== ''))]
}

/** What to call a stored key; one this version does not know is spelled out. */
export function flavourName(key: string): string {
  const known = BY_KEY.get(key)
  if (known) return known.name
  const words = key.replace(/[-_]+/g, ' ').trim()
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : key
}

/** Lower case, no accents, one space between words: "Crème-brûlée" is "creme brulee". */
export const searchText = (text: string): string =>
  text
    .normalize('NFD')
    .replace(/[\u0300-\u036F]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()

/** How well one word or phrase matches: 0 is best, null is no match. */
function rank(text: string, query: string): number | null {
  if (text === query) return 0
  if (text.startsWith(query)) return 1
  return text.includes(` ${query}`) ? 2 : null
}

const INDEX = FLAVOURS.map((flavour) => ({
  flavour,
  name: searchText(flavour.name),
  words: [...flavour.synonyms, flavour.term?.word ?? '', flavour.key].map(searchText).filter(Boolean),
  description: searchText(`${flavour.like} ${flavour.groupName} ${flavour.sourceName}`),
}))

/** One search hit; `via` is the synonym that matched when the name did not. */
export interface FlavourHit {
  flavour: Flavour
  via: string | null
}

/**
 * Flavours for what somebody typed, best match first: the name, then the
 * other words for it, then the description. "it tastes like butter" is
 * searched word by word when the whole phrase finds nothing.
 */
export function searchFlavours(query: string): FlavourHit[] {
  const wanted = searchText(query)
  if (!wanted) return []
  const whole = searchPhrase(wanted)
  if (whole.length || !wanted.includes(' ')) return whole
  // A flavour that several of the words find goes first.
  const found = new Map<string, { hit: FlavourHit; words: number }>()
  for (const word of wanted.split(' ')) {
    if (word.length <= 2 || FILLER.has(word)) continue
    for (const hit of searchPhrase(word)) {
      const entry = found.get(hit.flavour.key)
      if (entry) entry.words += 1
      else found.set(hit.flavour.key, { hit, words: 1 })
    }
  }
  return [...found.values()].sort((a, b) => b.words - a.words).map(({ hit }) => hit)
}

const FILLER = new Set(
  'the and but for with beer cider tastes taste tasted tasting like smells smell smelled bit little very too much some something kind has have had was its this that from'.split(' ')
)

function searchPhrase(wanted: string): FlavourHit[] {
  return INDEX.flatMap(({ flavour, name, words, description }) => {
    const byName = rank(name, wanted)
    if (byName !== null) return [{ flavour, via: null, score: byName }]
    let best: { word: string; score: number } | null = null
    for (const word of words) {
      const score = rank(word, wanted)
      if (score !== null && (!best || score < best.score)) best = { word, score }
    }
    if (best) return [{ flavour, via: synonymAsWritten(flavour, best.word), score: best.score + 0.5 }]
    // Three letters at least: "of" is in most descriptions.
    return wanted.length > 2 && rank(description, wanted) !== null ? [{ flavour, via: null, score: 9 }] : []
  })
    .sort((a, b) => a.score - b.score)
    .map(({ flavour, via }) => ({ flavour, via }))
}

/** The synonym as the content spells it, for "also called ...". */
function synonymAsWritten(flavour: Flavour, word: string): string | null {
  return [...flavour.synonyms, flavour.term?.word ?? ''].find((synonym) => searchText(synonym) === word) ?? null
}
