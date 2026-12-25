/**
 * Where to buy it: every combination of up to three shops, delivery included.
 *
 * For each set of shops every ingredient takes its best offer there. A
 * replacement and an extra parcel both count as euros of trouble (`TROUBLE`,
 * `PARCEL_TROUBLE`): the real thing is worth another parcel, unless the brewer
 * asks for the lowest price. Then the parcels are weighed and the sets compared.
 */
import { PACK_SLACK, toBuy } from './amounts'
import type { Choices, Fit, MakeItMinePlan, PlanNeed, PlanOffer, PlanOption, PlanShop } from './types'
import { deliversTo } from '@/lib/shops'
import { tx } from '@/lib/translate'

const MOST_SHOPS = 3
const PARCEL_TROUBLE = 3
/** What a shop with unknown delivery is taken to charge while comparing. Never shown. */
const GUESSED_FEE = 8
const PACKAGING_KG = 0.3
/**
 * What a replacement counts for while comparing, in euros: a lot when the beer
 * should stay what it was, little when the price decides. `loose` is an offer
 * that is not quite the rest of its group.
 */
type Trouble = Record<Fit | 'loose', number>
const LIKE_THE_ORIGINAL: Trouble = { same: 0, loose: 2, close: 15, makeshift: 40 }
const CHEAP: Trouble = { same: 0, loose: 0.6, close: 3, makeshift: 8 }
/** Nobody tastes whose gypsum it was. */
const troubleOf = (need: PlanNeed, trouble: Trouble): Trouble => (need.kind === 'misc' ? CHEAP : trouble)
const IS_MALT = /^fermentable:/

export interface BuyLine {
  offer: PlanOffer
  group: string
  /** The needs it is for; one bag can be for two. */
  needs: string[]
  /** In what the pack is counted in; null when the recipe names no amount. */
  amount: number | null
  /** Packs, or kilograms of something sold by weight. */
  packs: number
  cost: number
}

export interface Parcel {
  shop: PlanShop
  lines: BuyLine[]
  goods: number
  weight: number
  /** More than one when it is too heavy for one. */
  count: number
  /** Null when nobody has entered what the shop charges. */
  fee: number | null
}

export interface Buying {
  parcels: Parcel[]
  /** The option each need got, by its id. A need that is missing has none. */
  picked: Record<string, string>
  /** What nobody in this plan sells, by need id. */
  missing: string[]
  goods: number
  fee: number
  sum: number
  /** Items past their best. */
  old: number
  unknownFee: boolean
}

const cents = (n: number) => Math.round(n * 100) / 100

/** Packs for an amount: whole ones, or tenths of a kilogram when it is sold by weight. */
export function packsFor(offer: PlanOffer, amount: number | null): number {
  if (amount === null) return 1
  if (amount <= 0) return 0
  if (offer.loose) return Math.max(0.1, Math.ceil(amount * 10 - 1e-6) / 10)
  const packs = amount / (offer.pack || amount)
  return Math.max(1, Math.ceil(packs * (1 - PACK_SLACK) - 1e-9))
}

/** What a parcel of this weight costs; null when the shop's prices are not known. */
export function feeFor(shop: PlanShop, weight: number, malt: number, goods: number): { count: number; fee: number | null } {
  const terms = shop.delivery
  if (!terms) return { count: 1, fee: null }
  const heaviest = terms.tiers.some((tier) => tier.up_to_kg === null) ? Infinity : Math.max(...terms.tiers.map((tier) => tier.up_to_kg ?? 0))
  const count = Math.max(1, Math.ceil(weight / heaviest - 1e-9), terms.malt_max_kg ? Math.ceil(malt / terms.malt_max_kg - 1e-9) : 1)
  if (terms.free_from !== null && goods >= terms.free_from) return { count, fee: 0 }
  const each = weight / count
  const tier = terms.tiers.find((one) => one.up_to_kg === null || each <= one.up_to_kg + 1e-9)
  return { count, fee: tier ? cents(tier.price * count) : null }
}

interface Way {
  option: PlanOption
  /** Per part the best offer in each shop; null for a part the shelf or the supermarket covers. */
  parts: ({ group: string; byShop: Map<number, { offer: PlanOffer; amount: number | null; cost: number; rank: number }> } | null)[]
}

const usable = (offer: PlanOffer, shops: ReadonlySet<number>, fresh: boolean) =>
  offer.in_stock && offer.price !== null && shops.has(offer.shop_id) && !(fresh && offer.old) && (offer.loose || !!offer.pack)

function waysFor(plan: MakeItMinePlan, choices: Choices, need: PlanNeed, shops: ReadonlySet<number>, fresh: boolean, trouble: Trouble): Way[] {
  const chosen = choices.needs[need.id]?.option
  return need.options
    .filter((option) => !chosen || option.id === chosen)
    .flatMap((option) => {
      const parts = option.parts.map((part) => {
        if (toBuy(plan, choices, need, part) === 0) return null
        const byShop = new Map<number, { offer: PlanOffer; amount: number | null; cost: number; rank: number }>()
        for (const offer of plan.groups[part.group].offers) {
          if (!usable(offer, shops, fresh)) continue
          const amount = toBuy(plan, choices, need, part, offer)
          const cost = packsFor(offer, amount) * (offer.price as number)
          const rank = cost + (offer.close ? troubleOf(need, trouble).loose : 0)
          if (rank < (byShop.get(offer.shop_id)?.rank ?? Infinity)) byShop.set(offer.shop_id, { offer, amount, cost, rank })
        }
        return !byShop.size && plan.groups[part.group].grocery ? null : { group: part.group, byShop }
      })
      return parts.every((part) => !part || part.byShop.size) ? [{ option, parts }] : []
    })
}

function buyFrom(plan: MakeItMinePlan, choices: Choices, set: readonly PlanShop[], ways: ReadonlyMap<string, Way[]>, trouble: Trouble): (Buying & { rank: number }) | null {
  const picked: Record<string, string> = {}
  const missing: string[] = []
  const lines = new Map<number, BuyLine>()
  let swapped = 0
  for (const need of plan.needs) {
    let best: { rank: number; option: PlanOption; take: { group: string; offer: PlanOffer; amount: number | null }[] } | null = null
    for (const way of ways.get(need.id) ?? []) {
      let rank = troubleOf(need, trouble)[way.option.fit]
      const take: { group: string; offer: PlanOffer; amount: number | null }[] = []
      const complete = way.parts.every((part) => {
        if (!part) return true
        const here = set.flatMap((shop) => part.byShop.get(shop.id) ?? []).sort((a, b) => a.rank - b.rank)[0]
        if (!here) return false
        rank += here.rank
        take.push({ group: part.group, offer: here.offer, amount: here.amount })
        return true
      })
      if (complete && (!best || rank < best.rank)) best = { rank, option: way.option, take }
    }
    if (!best) {
      missing.push(need.id)
      continue
    }
    picked[need.id] = best.option.id
    swapped += troubleOf(need, trouble)[best.option.fit]
    for (const { group, offer, amount } of best.take) {
      const line = lines.get(offer.product_id)
      if (line) {
        line.needs.push(need.id)
        line.amount = line.amount === null || amount === null ? null : line.amount + amount
      } else lines.set(offer.product_id, { offer, group, needs: [need.id], amount, packs: 0, cost: 0 })
    }
  }
  for (const line of lines.values()) {
    line.packs = choices.packs[line.offer.product_id] ?? packsFor(line.offer, line.amount)
    line.cost = cents(line.packs * (line.offer.price as number))
  }
  const parcels: Parcel[] = []
  for (const shop of set) {
    const own = [...lines.values()].filter((line) => line.offer.shop_id === shop.id)
    // Without this shop it is another set, already looked at.
    if (!own.length) return null
    const kilos = (some: BuyLine[]) => some.reduce((sum, line) => sum + line.packs * line.offer.weight_kg, 0)
    const goods = cents(own.reduce((sum, line) => sum + line.cost, 0))
    const weight = kilos(own) + PACKAGING_KG
    parcels.push({ shop, lines: own, goods, weight, ...feeFor(shop, weight, kilos(own.filter((line) => IS_MALT.test(line.group))), goods) })
  }
  const goods = cents(parcels.reduce((sum, parcel) => sum + parcel.goods, 0))
  const fee = cents(parcels.reduce((sum, parcel) => sum + (parcel.fee ?? 0), 0))
  const guessed = parcels.filter((parcel) => parcel.fee === null).length * GUESSED_FEE
  const count = parcels.reduce((sum, parcel) => sum + parcel.count, 0)
  return {
    parcels,
    picked,
    missing,
    goods,
    fee,
    sum: cents(goods + fee),
    old: [...lines.values()].filter((line) => line.offer.old).length,
    unknownFee: guessed > 0,
    rank: goods + fee + guessed + swapped + PARCEL_TROUBLE * count,
  }
}

function* sets<T>(items: readonly T[], most: number, from = 0): Generator<T[]> {
  yield []
  if (!most) return
  for (let i = from; i < items.length; i += 1) for (const rest of sets(items, most - 1, i + 1)) yield [items[i], ...rest]
}

export type BuyingKey = 'like' | 'one' | 'cheap'
export interface BuyingChoice {
  key: BuyingKey
  title: string
  buying: Buying
}

/**
 * Up to three ways to buy it: the closest to the original, all of it from one
 * shop, and the lowest price, with replacements and old stock allowed. A way
 * that is no better than the ones before it at what it is for is left out.
 */
export function waysToBuy(plan: MakeItMinePlan, choices: Choices): BuyingChoice[] {
  const shops = plan.shops.filter((shop) => choices.shops.includes(shop.id))
  const ids = new Set(shops.map((shop) => shop.id))
  type Ranked = Buying & { rank: number }
  const all = (fresh: boolean, trouble: Trouble) => {
    const ways = new Map(plan.needs.map((need) => [need.id, waysFor(plan, choices, need, ids, fresh, trouble)]))
    return [...sets(shops, MOST_SHOPS)].flatMap((set) => buyFrom(plan, choices, set, ways, trouble) ?? [])
  }
  const best = (list: Ranked[]) =>
    list.reduce<Ranked | null>((a, b) => (!a || b.missing.length < a.missing.length || (b.missing.length === a.missing.length && b.rank < a.rank) ? b : a), null)

  const like = all(true, LIKE_THE_ORIGINAL)
  const first = best(like)
  if (!first) return []
  const found: BuyingChoice[] = [{ key: 'like', title: tx('Closest to the original'), buying: first }]
  const single = first.parcels.length > 1 ? best(like.filter((buying) => buying.parcels.length === 1)) : null
  if (single) found.push({ key: 'one', title: tx('One shop'), buying: single })
  const cheap = best(all(false, CHEAP))
  const cheaper = (than: Buying) => cheap!.missing.length < than.missing.length || (cheap!.missing.length === than.missing.length && cheap!.sum < than.sum)
  if (cheap && found.every(({ buying }) => cheaper(buying)))
    found.push({ key: 'cheap', title: tx('Lowest price'), buying: cheap })
  return found
}

const DAY = 86400000
/** Prices older than this are not compared unless the brewer asks. */
export const FRESH_PRICE_DAYS = 60

/** Why a shop is left out until the brewer adds it; null for one that is in. */
export function leftOut(plan: MakeItMinePlan, shop: PlanShop, home: string | null, now: Date = new Date()): string | null {
  if (!deliversTo(shop, home)) return tx('Does not deliver to you')
  const offers = Object.values(plan.groups).flatMap((group) => group.offers.filter((offer) => offer.shop_id === shop.id))
  if (offers.length && offers.every((offer) => offer.price === null)) return tx('Its prices are not known')
  if (!shop.prices_from) return tx('Its prices were never read')
  const days = Math.floor((now.getTime() - new Date(shop.prices_from).getTime()) / DAY)
  if (days > FRESH_PRICE_DAYS) return tx('Its prices are {0} days old', [days])
  return shop.delivery ? null : tx('Its delivery prices are not entered')
}
