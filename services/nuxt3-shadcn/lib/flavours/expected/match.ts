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
