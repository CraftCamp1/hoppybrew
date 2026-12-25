/**
 * A small plan as `GET /recipes/{id}/make-it-mine` sends it: 20 litres of a
 * made-up dark ale and three made-up shops. The caramel malt has a
 * replacement, the sugar comes from the supermarket.
 */
import type { MakeItMinePlan, PlanGroup, PlanOffer } from '@/lib/makeItMine/types'

let next = 100
export const offer = (shop: number, over: Partial<PlanOffer> = {}): PlanOffer => ({
  product_id: (next += 1), shop_id: shop, name: `Product ${next}`, url: 'https://shop.example.com/p', pack: 1, price: 3, weight_kg: 1,
  in_stock: true, close: false, loose: false, liquid: false, old: false, best_before: null, harvest_year: null, alpha: null, ebc: null, ...over,
})
const group = (kind: PlanGroup['kind'], key: string, name: string, over: Partial<PlanGroup> = {}): PlanGroup => ({
  kind, key, known: true, name, about: null, unit: kind === 'fermentable' ? 'kg' : 'g', ebc: null, srm: null, extract: kind === 'fermentable' ? 80 : null,
  max_share: null, needs_enzymes: false, grocery: false, alpha: null, attenuation: null, temp_low: null, temp_high: null, offers: [], stock: [], ...over,
})

export const NOW = new Date('2026-12-20T12:00:00Z')

export function examplePlan(): MakeItMinePlan {
  next = 100
  return {
    recipe: {
      id: '7', name: 'Example Dark Ale', type: 'All Grain', batch_size: 20, boil_size: 25, boil_time: 60, efficiency: 75,
      fermentables: [
        { id: 1, name: 'Pilsner Malt', amount: 4, yield_: 80, color: 1.8 },
        { id: 2, name: 'Special B', amount: 0.3, yield_: 65, color: 147 },
        { id: 3, name: 'Table Sugar', amount: 0.4 },
      ],
      hops: [
        { id: 4, name: 'Magnum', amount: 20, alpha: 12, use: 'Boil', time: 60 },
        { id: 5, name: 'Magnum', amount: 10, alpha: 12, use: 'Boil', time: 5 },
      ],
      yeasts: [{ id: 6, name: 'Abbey Ale', amount: 0.05 }],
      miscs: [],
    } as unknown as MakeItMinePlan['recipe'],
    groups: {
      'fermentable:pilsner': group('fermentable', 'pilsner', 'Pilsner malt', {
        srm: 1.8,
        offers: [offer(1, { name: 'Pilsner 1 kg', price: 2 }), offer(2, { name: 'Pilsner 1 kg', price: 2.5 })],
        stock: [{ stock_item_id: 70, name: 'Pilsner', amount: 1.5, unit: 'kg', best_before: null }],
      }),
      'fermentable:special-b': group('fermentable', 'special-b', 'Special B', { srm: 147, offers: [offer(2, { name: 'Special B 500 g', pack: 0.5, weight_kg: 0.5, price: 3 })] }),
      'fermentable:caramel-dark': group('fermentable', 'caramel-dark', 'Dark caramel malt (250-350 EBC)', {
        srm: 120, max_share: 5, offers: [offer(1, { name: 'Caramel 300 1 kg', price: 2.8, ebc: 300 })],
      }),
      'fermentable:sugar': group('fermentable', 'sugar', 'White sugar', { extract: 100, grocery: true }),
      'hop:magnum': group('hop', 'magnum', 'Magnum', {
        alpha: 13, offers: [offer(1, { name: 'Magnum 50 g', pack: 50, weight_kg: 0.05, price: 3.5, alpha: 15 })],
      }),
      'yeast:abbey': group('yeast', 'abbey', 'Abbey yeast', {
        attenuation: 78, temp_low: 17, temp_high: 25, offers: [offer(1, { name: 'Abbey 11 g', pack: 11, weight_kg: 0.02, price: 4 })],
      }),
    },
    needs: [
      { id: 'f1', kind: 'fermentable', name: 'Pilsner Malt', sure: true, lines: [1], options: [{ id: 'same', fit: 'same', note: null, parts: [{ group: 'fermentable:pilsner', factor: 1 }] }] },
      {
        id: 'f2', kind: 'fermentable', name: 'Special B', sure: true, lines: [2],
        options: [
          { id: 'same', fit: 'same', note: null, parts: [{ group: 'fermentable:special-b', factor: 1 }] },
          { id: 'caramel-dark', fit: 'close', note: 'Less raisin.', parts: [{ group: 'fermentable:caramel-dark', factor: 1.1 }] },
        ],
      },
      { id: 'f3', kind: 'fermentable', name: 'Table Sugar', sure: true, lines: [3], options: [{ id: 'same', fit: 'same', note: null, parts: [{ group: 'fermentable:sugar', factor: 1 }] }] },
      { id: 'h1', kind: 'hop', name: 'Magnum', sure: true, lines: [4, 5], options: [{ id: 'same', fit: 'same', note: null, parts: [{ group: 'hop:magnum', factor: 1 }] }] },
      { id: 'y1', kind: 'yeast', name: 'Abbey Ale', sure: true, lines: [6], options: [{ id: 'same', fit: 'same', note: null, parts: [{ group: 'yeast:abbey', factor: 1 }] }] },
    ],
    shops: [
      { id: 1, name: 'Example Homebrew Shop', country_code: 'SK', website_url: 'https://shop.example.com', currency: 'EUR', prices_from: '2026-12-15T10:00:00Z', delivery: { tiers: [{ up_to_kg: 5, price: 4 }, { up_to_kg: 10, price: 5 }], free_from: 100, malt_max_kg: null } },
      { id: 2, name: 'Second Example Shop', country_code: 'CZ', website_url: 'https://second-shop.example.com', currency: 'CZK', prices_from: '2026-12-15T10:00:00Z', delivery: { tiers: [{ up_to_kg: null, price: 6 }], free_from: null, malt_max_kg: null } },
      { id: 3, name: 'Third Example Shop', country_code: 'DE', website_url: 'https://third-shop.example.com', currency: 'EUR', prices_from: '2026-12-15T10:00:00Z', delivery: null },
    ],
  }
}
