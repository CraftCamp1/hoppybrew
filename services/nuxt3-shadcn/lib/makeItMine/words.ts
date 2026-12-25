/** The words of the page: amounts, packs and what a line is. */
import { shelfUnit } from './amounts'
import type { Resolved } from './version'
import { plainName } from './version'
import type { BuyLine } from './shops'
import type { Fit, MakeItMinePlan, PlanGroup, PlanOffer, PlanOption } from './types'
import { tx } from '@/lib/translate'

const trimmed = (value: number, digits: number) => String(Number(value.toFixed(digits)))

/** "3.07 kg", "310 g", "58 g": the way it is weighed. */
export function amountText(amount: number | null, unit: string): string {
  if (amount === null) return ''
  if (unit === 'kg') return amount < 1 ? `${trimmed(amount * 1000, 0)} g` : tx('{0} kg', [trimmed(amount, 2)])
  if (unit === 'pkg') return `${trimmed(amount, 1)} ${amount === 1 ? tx('pack') : tx('packs')}`
  return `${trimmed(amount, amount < 10 ? 1 : 0)} ${unit}`
}

export const usedText = (group: PlanGroup, amount: number | null, liquid: boolean): string => amountText(amount, liquid ? 'pkg' : group.unit)
export const shelfText = (group: PlanGroup, amount: number): string => amountText(amount, shelfUnit(group))

/** "3 × 1 kg", or "3.1 kg" of something sold by weight. */
export function packsText({ offer, packs }: Pick<BuyLine, 'offer' | 'packs'>, unit: string): string {
  if (offer.loose) return tx('{0} kg', [trimmed(packs, 1)])
  if (offer.liquid || !offer.pack) return amountText(packs, 'pkg')
  return `${trimmed(packs, 1)} × ${amountText(offer.pack, unit)}`
}

export type LineState = Fit | 'shelf' | 'grocery' | 'missing' | 'old'
export const STATE_WORD: Record<LineState, string> = {
  same: tx('The same'),
  close: tx('Close##alike'),
  makeshift: tx('Makeshift'),
  shelf: tx('From your shelf'),
  grocery: tx('Supermarket'),
  missing: tx('Not in your shops'),
  old: tx('Old stock'),
}
export const STATE_CLASS: Record<LineState, string> = {
  same: 'text-good',
  close: 'text-malt',
  makeshift: 'text-warn',
  shelf: 'text-water',
  grocery: 'text-muted-foreground',
  missing: 'text-bad',
  old: 'text-warn',
}

export function stateOf({ option, parts, missing }: Resolved): LineState {
  if (missing) return 'missing'
  if (parts.some(({ offer }) => offer?.old)) return 'old'
  if (option.fit !== 'same') return option.fit
  if (parts.every(({ offer, shelf }) => !offer && shelf > 0)) return 'shelf'
  return parts.every(({ offer, shelf }) => !offer && shelf === 0) ? 'grocery' : 'same'
}

/** Why an offer is past its best. */
export function oldText(offer: PlanOffer): string {
  if (!offer.old) return ''
  return offer.best_before ? tx('Best before {0}', [offer.best_before.slice(0, 7)]) : tx('Harvest of {0}', [offer.harvest_year])
}

/** An option in the list to choose from: "Pilsner malt, close, you have some". */
export function optionText(plan: MakeItMinePlan, shops: readonly number[], option: PlanOption, name: string): string {
  const groups = option.parts.map(({ group }) => plan.groups[group])
  const words = [option.fit === 'same' ? name : groups.map((group) => plainName(group.name)).join(' + ')]
  if (option.fit !== 'same') words.push(option.fit)
  if (groups.every((group) => group.stock.length)) words.push(tx('you have some'))
  else if (!groups.every((group) => group.grocery || group.offers.some((offer) => offer.in_stock && offer.price !== null && shops.includes(offer.shop_id)))) words.push(tx('not in your shops'))
  return words.join(', ')
}

/** Said when a replacement is more of the grain than it can be. */
export function tooMuch(resolved: readonly Resolved[]): string[] {
  const malts = resolved.filter(({ need }) => need.kind === 'fermentable').flatMap(({ option, parts }) => parts.map((part) => ({ ...part, swapped: option.fit !== 'same' })))
  const total = malts.reduce((sum, { amount }) => sum + (amount ?? 0), 0)
  return malts.flatMap(({ group, amount, swapped }) => {
    const share = total ? ((amount ?? 0) / total) * 100 : 0
    return swapped && group.max_share && share > group.max_share ? [tx('{0} is {1}% of the malt. More than {2}% is a lot.', [plainName(group.name), Math.round(share), group.max_share])] : []
  })
}
