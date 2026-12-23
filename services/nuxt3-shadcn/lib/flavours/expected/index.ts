/**
 * Which flavours to expect from a batch or a recipe, and how strong.
 *
 * Pure: no Vue, no network, no AI. The rules and the sources are in
 * docs/expected-flavours.md. Import this only where it is shown (a lazy
 * component): the ingredient lists come with it.
 */
import { contributionsOf } from './contributions'
import { summarise } from './strength'
import type { FlavourExpectation, FlavourInput } from './types'

export { batchFlavourInput, recipeFlavourInput } from './fromRecord'
export { STRENGTHS, STRENGTH_LABEL, strengthLevel } from './strength'
export { compareTasting, tastedFlavours, type TasteComparison, type TastedFlavour } from './tasted'
export type { ExpectedFlavour, FlavourExpectation, FlavourInput, FlavourStrength } from './types'

/** Yeast flavours people take for normal in every beer, and which a clean yeast does not make. */
const YEAST_SURPRISES = ['banana', 'clove'] as const

export function expectedFlavours(input: FlavourInput): FlavourExpectation {
  const { list, unknown, cleanYeast } = contributionsOf(input)
  const expected = summarise(list)
  const keys = new Set(expected.map(({ key }) => key))
  return {
    expected,
    notExpected: cleanYeast ? YEAST_SURPRISES.filter((key) => !keys.has(key)) : [],
    cleanYeast,
    unknown,
  }
}
