/**
 * Finding an ingredient by the name somebody gave it: "Citra 2020",
 * "Yakima Chief Citra (US) pellets" and "citra" are one hop.
 *
 * An alias has to be whole words of the name, so a hop called "Ella" is not
 * found in "Mozzarella". Nothing is guessed: no match is no match.
 */
import { searchText } from '../index'

/** Is `alias` (already plain, lower case) in `text` as whole words? */
export const hasWords = (text: string, alias: string): boolean => ` ${text} `.includes(` ${alias} `)

/** The entry with the longest alias in `name`: "Hallertau Blanc" before "Hallertau". */
export function longestMatch<T extends { aliases: readonly string[] }>(entries: readonly T[], name: string): T | null {
  const text = searchText(name)
  let best: { entry: T; length: number } | null = null
  for (const entry of entries) {
    for (const alias of entry.aliases) {
      if (alias.length > (best?.length ?? 0) && hasWords(text, alias)) best = { entry, length: alias.length }
    }
  }
  return best?.entry ?? null
}

/** The first entry that fits, for lists that go from special to general. */
export function firstMatch<T extends { aliases: readonly string[] }>(entries: readonly T[], name: string): T | null {
  const text = searchText(name)
  return entries.find((entry) => entry.aliases.some((alias) => hasWords(text, alias))) ?? null
}

/** Words that say how an ingredient comes, not what it is. */
const FORM_WORDS = new Set(['powder', 'seed', 'seeds', 'bean', 'beans', 'whole', 'ground', 'crushed', 'dried', 'fresh', 'organic', 'raw', 'pure', 'pellet', 'pellets', 'leaf', 'malt', 'hops', 'yeast', 'and', 'or', 'of'])

/**
 * The first entry that is all the name says. For a name looked up in a list it
 * was not entered in: "Lactose (milk sugar)" among the hops is milk sugar, but
 * a hop called "Cherry Moon" is not a cherry.
 */
export function wholeMatch<T extends { aliases: readonly string[] }>(entries: readonly T[], name: string): T | null {
  const words = searchText(name).split(' ').filter((word) => word && !/^\d+$/.test(word))
  return entries.find((entry) => {
    if (!entry.aliases.some((alias) => hasWords(searchText(name), alias))) return false
    const known = new Set(entry.aliases.flatMap((alias) => alias.split(' ')))
    return words.every((word) => known.has(word) || FORM_WORDS.has(word))
  }) ?? null
}
