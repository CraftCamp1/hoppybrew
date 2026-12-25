/** What a shop charges for a parcel: as it is typed, stored and said. */
import type { Delivery } from './types'
import { tx } from '@/lib/translate'

/** One price as typed. No weight is "any heavier parcel". */
export interface DeliveryRow {
  weight: string
  price: string
}

export interface DeliveryDraft {
  rows: DeliveryRow[]
  freeFrom: string
  maltMax: string
}

const shown = (value: number | null | undefined) => (value === null || value === undefined ? '' : String(value))

const numberIn = (typed: string): number | null => {
  const text = typed.trim().replace(',', '.')
  const value = Number(text)
  return text !== '' && Number.isFinite(value) && value >= 0 ? value : null
}

export const deliveryDraft = (delivery: Delivery | null | undefined): DeliveryDraft => ({
  rows: delivery?.tiers.map((tier) => ({ weight: shown(tier.up_to_kg), price: shown(tier.price) })) ?? [{ weight: '', price: '' }],
  freeFrom: shown(delivery?.free_from),
  maltMax: shown(delivery?.malt_max_kg),
})

/** What is wrong with it, or null. */
export function deliveryProblem({ rows, freeFrom, maltMax }: DeliveryDraft): string | null {
  const used = rows.filter((row) => row.weight.trim() || row.price.trim())
  if (used.some((row) => numberIn(row.price) === null)) return tx('A weight has no price.')
  if (used.some((row) => row.weight.trim() && !numberIn(row.weight))) return tx('A weight must be more than 0 kg.')
  const weights = used.map((row) => numberIn(row.weight))
  if (new Set(weights).size !== weights.length) {
    return weights.filter((weight) => weight === null).length > 1 ? tx('Only one price can be without a weight.') : tx('Two prices have the same weight.')
  }
  if ([freeFrom, maltMax].some((text) => text.trim() && !numberIn(text))) return tx('Leave a box empty, or type a number above 0.')
  if (!used.length && (freeFrom.trim() || maltMax.trim())) return tx('Enter what a parcel costs too.')
  return null
}

/** What to store; null when nothing is entered. Only for a draft without a problem. */
export function deliveryOf({ rows, freeFrom, maltMax }: DeliveryDraft): Delivery | null {
  const tiers = rows
    .flatMap((row) => {
      const price = numberIn(row.price)
      return price === null ? [] : [{ up_to_kg: numberIn(row.weight), price }]
    })
    .sort((a, b) => (a.up_to_kg ?? Infinity) - (b.up_to_kg ?? Infinity))
  return tiers.length ? { tiers, free_from: numberIn(freeFrom), malt_max_kg: numberIn(maltMax) } : null
}

/** "up to 10 kg €5.40", "heavier €7.50", "free from €250.00": one line each. */
export function deliveryLines(delivery: Delivery, money: (value: number) => string): string[] {
  const { tiers, free_from, malt_max_kg } = delivery
  return [
    ...tiers.map(({ up_to_kg, price }) =>
      up_to_kg !== null ? tx('Up to {0} kg: {1}', [up_to_kg, money(price)]) : tiers.length > 1 ? tx('Heavier: {0}', [money(price)]) : tx('{0} a parcel', [money(price)])),
    ...(free_from !== null ? [tx('Free from {0}', [money(free_from)])] : []),
    ...(malt_max_kg !== null ? [tx('At most {0} kg of malt in a parcel', [malt_max_kg])] : []),
  ]
}
