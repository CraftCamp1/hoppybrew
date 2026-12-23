/**
 * The flavours somebody tasted, and how they compare with the expected ones.
 *
 * `tastedFlavours` is the only place here that knows how a tasting is stored;
 * every component takes `TastedFlavour[]`.
 */
import type { Tasting } from '@/lib/tastings'
import { daysPackaged } from './fromRecord'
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

/** One tasting, and how long after packaging it was. */
export interface ComparedTasting {
  /** Null for the batch's own copy. */
  id: number | null
  tasted_at: string | null
  /** Days since packaging, below 0 before it. Null when either day is not known. */
  day: number | null
  flavours: TastedFlavour[]
}

/**
 * The tastings of a batch that name a flavour, the latest first. Without
 * `tastings`, the batch's own copy of the latest, which has no date.
 */
export function batchTastings(batch: { taste_flavours?: unknown }, tastings?: readonly Tasting[]): ComparedTasting[] {
  const list = tastings
    ? tastings.map((tasting) => ({ id: tasting.id, tasted_at: tasting.tasted_at, day: tasting.tasted_at ? daysPackaged(batch, tasting.tasted_at) : null, flavours: tastedFlavours(batch, tasting) }))
    : [{ id: null, tasted_at: null, day: null, flavours: tastedFlavours(batch) }]
  return list.filter(({ flavours }) => flavours.length)
}

export interface TasteComparison {
  /** Expected, and tasted. */
  found: ExpectedFlavour[]
  /** Expected, not tasted. */
  missed: ExpectedFlavour[]
  /** Tasted, not expected. */
  surprises: TastedFlavour[]
}

/** `expected` is of the day it was tasted. */
export function compareTasting(expected: readonly ExpectedFlavour[], tasted: readonly TastedFlavour[]): TasteComparison {
  const keys = new Set(tasted.map(({ key }) => key))
  const wanted = new Set(expected.map(({ key }) => key))
  return {
    found: expected.filter(({ key }) => keys.has(key)),
    missed: expected.filter(({ key }) => !keys.has(key)),
    surprises: tasted.filter(({ key }) => !wanted.has(key)),
  }
}
