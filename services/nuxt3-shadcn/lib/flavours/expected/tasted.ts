/**
 * The flavours somebody tasted, and how they compare with the expected ones.
 *
 * `tastedFlavours` is the only place here that knows how a tasting is stored;
 * every component takes `TastedFlavour[]`.
 */
import type { Tasting } from '@/lib/tastings'
import { readTastedFlavours } from '../tasted'
import { STRENGTHS } from './strength'
import type { ExpectedFlavour, FlavourStrength } from './types'

export interface TastedFlavour {
  /** A key of the wheel, or one from a newer HoppyBrew. */
  key: string
  /** How strong it was, when the tasting says so. */
  strength?: FlavourStrength | null
}

/**
 * What was tasted in this batch the last time, with the strengths; none is an
 * empty list.
 *
 * `latest` is `useBatchTastings(...).latest`. Leave it out while the tastings
 * are not known, or offline: the batch has a copy of the latest one's flavours,
 * without the strengths.
 */
export const tastedFlavours = (
  batch: { taste_flavours?: unknown } | null | undefined,
  latest?: Pick<Tasting, 'flavours'> | null
): TastedFlavour[] =>
  readTastedFlavours(latest === undefined ? batch?.taste_flavours : latest?.flavours).map(({ key, strength }) => ({
    key,
    strength: strength === null ? null : STRENGTHS[strength - 1],
  }))

export interface TasteComparison {
  /** Expected, and tasted. */
  found: ExpectedFlavour[]
  /** Expected, not tasted. */
  missed: ExpectedFlavour[]
  /** Tasted, not expected. */
  surprises: TastedFlavour[]
}

export function compareTasting(expected: readonly ExpectedFlavour[], tasted: readonly TastedFlavour[]): TasteComparison {
  const keys = new Set(tasted.map(({ key }) => key))
  const wanted = new Set(expected.map(({ key }) => key))
  return {
    found: expected.filter(({ key }) => keys.has(key)),
    missed: expected.filter(({ key }) => !keys.has(key)),
    surprises: tasted.filter(({ key }) => !wanted.has(key)),
  }
}
