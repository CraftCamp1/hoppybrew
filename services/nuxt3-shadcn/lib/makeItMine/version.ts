/**
 * The brewer's own version, from the plan and the choices: the ingredient rows
 * to save, the shopping list, and what each line of the page says.
 */
import { tx } from '@/lib/translate'
import { ebcToSrm } from '@/lib/colour'
import { SACHET_G, optionOf, partAmount, rowAmount, rowsOf, scaleOf, shelfAmount, type RecipeList, type Row } from './amounts'
import type { Buying } from './shops'
import type { Choices, IngredientKind, MakeItMinePlan, PlanGroup, PlanNeed, PlanOffer, PlanOption, PlanPart } from './types'

export type Draft = Record<RecipeList, Row[]>

/** One need, with what the plan or the brewer decided for it. */
export interface Resolved {
  need: PlanNeed
  option: PlanOption
  parts: { part: PlanPart; group: PlanGroup; offer: PlanOffer | null; amount: number | null; shelf: number }[]
  /** No shop in the plan has it and the shelf does not cover it. */
  missing: boolean
}

export function resolve(plan: MakeItMinePlan, choices: Choices, buying: Buying | null): Resolved[] {
  const lines = buying?.parcels.flatMap((parcel) => parcel.lines) ?? []
  return plan.needs.map((need) => {
    const missing = !buying || buying.missing.includes(need.id)
    const option = optionOf(need, choices.needs[need.id]?.option ?? buying?.picked[need.id])
    return {
      need,
      option,
      missing,
      parts: option.parts.map((part) => {
        const offer = lines.find((line) => line.group === part.group && line.needs.includes(need.id))?.offer ?? null
        return {
          part,
          group: plan.groups[part.group],
          offer,
          amount: partAmount(plan, choices, need, part, offer),
          shelf: shelfAmount(choices, need, part, offer?.liquid ?? false),
        }
      }),
    }
  })
}

/** "Caramel malt 100", not "Caramel malt 100 (80-115 EBC)": the colour has its own column. */
export const plainName = (name: string): string => name.replace(/\s*\([^)]*EBC\)$/, '')

const to = (digits: number, value: number | null): number | null => (value === null ? null : Math.round(value * 10 ** digits) / 10 ** digits)

/** What belongs to the original's own bag or database row, not to a version of it. */
const NOT_COPIED = ['id', 'recipe_id', 'stock_item_id', 'inventory', 'lot_number', 'manufacturing_date', 'expiry_date', 'cost_per_unit', 'display_amount']
const copied = (row: Row): Row => Object.fromEntries(Object.entries(row).filter(([key]) => !NOT_COPIED.includes(key)))

const kindOfFermentable = (name: string) => (/extract/i.test(name) ? 'Extract' : /sugar|syrup|honey|dextrose|lactose|sucrose/i.test(name) ? 'Sugar' : 'Grain')

function replaced(kind: IngredientKind, row: Row, group: PlanGroup, offer: PlanOffer | null): Row {
  const name = plainName(group.name)
  const base = copied(row)
  if (kind === 'fermentable') {
    const { stage, duration, exclude_from_total, not_fermentable } = base
    const colour = offer?.ebc ? ebcToSrm(offer.ebc) : group.srm
    return { stage, duration, exclude_from_total, not_fermentable, name, type: kindOfFermentable(name), color: to(1, colour), yield_: group.extract }
  }
  if (kind === 'hop') return { ...base, name, alpha: offer?.alpha ?? group.alpha, beta: null, hsi: null, origin: null }
  if (kind === 'yeast')
    return { name, type: base.type, attenuation: group.attenuation, min_temperature: group.temp_low, max_temperature: group.temp_high }
  return { ...base, name }
}

/** The ingredient rows of the version, as the save and the figures take them. */
export function draftOf(plan: MakeItMinePlan, choices: Choices, resolved: readonly Resolved[]): Draft {
  const draft: Draft = { fermentables: [], hops: [], yeasts: [], miscs: [] }
  for (const { need, option, parts } of resolved) {
    const list = draft[`${need.kind}s` as RecipeList]
    const same = option.id === need.options[0].id
    for (const { part, group, offer, amount, shelf } of parts) {
      const rows = need.kind === 'yeast' ? rowsOf(plan, need).slice(0, 1) : rowsOf(plan, need)
      for (const row of rows) {
        const made: Row = same ? copied(row) : replaced(need.kind, row, group, offer)
        if (need.kind === 'yeast') {
          const liquid = offer?.liquid ?? (same && !offer && /liq/i.test(String(row.form ?? '')))
          const packs = liquid ? partAmount(plan, choices, need, part, offer ?? ({ liquid: true } as PlanOffer)) : null
          Object.assign(made, { form: liquid ? 'Liquid' : 'Dry', amount: liquid ? packs : to(1, amount), amount_is_weight: !liquid })
        } else {
          made.amount = to(need.kind === 'fermentable' ? 3 : need.kind === 'hop' ? 1 : 2, rowAmount(plan, choices, need, part, row, offer)) ?? row.amount ?? null
          if (need.kind === 'hop' && offer?.alpha) made.alpha = offer.alpha
          if (need.kind === 'misc') Object.assign(made, { batch_size: choices.litres }, rowAmount(plan, choices, need, part, row) === null ? { display_amount: row.display_amount } : { amount_is_weight: true })
        }
        // Without a yield a sugar would count for nothing.
        if (need.kind === 'fermentable' && !made.yield_ && !made.potential) made.yield_ = group.extract
        if (offer && !made.notes) made.notes = `Bought as: ${offer.name}`
        // Only when all of it comes from there: a link says "this is that bag".
        const bag = shelf > 0 && !offer ? group.stock[0]?.stock_item_id : undefined
        if (bag) made.stock_item_id = bag
        list.push(made)
      }
    }
  }
  return draft
}

export interface ShoppingRow {
  name: string
  category: IngredientKind | 'shipping'
  quantity: number
  unit: string | null
  product_id?: number
  supplier_id?: number
  estimated_cost?: number
  notes?: string
}

/** What to buy: every pack, a line per delivery, and what no shop has. */
export function shoppingOf(resolved: readonly Resolved[], buying: Buying | null): ShoppingRow[] {
  const rows: ShoppingRow[] = []
  for (const { shop, lines, fee, count } of buying?.parcels ?? []) {
    for (const { offer, group, packs, cost } of lines)
      if (packs > 0) rows.push({ name: offer.name.slice(0, 255), category: group.split(':')[0] as IngredientKind, quantity: packs, unit: offer.loose ? 'kg' : 'pkg', product_id: offer.product_id, supplier_id: shop.id, estimated_cost: cost })
    if (fee) rows.push({ name: (count > 1 ? tx('Delivery from {0}, {1} parcels', [shop.name, count]) : tx('Delivery from {0}', [shop.name])).slice(0, 255), category: 'shipping', quantity: 1, unit: null, supplier_id: shop.id, estimated_cost: fee })
  }
  for (const { need, missing, parts, option } of resolved) {
    for (const { group, offer, amount, shelf } of parts) {
      if (offer || !(missing || group.grocery)) continue
      const left = amount === null ? null : Math.max(0, amount - shelf)
      if (left === 0) continue
      const packs = need.kind === 'yeast'
      const quantity = packs ? Math.max(1, Math.ceil((left ?? 1) / SACHET_G)) : left === null ? 1 : to(need.kind === 'fermentable' ? 2 : 1, left) || 1
      rows.push({
        name: (option.id === need.options[0].id ? need.name : plainName(group.name)).slice(0, 255),
        category: need.kind,
        quantity,
        unit: packs || left === null ? 'pkg' : group.unit,
        notes: group.grocery ? 'From the supermarket.' : 'None of the shops you chose sells it.',
      })
    }
  }
  return rows
}

/** Everything `POST /recipes/{id}/make-it-mine` takes. */
export function saveBody(plan: MakeItMinePlan, choices: Choices, draft: Draft, shopping: ShoppingRow[], name: string, equipmentId: number | null) {
  const boil = Number(plan.recipe.boil_size)
  return {
    name: name.trim(),
    batch_size: choices.litres,
    boil_size: boil > 0 ? to(2, boil * scaleOf(plan, choices)) : null,
    equipment_id: equipmentId,
    ...draft,
    shopping,
  }
}
