/** "Make it mine" worked out in the browser: amounts, parcels, the version and what to buy. */
import { describe, expect, it } from 'vitest'
import { alphaFactor, fromShelf, onShelf, partAmount, toBuy, yeastAmount } from '@/lib/makeItMine/amounts'
import { deliveryDraft, deliveryLines, deliveryOf, deliveryProblem } from '@/lib/makeItMine/delivery'
import { feeFor, leftOut, packsFor, waysToBuy } from '@/lib/makeItMine/shops'
import type { Choices } from '@/lib/makeItMine/types'
import { draftOf, resolve, saveBody, shoppingOf } from '@/lib/makeItMine/version'
import { amountText, optionText, packsText, stateOf, tooMuch } from '@/lib/makeItMine/words'
import { NOW, examplePlan, offer } from '../fixtures/makeItMine'

const choose = (over: Partial<Choices> = {}): Choices => ({ litres: 20, needs: {}, shops: [1, 2], packs: {}, ...over })
const part = (plan: ReturnType<typeof examplePlan>, need: number, option = 0) => [plan.needs[need], plan.needs[need].options[option].parts[0]] as const
const version = (plan = examplePlan(), choices = choose(), key = 0) => {
  const buying = waysToBuy(plan, choices)[key]?.buying ?? null
  const resolved = resolve(plan, choices, buying)
  return { plan, choices, buying, resolved, draft: draftOf(plan, choices, resolved), shopping: shoppingOf(resolved, buying) }
}

describe('amounts', () => {
  it('follow the size, and the factor of a replacement', () => {
    const plan = examplePlan()
    expect(partAmount(plan, choose({ litres: 40 }), ...part(plan, 0))).toBeCloseTo(8)
    expect(partAmount(plan, choose(), ...part(plan, 1, 1))).toBeCloseTo(0.33)
  })

  it('weigh a bittering hop by the alpha of its pack, a late one as it is', () => {
    const plan = examplePlan()
    // 20 g at 12% is 16 g at 15%; the 10 g at five minutes stay.
    expect(partAmount(plan, choose(), ...part(plan, 3), offer(1, { alpha: 15 }))).toBeCloseTo(26)
    expect(alphaFactor({ use: 'Boil', time: 60, alpha: 12 }, 1)).toBe(2.5)
    expect(alphaFactor({ use: 'Dry Hop', time: 4320, alpha: 12 }, 6)).toBe(1)
  })

  it('work the yeast out from the size', () => {
    const plan = examplePlan()
    const abbey = plan.groups['yeast:abbey']
    expect(yeastAmount(choose(), plan.needs[4], abbey, false)).toBeCloseTo(12)
    expect(yeastAmount(choose(), plan.needs[4], { ...abbey, temp_high: 14 }, false)).toBeCloseTo(20)
    expect(yeastAmount(choose({ litres: 50 }), plan.needs[4], abbey, true)).toBe(2)
  })

  it('buy the full amount until the brewer takes some from the shelf', () => {
    const plan = examplePlan()
    const [need, malt] = part(plan, 0)
    expect(toBuy(plan, choose(), need, malt)).toBe(4)
    const taken = fromShelf(plan, choose(), need, need.options[0])!
    expect(taken).toEqual({ option: 'same', shelf: { 'fermentable:pilsner': 1.5 } })
    const choices = choose({ needs: { f1: taken } })
    expect(toBuy(plan, choices, need, malt)).toBe(2.5)
    expect(onShelf(plan, choices, 'fermentable:pilsner')).toBe(0)
    expect(onShelf(plan, choices, 'fermentable:pilsner', 'f1')).toBe(1.5)
    expect(fromShelf(plan, choose(), plan.needs[1], plan.needs[1].options[0])).toBeNull()
  })
})

describe('packs and parcels', () => {
  it('buys whole packs, and tenths of a kilo of what is weighed out', () => {
    expect(packsFor(offer(1), 3.2)).toBe(4)
    // 20 g short of 3 kg is still 3 kg.
    expect(packsFor(offer(1), 3.02)).toBe(3)
    expect(packsFor(offer(1, { loose: true }), 3.21)).toBe(3.3)
    expect(packsFor(offer(1), null)).toBe(1)
    expect(packsFor(offer(1), 0)).toBe(0)
  })

  it('splits what is too heavy, and knows when delivery is free or unknown', () => {
    const [first, second, third] = examplePlan().shops
    expect(feeFor(first, 4, 4, 20)).toEqual({ count: 1, fee: 4 })
    expect(feeFor(first, 12, 12, 40)).toEqual({ count: 2, fee: 10 })
    expect(feeFor(first, 12, 12, 100)).toEqual({ count: 2, fee: 0 })
    expect(feeFor(second, 300, 300, 40)).toEqual({ count: 1, fee: 6 })
    expect(feeFor({ ...second, delivery: { ...second.delivery!, malt_max_kg: 8 } }, 12, 11, 40)).toEqual({ count: 2, fee: 12 })
    expect(feeFor(third, 4, 4, 20)).toEqual({ count: 1, fee: null })
  })

  it('keeps the original where it can, and offers one shop and the lowest price beside it', () => {
    const ways = waysToBuy(examplePlan(), choose())
    expect(ways.map(({ key }) => key)).toEqual(['like', 'one'])
    const [like, one] = ways.map(({ buying }) => buying)
    expect(like.picked.f2).toBe('same')
    expect(like.parcels.map(({ shop }) => shop.id)).toEqual([1, 2])
    expect(one.picked.f2).toBe('caramel-dark')
    // 4 malts, a caramel, a hop, 2 yeasts: 8 + 2.80 + 3.50 + 8, in a parcel of more than 5 kg.
    expect(one).toMatchObject({ goods: 22.3, fee: 5, sum: 27.3, missing: [], unknownFee: false })
  })

  it('names what no shop has, and never the sugar', () => {
    const [{ buying }] = waysToBuy(examplePlan(), choose({ shops: [2] }))
    expect(buying.missing).toEqual(['h1', 'y1'])
    expect(waysToBuy(examplePlan(), choose({ shops: [] }))[0].buying.parcels).toEqual([])
  })

  it('uses old stock only for the lowest price', () => {
    const plan = examplePlan()
    plan.groups['hop:magnum'].offers.push(offer(1, { name: 'Magnum 2022', pack: 50, weight_kg: 0.05, price: 1, old: true, harvest_year: 2022 }))
    const ways = waysToBuy(plan, choose({ shops: [1] }))
    expect(ways.map(({ key, buying }) => [key, buying.old])).toEqual([['like', 0], ['cheap', 1]])
  })

  it('says why a shop is left out', () => {
    const plan = examplePlan()
    const [first, , third] = plan.shops
    expect(leftOut(plan, first, null, NOW)).toBeNull()
    expect(leftOut(plan, third, null, NOW)).toBe('Its delivery prices are not entered')
    expect(leftOut(plan, { ...first, prices_from: null }, null, NOW)).toBe('Its prices were never read')
    expect(leftOut(plan, { ...first, country_code: 'SK', delivers_to: ['SK'] }, 'AT', NOW)).toBe('Does not deliver to you')
    expect(leftOut(plan, { ...first, country_code: 'SK', delivers_to: null }, 'AT', NOW)).toBeNull()
    expect(leftOut(plan, { ...first, prices_from: '2026-09-01T12:00:00Z' }, null, NOW)).toBe('Its prices are 110 days old')
    for (const group of Object.values(plan.groups)) for (const one of group.offers) one.price = null
    expect(leftOut(plan, first, null, NOW)).toBe('Its prices are not known')
  })
})

describe('the version', () => {
  it('keeps the rows of what stays and rewrites what is replaced', () => {
    const { draft } = version(examplePlan(), choose({ litres: 40, needs: { f2: { option: 'caramel-dark' } } }))
    expect(draft.fermentables[0]).toMatchObject({ name: 'Pilsner Malt', amount: 8, yield_: 80 })
    expect(draft.fermentables[0]).not.toHaveProperty('id')
    expect(draft.fermentables[1]).toMatchObject({ name: 'Dark caramel malt', amount: 0.66, yield_: 80, notes: 'Bought as: Caramel 300 1 kg' })
    // A sugar without a yield would count for nothing.
    expect(draft.fermentables[2]).toMatchObject({ name: 'Table Sugar', yield_: 100 })
    expect(draft.hops.map(({ amount, alpha }) => [amount, alpha])).toEqual([[32, 15], [20, 15]])
    expect(draft.yeasts).toEqual([expect.objectContaining({ form: 'Dry', amount: 24, amount_is_weight: true })])
  })

  it('links the bag when all of it is from the shelf', () => {
    const plan = examplePlan()
    const { draft, resolved } = version(plan, choose({ litres: 5, needs: { f1: { option: 'same', shelf: { 'fermentable:pilsner': 1 } } } }))
    expect(draft.fermentables[0]).toMatchObject({ amount: 1, stock_item_id: 70 })
    expect(stateOf(resolved[0])).toBe('shelf')
  })

  it('lists every pack, a line per delivery, the sugar and what is missing', () => {
    const { shopping, plan, choices, draft } = version(examplePlan(), choose({ shops: [1], needs: { f2: { option: 'same' } } }))
    expect(shopping.map(({ name, quantity, unit }) => [name, quantity, unit])).toEqual([
      ['Pilsner 1 kg', 4, 'pkg'], ['Magnum 50 g', 1, 'pkg'], ['Abbey 11 g', 2, 'pkg'],
      ['Delivery from Example Homebrew Shop', 1, null], ['Special B', 0.3, 'kg'], ['Table Sugar', 0.4, 'kg'],
    ])
    expect(shopping.at(-1)!.notes).toBe('From the supermarket.')
    expect(saveBody(plan, { ...choices, litres: 40 }, draft, shopping, ' Mine ', 3)).toMatchObject({ name: 'Mine', batch_size: 40, boil_size: 50, equipment_id: 3 })
  })
})

describe('the words', () => {
  it('say amounts the way they are weighed', () => {
    expect([amountText(0.33, 'kg'), amountText(3.071, 'kg'), amountText(5.55, 'g'), amountText(1, 'pkg'), amountText(null, 'g')]).toEqual(['330 g', '3.07 kg', '5.5 g', '1 pack', ''])
    expect(packsText({ offer: offer(1), packs: 3 }, 'kg')).toBe('3 × 1 kg')
    expect(packsText({ offer: offer(1, { loose: true }), packs: 3.3 }, 'kg')).toBe('3.3 kg')
  })

  it('say where each line comes from', () => {
    expect(version().resolved.map(stateOf)).toEqual(['same', 'same', 'grocery', 'same', 'same'])
    expect(version(examplePlan(), choose(), 1).resolved.map(stateOf)).toEqual(['same', 'close', 'grocery', 'same', 'same'])
    expect(version(examplePlan(), choose({ shops: [2] })).resolved.map(stateOf)).toEqual(['same', 'same', 'grocery', 'missing', 'missing'])
    const plan = examplePlan()
    expect(optionText(plan, [1], plan.needs[1].options[0], 'Special B')).toBe('Special B, not in your shops')
    expect(optionText(plan, [1], plan.needs[1].options[1], 'Special B')).toBe('Dark caramel malt, close')
  })

  it('warn when a replacement is too much of the malt', () => {
    expect(tooMuch(version(examplePlan(), choose(), 1).resolved)).toEqual(['Dark caramel malt is 7% of the malt. More than 5% is a lot.'])
    expect(tooMuch(version().resolved)).toEqual([])
  })
})

describe('delivery prices', () => {
  const rows = (...pairs: [string, string][]) => ({ rows: pairs.map(([weight, price]) => ({ weight, price })), freeFrom: '', maltMax: '' })

  it('go in and out as they were', () => {
    const [{ delivery }] = examplePlan().shops
    expect(deliveryOf(deliveryDraft(delivery))).toEqual(delivery)
    expect(deliveryOf(deliveryDraft(null))).toBeNull()
    expect(deliveryOf(rows(['', '9,90'], ['5', '4']))).toEqual({ tiers: [{ up_to_kg: 5, price: 4 }, { up_to_kg: null, price: 9.9 }], free_from: null, malt_max_kg: null })
  })

  it('say what is wrong', () => {
    expect(deliveryProblem(rows(['', '']))).toBeNull()
    expect(deliveryProblem(rows(['5', '']))).toBe('A weight has no price.')
    expect(deliveryProblem(rows(['0', '4']))).toBe('A weight must be more than 0 kg.')
    expect(deliveryProblem(rows(['5', '4'], ['5.0', '6']))).toBe('Two prices have the same weight.')
    expect(deliveryProblem(rows(['', '4'], ['', '6']))).toBe('Only one price can be without a weight.')
    expect(deliveryProblem({ ...rows(['', '']), freeFrom: '50' })).toBe('Enter what a parcel costs too.')
    expect(deliveryProblem({ ...rows(['', '4']), maltMax: 'eight' })).toBe('Leave a box empty, or type a number above 0.')
  })

  it('read as lines', () => {
    const money = (value: number) => `€${value.toFixed(2)}`
    expect(deliveryLines({ tiers: [{ up_to_kg: 5, price: 4 }, { up_to_kg: null, price: 7 }], free_from: 100, malt_max_kg: 8 }, money)).toEqual([
      'Up to 5 kg: €4.00', 'Heavier: €7.00', 'Free from €100.00', 'At most 8 kg of malt in a parcel',
    ])
    expect(deliveryLines({ tiers: [{ up_to_kg: null, price: 7 }], free_from: null, malt_max_kg: null }, money)).toEqual(['€7.00 a parcel'])
  })
})
