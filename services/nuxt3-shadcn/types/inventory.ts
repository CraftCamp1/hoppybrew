/**
 * Inventory domain types.
 *
 * Single source of truth for ingredient stock (inventory) shapes. These are
 * distinct from the recipe-ingredient shapes in `types/recipe.ts`: inventory
 * items track stock/cost/expiry, recipe ingredients track use/time/amount.
 * Mirrors the `Inventory*` Pydantic schemas in `Database/Schemas/`.
 */

export interface InventoryHop {
  id: string
  name: string
  alpha_acid: number
  amount: number
  unit: string
  type: string // pellet, leaf, plug
  form?: string
  use?: string
  /** Minutes in the boil, or days for a dry hop. */
  time?: number | string | null
  origin?: string
  supplier?: string
  cost_per_unit?: number
  purchase_date?: string
  expiry_date?: string
  notes?: string
  created_at?: string
  updated_at?: string
}

export interface InventoryFermentable {
  id: string
  name: string
  type: string // grain, extract, sugar
  amount: number
  unit: string
  color: number // Lovibond or SRM
  yield_potential?: number
  supplier?: string
  cost_per_unit?: number
  origin?: string
  notes?: string
  created_at?: string
  updated_at?: string
}

export interface InventoryYeast {
  id: string
  name: string
  type: string // ale, lager, wild
  form: string // liquid, dry
  laboratory?: string
  product_id?: string
  amount: number
  unit: string
  min_temperature?: number
  max_temperature?: number
  attenuation?: number
  flocculation?: string
  supplier?: string
  cost_per_unit?: number
  manufacture_date?: string
  expiry_date?: string
  notes?: string
  created_at?: string
  updated_at?: string
}

export interface InventoryMisc {
  id: string
  name: string
  type: string // spice, fining, water agent, herb, flavor, other
  use: string // boil, mash, primary, secondary, bottling
  amount: number
  unit: string
  use_for?: string
  supplier?: string
  cost_per_unit?: number
  notes?: string
  created_at?: string
  updated_at?: string
}

/**
 * Compact projection of a stock item used by the recipe ingredient blocks to
 * render / manage the recipe-ingredient <-> inventory linking controls.
 */
export interface LinkedStockItem {
  id: number
  name: string
  current_stock?: number | null
  current_stock_unit?: string | null
  default_unit?: string | null
}
