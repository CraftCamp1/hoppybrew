/**
 * How much of a replacement goes in the beer.
 *
 * - **Malt and sugar** follow the size and the replacement's factor (a darker
 *   caramel malt needs less).
 * - **Hops** that boil for half an hour or more are there for bitterness, so
 *   their weight follows the alpha acid printed on the pack. Later additions
 *   are for aroma and keep their weight.
 * - **Yeast** is worked out from the size, never from the original's packs: a
 *   sachet and a liquid pack are not the same thing.
 */
import { additionGrams } from '@/lib/flavours/expected/fromRecord'
import type { Choices, MakeItMinePlan, NeedChoice, PlanGroup, PlanNeed, PlanOffer, PlanOption, PlanPart } from './types'

/** One row of the recipe, of any kind. */
export interface Row {
  id?: number
  name?: string | null
  amount?: number | null
  alpha?: number | null
  use?: string | null
  time?: number | null
  [field: string]: unknown
}

const LIST = { fermentable: 'fermentables', hop: 'hops', yeast: 'yeasts', misc: 'miscs' } as const
export type RecipeList = (typeof LIST)[keyof typeof LIST]

export const rowsOf = (plan: MakeItMinePlan, need: PlanNeed): Row[] => {
  const rows = (plan.recipe[LIST[need.kind]] ?? []) as unknown as Row[]
  return rows.filter((row) => need.lines.includes(Number(row.id)))
}

/** A dry yeast sachet; what a shop that names no size sells. */
export const SACHET_G = 11
/** Grams of dry yeast for a litre: makers ask for 0.5 to 0.8, and twice that for a cold lager. */
const DRY_YEAST_G_PER_L = { ale: 0.6, lager: 1 }
const LAGER_BELOW_C = 16
/** One fresh liquid pack, with a starter, for this much. */
const LITRES_PER_LIQUID_PACK = 25

const BITTERING_MINUTES = 30
/** The alpha of a pack changes a weight by this much at most: beyond it, one of the two is wrong. */
const ALPHA_LIMITS = [0.4, 2.5] as const

export const scaleOf = (plan: MakeItMinePlan, choices: Pick<Choices, 'litres'>): number => {
  const from = Number(plan.recipe.batch_size)
  return from > 0 ? choices.litres / from : 1
}

export const isBittering = (row: Row): boolean =>
  /boil|first|fwh|^\s*$/i.test(row.use ?? '') && Number(row.time ?? 0) >= BITTERING_MINUTES

/** Is the part the ingredient the recipe asks for, not a replacement? */
export const isOriginal = (need: PlanNeed, part: PlanPart): boolean => need.options[0].parts[0].group === part.group

/** Times the weight of a hop addition, for a pack that is stronger or weaker. */
export function alphaFactor(row: Row, alpha: number | null): number {
  const asked = Number(row.alpha ?? 0)
  if (!isBittering(row) || !(asked > 0) || !alpha) return 1
  return Math.min(ALPHA_LIMITS[1], Math.max(ALPHA_LIMITS[0], asked / alpha))
}

/** The alpha acid the amounts are for: the pack's, else what is usual for a replacement. */
export const alphaFor = (need: PlanNeed, part: PlanPart, group: PlanGroup, offer?: PlanOffer | null): number | null =>
  offer?.alpha ?? (isOriginal(need, part) ? null : group.alpha)

/** One row's amount in the version, or null when the recipe has none. */
export function rowAmount(plan: MakeItMinePlan, choices: Choices, need: PlanNeed, part: PlanPart, row: Row, offer?: PlanOffer | null): number | null {
  const own = need.kind === 'misc' ? additionGrams(row) : row.amount
  if (own === null || own === undefined || !(Number(own) >= 0)) return null
  const share = choices.needs[need.id]?.share ?? 1
  const strength = need.kind === 'hop' ? alphaFactor(row, alphaFor(need, part, plan.groups[part.group], offer)) : 1
  return Number(own) * scaleOf(plan, choices) * share * part.factor * strength
}

/** Grams of dry yeast, or packs of liquid yeast. */
export function yeastAmount(choices: Choices, need: PlanNeed, group: PlanGroup, liquid: boolean): number {
  const share = choices.needs[need.id]?.share ?? 1
  if (liquid) return Math.max(1, Math.round((choices.litres / LITRES_PER_LIQUID_PACK) * share))
  const lager = group.temp_high !== null && group.temp_high <= LAGER_BELOW_C
  return choices.litres * (lager ? DRY_YEAST_G_PER_L.lager : DRY_YEAST_G_PER_L.ale) * share
}

/** All of one part that goes in the beer, in what the offer counts in. Null: the recipe does not say. */
export function partAmount(plan: MakeItMinePlan, choices: Choices, need: PlanNeed, part: PlanPart, offer?: PlanOffer | null): number | null {
  if (need.kind === 'yeast') return yeastAmount(choices, need, plan.groups[part.group], offer?.liquid ?? false)
  let sum = 0
  for (const row of rowsOf(plan, need)) {
    const amount = rowAmount(plan, choices, need, part, row, offer)
    if (amount === null) return null
    sum += amount
  }
  return sum
}

/** What the brewer takes from the shelf for a part, in what the offer counts in. */
export function shelfAmount(choices: Choices, need: PlanNeed, part: PlanPart, liquid: boolean): number {
  const taken = choices.needs[need.id]?.shelf?.[part.group] ?? 0
  return need.kind === 'yeast' && !liquid ? taken * SACHET_G : taken
}

/** Still to buy, never below nothing; null when the recipe names no amount. */
export function toBuy(plan: MakeItMinePlan, choices: Choices, need: PlanNeed, part: PlanPart, offer?: PlanOffer | null): number | null {
  const shelf = shelfAmount(choices, need, part, offer?.liquid ?? false)
  const amount = partAmount(plan, choices, need, part, offer)
  if (amount === null) return shelf > 0 ? 0 : null
  return Math.max(0, Math.round((amount - shelf) * 1e6) / 1e6)
}

export const optionOf = (need: PlanNeed, id: string | null | undefined): PlanOption => need.options.find((option) => option.id === id) ?? need.options[0]

/** The unit a stock amount has to be in to count: yeast is counted in packs. */
export const shelfUnit = (group: PlanGroup): string => (group.kind === 'yeast' ? 'pkg' : group.unit)

/** What the shelf holds of a group and no other ingredient of this recipe takes. */
export function onShelf(plan: MakeItMinePlan, choices: Choices, group: string, except?: string): number {
  const unit = shelfUnit(plan.groups[group])
  const all = plan.groups[group].stock.filter((item) => item.unit === unit).reduce((sum, item) => sum + item.amount, 0)
  const elsewhere = Object.entries(choices.needs).reduce((sum, [id, choice]) => sum + (id === except ? 0 : choice.shelf?.[group] ?? 0), 0)
  return Math.max(0, all - elsewhere)
}

/** The choice that takes an option from the shelf, as far as it goes; null when there is nothing of it. */
export function fromShelf(plan: MakeItMinePlan, choices: Choices, need: PlanNeed, option: PlanOption): NeedChoice | null {
  const shelf: Record<string, number> = {}
  for (const part of option.parts) {
    const free = onShelf(plan, choices, part.group, need.id)
    const amount = partAmount(plan, choices, need, part)
    const wanted = amount === null ? 0 : need.kind === 'yeast' ? Math.ceil(amount / SACHET_G - PACK_SLACK) : amount
    const taken = Math.min(free, wanted)
    if (taken > 0) shelf[part.group] = Math.round(taken * 1000) / 1000
  }
  return Object.keys(shelf).length ? { ...choices.needs[need.id], option: option.id, shelf } : null
}

/** This much too little in the packs is still enough: nobody opens a second kilo for 30 grams. */
export const PACK_SLACK = 0.03
