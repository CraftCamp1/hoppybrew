/**
 * "Make it mine": a recipe turned into one that can be bought and brewed here
 * (docs/make-it-mine.md). The plan as `GET /recipes/{id}/make-it-mine` sends
 * it (`Database/Schemas/make_it_mine.py`), and what the brewer chose.
 *
 * Money is in euros, whatever the shop charges in.
 */
import type { Recipe } from '@/types/recipe'

export type IngredientKind = 'fermentable' | 'hop' | 'yeast' | 'misc'
/** How near a replacement is: the thing itself, one like it, better than nothing. */
export type Fit = 'same' | 'close' | 'makeshift'

export interface PlanOffer {
  product_id: number
  shop_id: number
  name: string
  url: string
  /** One pack in the group's unit; 1 for a pack of liquid yeast. */
  pack: number | null
  /** Null for a shop that hides its prices. */
  price: number | null
  weight_kg: number
  in_stock: boolean
  close: boolean
  /** Sold by weight: the price is for a kilogram. */
  loose: boolean
  liquid: boolean
  old: boolean
  best_before: string | null
  harvest_year: number | null
  alpha: number | null
  ebc: number | null
}

export interface PlanStock {
  stock_item_id: number
  name: string
  amount: number
  unit: string
  best_before: string | null
}

/** One thing that can be bought, from whichever maker. */
export interface PlanGroup {
  kind: IngredientKind
  key: string
  known: boolean
  name: string
  about: string | null
  unit: string
  ebc: number | null
  srm: number | null
  extract: number | null
  max_share: number | null
  needs_enzymes: boolean
  /** Any supermarket has it: never missing, and in no parcel. */
  grocery: boolean
  alpha: number | null
  attenuation: number | null
  temp_low: number | null
  temp_high: number | null
  offers: PlanOffer[]
  stock: PlanStock[]
}

export interface PlanPart {
  group: string
  /** How much of it replaces one part of the original. */
  factor: number
}

export interface PlanOption {
  id: string
  fit: Fit
  note: string | null
  parts: PlanPart[]
}

/** Something the recipe asks for, with the ids of its rows. The first option is the thing itself. */
export interface PlanNeed {
  id: string
  kind: IngredientKind
  name: string
  sure: boolean
  lines: number[]
  options: PlanOption[]
}

export interface Delivery {
  tiers: { up_to_kg: number | null; price: number }[]
  free_from: number | null
  malt_max_kg: number | null
}

export interface PlanShop {
  id: number
  name: string
  country_code: string
  website_url: string
  currency: string
  prices_from: string | null
  /** Null when nobody has entered what a parcel costs. */
  delivery: Delivery | null
  /** Country codes; null when nobody has said. */
  delivers_to?: string[] | null
}

export interface MakeItMinePlan {
  recipe: Recipe
  needs: PlanNeed[]
  groups: Record<string, PlanGroup>
  shops: PlanShop[]
}

/** What the brewer decided about one need. Nothing decided is `{}`. */
export interface NeedChoice {
  /** An option's id; without one, the cheapest good one is taken. */
  option?: string
  /** Times the automatic amount, when the brewer wants more or less in the beer. */
  share?: number
  /** Taken from the shelf, by group: in its unit, yeast in packs. */
  shelf?: Record<string, number>
}

export interface Choices {
  litres: number
  needs: Record<string, NeedChoice>
  /** The shops to buy from. */
  shops: number[]
  /** Packs to buy by product, when the brewer wants another number. */
  packs: Record<number, number>
}

export interface Figures {
  og: number | null
  fg: number | null
  abv: number | null
  ibu: number | null
  srm: number | null
}
