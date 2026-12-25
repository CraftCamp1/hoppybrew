/**
 * What every ingredient and figure of a batch gives, flavour by flavour.
 *
 * The rules, with where they come from, are in docs/expected-flavours.md. In
 * short: hops by grams in a litre and how much smell survives the boil; malts
 * by their share of the grain and the strength of the beer; yeast by its
 * family and the temperature; everything else by grams in a litre; bitterness
 * against gravity. An ingredient we do not know gives nothing and is named.
 */
import { tx } from '@/lib/translate'
import { flavourByKey } from '../index'
import { ADDITIONS, TASTELESS_TYPES } from './additions'
import { FERMENTABLES, caramelByColour, colourInName, kindByColour, type Gives } from './fermentables'
import { HOPS } from './hops'
import { firstMatch, longestMatch, wholeMatch } from './match'
import { YEAST_FAMILIES } from './yeasts'
import type { AdditionInput, Contribution, FermentableInput, FlavourInput, FlavourOrigin, HopInput, YeastInput } from './types'

export interface Contributions {
  list: Contribution[]
  /** Names of ingredients that gave nothing because we do not know them. */
  unknown: string[]
  /** The clean yeast, when every yeast in it is one. */
  cleanYeast: string | null
}

const number = (value: number | null | undefined): number | null =>
  typeof value === 'number' && Number.isFinite(value) ? value : null
const LACTOSE = /lactose|milk sugar/
const clamp = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value))
const lower = (text: string | null | undefined) => (text ?? '').trim().toLowerCase()
const entries = (gives: Gives) => Object.entries(gives) as [string, number][]

export const isCider = (input: Pick<FlavourInput, 'beverageType'>): boolean => lower(input.beverageType) === 'cider'

export function contributionsOf(entered: FlavourInput): Contributions {
  const input = rehome(entered)
  const list: Contribution[] = []
  const unknown = new Set<string>()
  const add = (key: string, amount: number, origin: FlavourOrigin, reason: string) => {
    // A fault is never expected, whatever a table says.
    const flavour = flavourByKey(key)
    if (flavour && flavour.verdict !== 'fault' && Number.isFinite(amount) && amount !== 0) list.push({ key, amount, origin, reason })
  }
  const litres = number(input.litres)
  const volume = litres && litres > 0 ? litres : null
  const context: Context = { input, volume, add, unknown: (name) => name.trim() && unknown.add(name.trim()) }

  hopAroma(context)
  bitterness(context)
  if (isCider(input)) must(context)
  else grain(context)
  const cleanYeast = yeast(context)
  additions(context)
  if (isCider(input)) ciderFinish(context)
  else beerBody(context)
  const abv = number(input.abv)
  if (abv !== null) add('warming', step(abv, [7, 8.5, 11]), 'body', tx('The alcohol is high enough to feel'))
  return { list, unknown: [...unknown], cleanYeast }
}

// --- In the wrong list ---------------------------------------------------------------

/** Is an addition known at all? */
const knowsAddition = (row: AdditionInput): boolean =>
  TASTELESS_TYPES.has(lower(row.type)) || CULTURE.test(lower(row.name)) || LACTOSE.test(lower(row.name)) || sweetenerFactor(lower(row.name)) !== null || firstMatch(ADDITIONS, row.name) !== null

/**
 * Move an ingredient that its own list does not know to the list that does:
 * lactose entered as a hop, a hop entered as an addition. Only when the whole
 * name fits, so an unknown hop does not become a fruit for sharing its name.
 */
export function rehome(input: FlavourInput): FlavourInput {
  const out: FlavourInput = { ...input, fermentables: [], hops: [], yeasts: [], additions: [] }
  const move = (name: string, grams: number | null, more: { use?: string | null; minutes?: number | null } = {}): boolean => {
    if (wholeMatch(HOPS, name)) out.hops.push({ name, grams: grams ?? 0, ...more })
    else if (wholeMatch(FERMENTABLES, name)) out.fermentables.push({ name, amount: (grams ?? 0) / 1000 })
    else if (wholeMatch(ADDITIONS, name)) out.additions.push({ name, grams, ...more })
    else if (wholeMatch(YEAST_FAMILIES, name)) out.yeasts.push({ name })
    else return false
    return true
  }
  for (const row of input.hops) if (longestMatch(HOPS, row.name) || !move(row.name, row.grams, { use: row.use, minutes: row.minutes })) out.hops.push(row)
  for (const row of input.additions) if (knowsAddition(row) || !move(row.name, number(row.grams), { use: row.use, minutes: row.minutes })) out.additions.push(row)
  for (const row of input.yeasts) if (firstMatch(YEAST_FAMILIES, yeastText(row)) || !move(row.name, null)) out.yeasts.push(row)
  for (const row of input.fermentables) {
    const known = row.litres || kindOf(row) !== null || firstMatch(ADDITIONS, row.name) !== null || sweetenerFactor(lower(row.name)) !== null
    if (known || !move(row.name, row.amount * 1000)) out.fermentables.push(row)
  }
  return out
}

interface Context {
  input: FlavourInput
  volume: number | null
  add: (key: string, amount: number, origin: FlavourOrigin, reason: string) => void
  unknown: (name: string) => void
}

/** A figure as an amount: in the middle of a hint, clear or strong; 0 below them. */
function step(value: number, [hint, clear, strong]: readonly [number, number, number]): number {
  if (value >= strong) return 7
  if (value >= clear) return 3
  return value >= hint ? 1 : 0
}

// --- Hops -----------------------------------------------------------------------

/** More dry hops than this many grams in a litre hardly smell stronger. */
const HOP_CEILING = 8

type HopMoment = 'dry' | 'after' | 'boil' | 'mash'

function hopMoment(hop: HopInput): HopMoment {
  const use = lower(hop.use)
  if (/dry|primary|secondary|ferment|keg|bottling/.test(use)) return 'dry'
  if (/whirlpool|hop ?stand|aroma|flame ?out|steep/.test(use)) return 'after'
  if (/mash|first wort|fwh/.test(use)) return 'mash'
  return 'boil'
}

/**
 * How much of a hop's smell reaches the glass. Boiling drives the oils off:
 * about half is gone after ten minutes, and past three quarters of an hour
 * there is nothing left to speak of.
 */
export function hopSurvival(hop: HopInput): number {
  const moment = hopMoment(hop)
  if (moment === 'dry') return 1
  if (moment === 'after') return 0.6
  if (moment === 'mash') return 0.05
  const minutes = number(hop.minutes)
  // An addition without a time could be at any moment, and most are for bitterness.
  if (minutes === null || minutes >= 45) return 0
  return 0.6 * Math.exp(-Math.max(0, minutes) / 15)
}

/** "Citra, a lot of it, added after the boil": what there is to say, with commas. */
const said = (...parts: string[]) => parts.filter(Boolean).join(', ')

function hopWhen(hop: HopInput): string {
  const moment = hopMoment(hop)
  const minutes = number(hop.minutes) ?? 60
  if (moment === 'dry') return tx('added cold, as a dry hop')
  if (moment === 'after') return tx('added after the boil')
  if (moment === 'mash') return tx('added before the boil')
  if (minutes < 1) return tx('added at the end of the boil')
  if (minutes <= 5) return tx('added in the last minutes of the boil')
  return minutes <= 20 ? tx('added late in the boil') : tx('added early in the boil')
}

function hopAroma({ input, volume, add, unknown }: Context) {
  // One hop added three times is one reason, told by the addition that counts most.
  const doses = new Map<string, { name: string; dose: number; best: number; when: string; gives: Gives }>()
  for (const hop of input.hops) {
    const profile = longestMatch(HOPS, hop.name)
    if (!profile) {
      unknown(hop.name)
      continue
    }
    if (!volume || !(hop.grams > 0)) continue
    const kind = `${lower(hop.name)} ${lower(hop.form)}`
    // An extract is for bitterness; concentrated pellets have about twice the oil; fresh hops are mostly water.
    if (/extract/.test(kind)) continue
    const form = /cryo|lupulin|lupomax|\bln2\b/.test(kind) ? 2 : /\b(wet|fresh|green) hops?\b/.test(kind) ? 0.2 : 1
    const dose = (hop.grams / volume) * hopSurvival(hop) * form
    if (dose <= 0) continue
    const id = profile.aliases[0]
    const seen = doses.get(id)
    if (!seen) doses.set(id, { name: hop.name.trim(), dose, best: dose, when: hopWhen(hop), gives: profile.gives as Gives })
    else {
      seen.dose += dose
      if (dose > seen.best) Object.assign(seen, { best: dose, when: hopWhen(hop) })
    }
  }
  const total = [...doses.values()].reduce((sum, { dose }) => sum + dose, 0)
  const scale = total > HOP_CEILING ? HOP_CEILING / total : 1
  for (const { name, dose, when, gives } of doses.values()) {
    const much = dose >= 1.8 ? tx('a lot of it') : dose < 0.35 ? tx('a little') : ''
    for (const [key, weight] of entries(gives)) add(key, dose * scale * weight, 'hop-aroma', said(name, much, when))
  }
}

/**
 * Bitterness against the sweetness of the wort: 40 IBU is a lot in a small
 * beer and little in a barley wine. Both the figure and the ratio have to be
 * there: a very weak beer is not strongly bitter at 20 IBU.
 */
function bitterness({ input, add }: Context) {
  const ibu = number(input.ibu)
  if (ibu === null) return
  const points = ((number(input.og) ?? 1.05) - 1) * 1000
  if (points <= 0) return
  const ratio = ibu / points
  const amount = Math.min(step(ibu, [8, 23, 40]), step(ratio, [0.15, 0.38, 0.7]))
  const early = [...input.hops].filter((hop) => hopMoment(hop) === 'boil' && (hop.minutes ?? 0) >= 30).sort((a, b) => b.grams - a.grams)[0]
  const who = early ? tx('{0}, boiled for a long time', [early.name.trim()]) : tx('The hops in it')
  const compared = amount >= 6 ? `. ${tx('That is a lot for how strong the beer is')}` : ''
  add('bitter', amount, 'bitterness', who + compared)
}

// --- Malt, sugar and extract ---------------------------------------------------------

const shareWord = (share: number) =>
  share < 3 ? tx('a little of the grain') : share < 10 ? tx('some of the grain') : share < 25 ? tx('a good part of the grain') : share < 55 ? tx('a large part of the grain') : tx('most of the grain')

/** What a grain is made of, by name or by colour, or null when we cannot tell. */
function kindOf(row: FermentableInput): { gives: Gives; cap?: number; byColour?: true } | null {
  const colour = number(row.colour)
  const kind = firstMatch(FERMENTABLES, row.name)
  if (kind) {
    const gives = kind.gives === 'caramel by colour' ? caramelByColour(colour || colourInName(row.name)) : kind.gives
    return { gives, cap: kind.cap }
  }
  // Only a grain can be judged by its colour: a dark sugar or a fruit cannot.
  return colour && /grain|malt/.test(lower(row.type)) ? { gives: kindByColour(colour), byColour: true } : null
}

function grain(context: Context) {
  const { input, volume, add, unknown } = context
  const weighed = input.fermentables.filter((row) => !row.litres && row.amount > 0)
  const isGrain = (row: FermentableInput) => kindOf(row) !== null
  // Fruit and spices sometimes sit in this list. They are no part of the grain.
  const grist = weighed.filter((row) => isGrain(row) || !firstMatch(ADDITIONS, row.name))
  const total = grist.reduce((sum, row) => sum + row.amount, 0)
  // The same malt is stronger in a strong beer: more of it in every glass.
  const og = number(input.og)
  const strength = og && og > 1 ? clamp((og - 1) / 0.05, 0.7, 1.6) : 1

  // Two additions of one malt are one share.
  const rows = new Map<string, FermentableInput>()
  for (const row of grist) {
    const id = `${lower(row.name)}|${row.colour ?? ''}`
    const seen = rows.get(id)
    rows.set(id, seen ? { ...seen, amount: seen.amount + row.amount } : { ...row })
  }
  for (const row of rows.values()) {
    const kind = kindOf(row)
    if (!kind) {
      unknown(row.name)
      continue
    }
    const share = (row.amount / total) * 100
    const counted = Math.min(share, kind.cap ?? 100)
    const reason = said(row.name.trim(), shareWord(share), kind.byColour ? tx('judged by its colour') : '')
    for (const [key, weight] of entries(kind.gives)) add(key, counted * weight * strength, 'malt', reason)
    if (LACTOSE.test(lower(row.name)) && volume) lactose(add, (row.amount * 1000) / volume, row.name)
  }
  for (const row of input.fermentables) {
    if (row.amount > 0 && !grist.includes(row)) fruit(context, row)
  }
}

/** Milk sugar: the yeast leaves it, so it is sweet and thick by weight in the beer. */
function lactose(add: Context['add'], gramsPerLitre: number, name: string) {
  const reason = tx('{0}, a sugar the yeast cannot eat', [name.trim()])
  add('sticky-sweet', gramsPerLitre * 0.1, 'body', reason)
  add('silky', gramsPerLitre * 0.08, 'body', reason)
}

/** Fruit or juice in the list of fermentables, by weight; a juice weighs about as much as water. */
function fruit({ volume, add, unknown }: Context, row: FermentableInput) {
  const kind = firstMatch(ADDITIONS, row.name)
  if (!kind) return unknown(row.name)
  if (!volume) return
  for (const [key, weight] of entries(kind.gives)) {
    add(key, ((row.amount * 1000) / volume) * weight, kind.origin ?? 'addition', row.litres ? tx('{0} in the juice', [row.name.trim()]) : tx('{0} in the fermenter', [row.name.trim()]))
  }
}

// --- The must of a cider -----------------------------------------------------------------

const COOKING_APPLE = /cooking|bramley|granny smith|sharp|crab/
const CIDER_APPLE = /cider apple|bittersweet|bittersharp|dabinett|kingston black|yarlington|tannic/
/** How much juice a litre of concentrate stands for, and what a litre of it weighs. */
const CONCENTRATE = { juice: 6, kgPerLitre: 1.35 }

function must(context: Context) {
  const { input, volume, add, unknown } = context
  const sweet = ciderSweetness(input, volume)
  for (const row of input.fermentables) {
    if (!(row.amount > 0) || !volume) continue
    const name = lower(row.name)
    const named = row.name.trim()
    const concentrate = /concentrate/.test(name)
    const asJuice = concentrate ? (row.litres ? row.amount : row.amount / CONCENTRATE.kgPerLitre) * CONCENTRATE.juice : row.amount
    const share = Math.min(1, asJuice / volume)
    const apple = /apple|cider|dabinett|kingston black|bramley|granny smith|eple|æble|apfel/.test(name)
    if ((row.litres || concentrate) && /\bpears?\b|perry/.test(name)) {
      add('perry', 6.5 * share, 'fruit', tx('{0}, the fruit it is made from', [named]))
    } else if ((row.litres || concentrate) && apple) {
      if (row.afterFermentation) {
        add('fresh-apple', 30 * share, 'fruit', tx('{0}, added after the yeast was done', [named]))
        continue
      }
      // Fermenting to dry takes much of the apple with the sugar; sweetness hides the acid.
      add('fresh-apple', (sweet < 1 ? 1.5 : 2.6) * share, 'fruit', sweet < 1 ? tx('{0}. A dry cider keeps only some of the apple', [named]) : tx('{0}, with some sweetness left', [named]))
      add('sharp-apple', 2.4 * share * (COOKING_APPLE.test(name) ? 2 : CIDER_APPLE.test(name) ? 0.4 : 1) * (sweet >= 2 ? 0.45 : 1), 'fruit', tx('The natural acid in {0}', [lowerFirst(named)]))
      if (CIDER_APPLE.test(name)) add('apple-skin', 3.5 * share, 'fruit', tx('{0}: cider apples have a lot of tannin', [named]))
      if (concentrate) add('baked-apple', 1 * share, 'fruit', tx('{0}, which was heated to thicken it', [named]))
    } else if (row.litres) {
      fruit(context, row)
    } else if (LACTOSE.test(name)) {
      lactose(add, (row.amount * 1000) / volume, row.name)
    } else if (!sweetenerFactor(name)) {
      const kind = firstMatch(FERMENTABLES, row.name)
      // 200 g in a litre is what a beer's whole grain bill weighs: the same scale.
      if (kind && typeof kind.gives !== 'string') {
        const reason = row.afterFermentation ? tx('{0}, added after the yeast was done', [named]) : tx('{0}, fermented with the juice', [named])
        for (const [key, weight] of entries(kind.gives)) add(key, ((row.amount * 1000) / volume / 2) * weight * (row.afterFermentation ? 2 : 1), 'addition', reason)
      } else if (kind || firstMatch(ADDITIONS, row.name)) fruit(context, row)
      else unknown(row.name)
    }
  }
}

const lowerFirst = (text: string) => text.charAt(0).toLowerCase() + text.slice(1)

/** Sweet to the tongue but not to the yeast: how sweet, sugar being 1. Null for anything else. */
function sweetenerFactor(name: string): number | null {
  const found = [['erythritol', 0.65], ['xylitol', 1], ['sorbitol', 0.6], ['stevia', 200], ['steviol', 200], ['sucralose', 600], ['saccharin', 300], ['aspartame', 180]].find(([word]) =>
    name.includes(word as string)
  )
  return found ? (found[1] as number) : null
}

/** Grams of sugar in a litre that a cider tastes of, from its gravity and its sweeteners. */
function ciderSugar(input: FlavourInput, volume: number | null): number | null {
  const fg = number(input.fg)
  let solids = 0
  let sweetness = 0
  for (const row of [...input.fermentables.filter((entry) => !entry.litres).map((entry) => ({ name: entry.name, grams: entry.amount * 1000 })), ...input.additions]) {
    const factor = sweetenerFactor(lower(row.name))
    if (!factor || !volume || !row.grams) continue
    solids += row.grams / volume
    sweetness += (row.grams / volume) * factor
  }
  // Juice and sugar that went in after that gravity was taken; a litre of juice holds about 105 g.
  const added = input.fgBeforeSweetening && volume
    ? input.fermentables
        .filter((row) => row.afterFermentation && !sweetenerFactor(lower(row.name)))
        .reduce((sum, row) => sum + (row.litres ? row.amount * 105 : row.amount * 1000) / volume, 0)
    : 0
  if (fg === null) return sweetness + added || null
  // A thousandth of gravity is about 2.6 g of sugar in a litre. What a sweetener weighs is in the gravity too.
  const residual = (fg - 1) * 2600 - (input.fgBeforeSweetening ? 0 : solids)
  return Math.max(0, residual) + sweetness + added
}

/** 0 dry, 1 a little sweet, 2 clearly, 3 very. 0 too when the gravity is not known. */
function ciderSweetness(input: FlavourInput, volume: number | null): number {
  const sugar = ciderSugar(input, volume) ?? 0
  return sugar >= 57 ? 3 : sugar >= 35 ? 2 : sugar >= 20 ? 1 : 0
}

function ciderFinish({ input, volume, add }: Context) {
  const sugar = ciderSugar(input, volume)
  if (sugar === null) return
  const sweetener = input.fermentables.some((row) => row.afterFermentation || sweetenerFactor(lower(row.name)))
  add('sticky-sweet', step(sugar, [20, 35, 57]), 'body', sweetener ? tx('It is sweetened after fermentation') : tx('Some sugar is left in it'))
  // Down to 1.002 is what a judge calls dry.
  add('crisp', sugar <= 5.3 ? 7 : sugar <= 10.5 ? 3 : sugar <= 16 ? 1 : 0, 'body', tx('The yeast leaves almost no sugar'))
}

// --- Yeast -----------------------------------------------------------------------------------

const yeastText = (row: YeastInput) => [row.name, row.productId, row.laboratory].filter(Boolean).join(' ')

function madeBy(name: string, how: 'cool' | 'warm', times: number): string {
  if (times === 1) return tx('{0} makes it', [name])
  if (how === 'cool') {
    return times > 1
      ? tx('{0} makes it. A cool fermentation gives more of it', [name])
      : tx('{0} makes it. A cool fermentation gives less of it', [name])
  }
  return times > 1
    ? tx('{0} makes it. A warm fermentation gives more of it', [name])
    : tx('{0} makes it. A warm fermentation gives less of it', [name])
}

function yeast({ input, add, unknown }: Context): string | null {
  const temperature = number(input.fermentationTemperature)
  let clean: string | null = null
  let other = false
  for (const row of input.yeasts) {
    const name = row.name.trim()
    // The code first: a lab's own number says more than the name somebody typed.
    const family = firstMatch(YEAST_FAMILIES, yeastText(row))
    if (!family) {
      unknown(name)
      other = true
      continue
    }
    if (family.clean) clean = clean ?? name
    else other = true
    const cool = temperature !== null && family.cool && temperature < family.cool.below ? family.cool.times : null
    const warm = temperature !== null && family.warm && temperature > family.warm.above ? family.warm.times : null
    for (const [key, amount] of entries(family.gives)) {
      const times = cool?.[key] ?? warm?.[key] ?? 1
      add(key, amount * times, 'yeast', madeBy(name, cool ? 'cool' : 'warm', times))
    }
    if (family.whenWarm && temperature !== null && temperature > family.whenWarm.above) {
      for (const [key, amount] of entries(family.whenWarm.gives)) add(key, amount, 'yeast', tx('{0}, fermented warm', [name]))
    }
  }
  return other ? null : clean
}

// --- Spices, fruit, wood ------------------------------------------------------------------------

/** A culture of bacteria sours the whole batch, however little of it goes in. */
const CULTURE = /lacto(bacillus|\b)|souring culture|sour pitch|yogh?urt/

function additions({ input, volume, add, unknown }: Context) {
  for (const row of input.additions) {
    const name = row.name.trim()
    if (!name) continue
    if (CULTURE.test(lower(name))) {
      add('tart', 7, 'addition', tx('{0} turns sugar into lactic acid', [name]))
      continue
    }
    if (TASTELESS_TYPES.has(lower(row.type)) || sweetenerFactor(lower(name))) continue
    if (LACTOSE.test(lower(name))) {
      if (volume && row.grams) lactose(add, row.grams / volume, name)
      continue
    }
    const kind = firstMatch(ADDITIONS, name)
    if (!kind) {
      unknown(name)
      continue
    }
    const grams = number(row.grams)
    const mash = lower(row.use) === 'mash' ? 0.3 : 1
    for (const [key, weight] of entries(kind.gives)) {
      // No amount we can read: it is in there, and that is all we know.
      if (!volume || !grams) add(key, 1, kind.origin ?? 'addition', tx('{0}. The recipe does not say how much, so this counts as a little', [name]))
      else {
        const amount = (grams / volume) * weight * mash
        add(key, amount, kind.origin ?? 'addition', said(name, amount >= 6 ? tx('a lot of it') : amount >= 2 ? tx('a good amount') : tx('a little')))
      }
    }
  }
}

// --- Body and finish of a beer --------------------------------------------------------------------

function beerBody({ input, add }: Context) {
  const og = number(input.og)
  const fg = number(input.fg)
  if (fg === null || fg < 0.97) return
  const ratio = og && og > 1 && number(input.ibu) !== null ? (input.ibu as number) / ((og - 1) * 1000) : 0
  // Little sugar left tastes dry, and bitterness makes it drier.
  const dryness = (fg <= 1.0035 ? 6 : fg <= 1.0075 ? 2.6 : fg <= 1.0105 ? 1 : 0) + (fg <= 1.0105 && ratio >= 0.5 ? 1.2 : 0)
  add('crisp', dryness, 'body', ratio >= 0.5 ? tx('The yeast leaves little sugar, and the bitterness makes it drier') : tx('The yeast leaves little sugar'))
  add('full', step(fg, [1.014, 1.018, 1.024]), 'body', tx('The yeast leaves some of the malt sugar'))
  if (ratio < 0.6) add('sticky-sweet', step(fg, [1.024, 1.03, 1.038]), 'body', tx('A lot of sugar is left, with little bitterness against it'))
}
