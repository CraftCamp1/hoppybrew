/**
 * How the flavours of a beer or cider change after packaging.
 *
 * It sits between the two steps of `expectedFlavours`: every contribution is
 * made weaker by its origin and its age, a few are added, and then the same
 * words are made of them. The rules and how sure we are of them are in
 * docs/expected-flavours.md: this is a direction, not a measurement.
 *
 * Two clocks, both in days at 20 degrees. Smells break down about half as
 * fast for every 12 degrees colder; going stale halves for every 8. So a
 * fridge helps the hops, and helps more against cardboard.
 */
import { tx } from '@/lib/translate'
import { contributionsOf } from './contributions'
import { FERMENTABLES } from './fermentables'
import { firstMatch } from './match'
import { STRENGTH_FROM, strengthLevel, strengthOf, summarise } from './strength'
import type { Contribution, ExpectedFlavour, FlavourInput, FlavourStrength } from './types'

/** Where the beer is kept. */
export interface Storage {
  celsius: number
  /** Conditioned in the bottle: the yeast in it undoes some of what air does. */
  bottles?: boolean
}

export interface FlavourNote {
  key: string
  /** One plain sentence without its full stop. */
  reason: string
}

/** The beer on one day after packaging. */
export interface AgedFlavours {
  day: number
  expected: ExpectedFlavour[]
  /** Weaker than on the day it was packaged, or gone. The most important first. */
  faded: FlavourNote[]
  /** Stronger than on that day, or new. */
  grown: FlavourNote[]
  /** Faults of a young beer that usually go by themselves. */
  young: FlavourNote[]
  /** What age can bring. A risk: never one of the expected flavours. */
  risks: FlavourNote[]
}

export type BeerKind = 'cider' | 'sour' | 'hoppy' | 'strong' | 'wheat' | 'malty' | 'other'

/** When it is at its best, in days after packaging. */
export interface BestWindow {
  from: number
  /** Null: longer than this forecast goes. */
  to: number | null
}

export interface AgeForecast {
  kind: BeerKind
  best: BestWindow
  at: (day: number) => AgedFlavours
}

/** Six months. Further ahead than this, storage decides more than the recipe. */
export const LAST_DAY = 180

const REFERENCE_CELSIUS = 20
/** Days that count, for days that passed: fewer in the cold. */
const clock = (days: number, celsius: number, halvesEvery: number) => days * 2 ** ((celsius - REFERENCE_CELSIUS) / halvesEvery)
const smellDays = (days: number, storage: Storage) => clock(days, storage.celsius, 12)
const warmDays = (days: number, storage: Storage) => clock(days, storage.celsius, 8)
/** Yeast in the bottle undoes some of it. */
const staleDays = (days: number, storage: Storage) => warmDays(days, storage) * (storage.bottles ? 0.8 : 1)

// --- What fades -----------------------------------------------------------------

/** Smells. Sour, salty, tannin, wood and the taste of malt stay. */
const SMELLS: ReadonlySet<string> = new Set([
  'banana', 'bubblegum', 'ripe-apple', 'peach', 'tropical', 'orange', 'red-fruit', 'berries', 'clove', 'pepper', 'fresh-apple', 'perry', 'coriander',
  'baking-spice', 'grapefruit', 'lemon', 'flowers', 'herbs', 'coffee', 'coconut', 'pine',
])

interface Fade {
  /** Days at 20 degrees until half is left. */
  half: number
  days: (days: number, storage: Storage) => number
  reason: string
}

function fadeOf({ key, origin }: Contribution): Fade | null {
  if (origin === 'hop-aroma') return { half: 45, days: smellDays, reason: tx('The smell of hops goes first') }
  if (origin === 'bitterness') return { half: 360, days: staleDays, reason: tx('Bitterness slowly gets softer') }
  if (!SMELLS.has(key)) return null
  if (origin === 'yeast') return { half: 120, days: smellDays, reason: tx('What the yeast made slowly breaks down') }
  if (origin === 'fruit') return { half: 100, days: smellDays, reason: tx('Fruit tastes less fresh with time') }
  return origin === 'addition' ? { half: 100, days: smellDays, reason: tx('The smell of what was added gets weaker') } : null
}

/**
 * More than this is not tasted as stronger, so it does not take longer to
 * fade either: a huge dry hop is past its best as soon as a big one.
 */
const FULL = STRENGTH_FROM.strong * 1.5

// --- The kind of beer --------------------------------------------------------------

const STRONG_ABV = 8
const WHEAT_SHARE = 0.3

const levelOf = (flavours: readonly { key: string; strength: FlavourStrength }[], key: string) => strengthLevel(flavours.find((flavour) => flavour.key === key)?.strength ?? null)

function kindOfBeer(input: FlavourInput, fresh: readonly ExpectedFlavour[], list: readonly Contribution[]): BeerKind {
  if ((input.beverageType ?? '').trim().toLowerCase() === 'cider') return 'cider'
  if (levelOf(fresh, 'tart') >= 2) return 'sour'
  const most = (keep: (part: Contribution) => boolean) => {
    const sums = new Map<string, number>()
    for (const part of list) if (keep(part)) sums.set(part.key, (sums.get(part.key) ?? 0) + part.amount)
    return Math.max(0, ...sums.values())
  }
  const hops = most((part) => part.origin === 'hop-aroma')
  if (hops >= STRENGTH_FROM.strong) return 'hoppy'
  if ((input.abv ?? 0) >= STRONG_ABV) return 'strong'
  const grain = input.fermentables.filter((row) => !row.litres)
  const wheat = grain.filter((row) => /wheat/.test(firstMatch(FERMENTABLES, row.name)?.aliases[0] ?? ''))
  const weight = (rows: typeof grain) => rows.reduce((sum, row) => sum + row.amount, 0)
  if (grain.length && weight(wheat) / weight(grain) >= WHEAT_SHARE) return 'wheat'
  const malt = most((part) => part.origin === 'malt' && ['caramel', 'toast', 'raisin', 'coffee', 'chocolate'].includes(part.key))
  return malt >= STRENGTH_FROM.clear && malt >= hops ? 'malty' : 'other'
}

/** From, to when kept cold, to when kept warm. Rough on purpose: brewers do not agree on more. */
const BEST: Readonly<Record<BeerKind, readonly [number, number | null, number | null]>> = {
  hoppy: [14, 60, 30],
  wheat: [14, 90, 60],
  other: [21, 120, 60],
  malty: [30, 180, 90],
  strong: [60, null, null],
  sour: [21, null, 180],
  cider: [30, null, 180],
}
/** Up to here a cellar or a fridge; above it a room. */
const COLD_BELOW = 12

function bestWindow(kind: BeerKind, storage: Storage): BestWindow {
  const [from, cold, warm] = BEST[kind]
  // Bottles need about three weeks for their own bubbles.
  return { from: storage.bottles ? Math.max(from, 21) : from, to: storage.celsius <= COLD_BELOW ? cold : warm }
}

// --- What age brings ------------------------------------------------------------------

/** How much ageing adds at most: a hint, or a little more of what is there. */
const MOST_GROWTH = 1.3
/** Stale days before anything of it is tasted. */
const GROWS_AFTER = 20

function growth(kind: BeerKind, dark: boolean, stale: number, before: readonly Contribution[]): Contribution[] {
  if (stale <= GROWS_AFTER || kind === 'sour') return []
  const add = (key: string, by: number, reason: string): Contribution => {
    const grown = MOST_GROWTH * Math.min(1, (stale - GROWS_AFTER) / (by - GROWS_AFTER))
    // Age alone does not make a flavour strong.
    const room = Math.max(0, STRENGTH_FROM.strong - 0.01 - total(before, key))
    return { key, amount: Math.min(grown, room), origin: 'body', reason }
  }
  if (kind === 'cider') return [add('baked-apple', 120, tx('Older cider can taste more of cooked apple'))]
  const malt = add('caramel', 90, tx('The malt tastes sweeter and more like toffee with age'))
  return kind === 'strong' || dark ? [malt, add('raisin', 120, tx('Strong and dark beers get a taste of dried fruit'))] : [malt]
}

function risksOf(kind: BeerKind, dark: boolean, days: number, storage: Storage): FlavourNote[] {
  const stale = staleDays(days, storage)
  const risks: FlavourNote[] = []
  if (kind === 'cider') {
    if (stale >= 60) risks.push({ key: 'sherry', reason: tx('Air slowly does this to cider') })
  } else if (kind === 'strong') {
    if (stale >= 60) risks.push({ key: 'sherry', reason: tx('Air slowly does this to strong beer, and some people like it') })
  } else if (stale >= (kind === 'hoppy' ? 30 : dark || kind === 'sour' ? 80 : 40)) {
    risks.push({ key: 'cardboard', reason: storage.celsius > COLD_BELOW ? tx('Air does this, and faster in a warm place') : tx('Air does this, slowly in the cold') })
  }
  if (storage.bottles && warmDays(days, storage) >= 120) risks.push({ key: 'meaty', reason: tx('Old yeast in a warm bottle breaks down') })
  return risks
}

/** Until then the yeast is still at work and sinking, and the bubbles build up. */
export const YOUNG_DAYS = 21

function youngOf(input: FlavourInput, kind: BeerKind, days: number): FlavourNote[] {
  const young: FlavourNote[] = []
  if (days < YOUNG_DAYS) {
    const reason = tx('The yeast is still cleaning up and sinking')
    // Yeast belongs in the glass of a wheat beer, and an apple taste in a cider.
    if (kind !== 'wheat') young.push({ key: 'yeasty', reason })
    if (kind !== 'cider') young.push({ key: 'green-apple', reason })
  }
  if (days < 60 && (input.abv ?? 0) >= STRONG_ABV) young.push({ key: 'hot-alcohol', reason: tx('Strong beer needs a few months to get soft') })
  return young
}

// --- Together ------------------------------------------------------------------------------

function age(list: readonly Contribution[], days: number, storage: Storage): Contribution[] {
  if (days <= 0) return [...list]
  const totals = new Map<string, number>()
  for (const part of list) totals.set(part.key, (totals.get(part.key) ?? 0) + part.amount)
  return list.map((part) => {
    const fade = fadeOf(part)
    if (!fade) return part
    const total = totals.get(part.key) ?? 0
    return { ...part, amount: part.amount * Math.min(1, FULL / total) * 0.5 ** (fade.days(days, storage) / fade.half) }
  })
}

/** Less than this share is left before it is said to have faded. */
const NOTICED = 0.85

const total = (list: readonly Contribution[], key: string) => list.reduce((sum, part) => (part.key === key ? sum + part.amount : sum), 0)

export function ageForecast(input: FlavourInput, storage: Storage): AgeForecast {
  const from = contributionsOf(input)
  const fresh = summarise(from.list)
  const kind = kindOfBeer(input, fresh, from.list)
  const dark = ['coffee', 'chocolate', 'raisin'].some((key) => levelOf(fresh, key) >= 2)

  const at = (day: number): AgedFlavours => {
    const days = Math.min(LAST_DAY, Math.max(0, day))
    const older = age(from.list, days, storage)
    const added = growth(kind, dark, staleDays(days, storage), older)
    const list = [...older, ...added]
    const expected = summarise(list)
    // Another word, and a real change: one that was close to the edge does not count.
    const faded = fresh
      .filter(({ key, strength }) => {
        const now = total(list, key)
        return strengthLevel(strengthOf(now)) < strengthLevel(strength) && now < Math.min(FULL, total(from.list, key)) * NOTICED
      })
      .map(({ key }) => {
        const main = from.list.filter((part) => part.key === key && fadeOf(part)).sort((a, b) => b.amount - a.amount)[0]
        return { key, reason: fadeOf(main)!.reason }
      })
    const grown = added.filter(({ key }) => levelOf(expected, key) > levelOf(fresh, key)).map(({ key, reason }) => ({ key, reason }))
    return { day: days, expected, faded, grown, young: youngOf(input, kind, days), risks: risksOf(kind, dark, days, storage) }
  }
  return { kind, best: bestWindow(kind, storage), at }
}
