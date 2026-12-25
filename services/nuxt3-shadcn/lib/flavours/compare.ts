/**
 * Two beers next to each other: which expected flavours are gone, weaker,
 * stronger, new or kept. For "Make it mine", where the second beer is the
 * brewer's version of the first.
 */
import { strengthLevel } from './expected/strength'
import type { ExpectedFlavour, FlavourStrength } from './expected/types'

export type FlavourChange = 'gone' | 'weaker' | 'stronger' | 'new' | 'kept'

export interface ComparedFlavour {
  key: string
  /** Null when it is not expected there. */
  original: FlavourStrength | null
  yours: FlavourStrength | null
  /** Why it is in the beer it is in; for one that is gone, in the original. */
  reason: string
}

export interface FlavourComparison {
  /** Only the groups with something in them, what was lost first. */
  groups: { change: FlavourChange; flavours: ComparedFlavour[] }[]
  /** How many flavours the original has, and how many are just as strong in the version. */
  of: number
  kept: number
}

const ORDER: readonly FlavourChange[] = ['gone', 'weaker', 'stronger', 'new', 'kept']

export function compareFlavours(original: readonly ExpectedFlavour[], yours: readonly ExpectedFlavour[]): FlavourComparison {
  const before = new Map(original.map((flavour) => [flavour.key, flavour]))
  const after = new Map(yours.map((flavour) => [flavour.key, flavour]))
  const found = new Map<FlavourChange, ComparedFlavour[]>(ORDER.map((change) => [change, []]))
  for (const key of new Set([...before.keys(), ...after.keys()])) {
    const a = before.get(key)
    const b = after.get(key)
    const step = (b ? strengthLevel(b.strength) : 0) - (a ? strengthLevel(a.strength) : 0)
    const change: FlavourChange = !b ? 'gone' : !a ? 'new' : step < 0 ? 'weaker' : step > 0 ? 'stronger' : 'kept'
    found.get(change)!.push({ key, original: a?.strength ?? null, yours: b?.strength ?? null, reason: (b ?? a)?.reasons[0] ?? '' })
  }
  return {
    groups: ORDER.map((change) => ({ change, flavours: found.get(change)! })).filter(({ flavours }) => flavours.length),
    of: original.length,
    kept: found.get('kept')!.length,
  }
}
