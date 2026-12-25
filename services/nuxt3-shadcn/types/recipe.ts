/**
 * Recipe domain types.
 *
 * Single source of truth for the recipe shape, its embedded profile blocks and
 * the per-recipe ingredient line shapes (RecipeHop/Fermentable/Misc/Yeast).
 * Mirrors the backend Pydantic schemas in `Database/Schemas/recipes.py` and the
 * `Recipe*` schemas in `hops.py` / `fermentables.py` / `miscs.py` / `yeasts.py`.
 */

import type { BeerStyle } from './beer-style'
import type { OwnerRef } from './owner'
import type { SharedRecipeSource } from './sharedRecipe'

export interface StyleProfile {
  name?: string
  category?: string
  description?: string
}

export interface StyleGuideline {
  og_min?: number
  og_max?: number
  fg_min?: number
  fg_max?: number
  ibu_min?: number
  ibu_max?: number
  srm_min?: number
  srm_max?: number
  abv_min?: number
  abv_max?: number
  profile?: string
}

/**
 * A brewing vessel (#451). What it holds, not what you brew in it.
 *
 * `batch_size` and `boil_size` were here until #451 dropped both columns:
 * they described the recipe, which already stores them, and copying them onto
 * the hardware is what made live grow 40 `equipment` rows for 5 actual pots.
 * `max_volume` is the number that defines a pot -- "a 70 liter pot can take up
 * to 70 liters" -- and it reads as "not set" when nobody has said, never 0.
 */
export interface EquipmentProfile {
  id?: number
  name?: string
  max_volume?: number | null
  tun_volume?: number | null
  lauter_deadspace?: number | null
  evap_rate?: number | null
  trub_chiller_loss?: number | null
  brewhouse_efficiency?: number | null
  mash_efficiency?: number | null
  notes?: string | null
}

export interface WaterProfile {
  name?: string
  calcium?: number
  magnesium?: number
  sodium?: number
  chloride?: number
  sulfate?: number
  bicarbonate?: number
  ph?: number
}

export interface MashProfile {
  name?: string
  grain_temp?: number
  mash_ph?: number
  sparge_temp?: number
  mash_steps?: Array<Record<string, unknown>>
}

/** The batch a brewed snapshot was copied for (#552). */
export interface BrewedBatchRef {
  id: number
  batch_name?: string | null
  batch_number?: number | null
  /** The batch's status: before brew day the snapshot is the plan (#586). */
  status?: string | null
}

export interface Recipe {
  id: string
  name: string
  type: string
  // What it makes: 'beer', 'cider', ... (lib/beverageTypes.ts). Set when the
  // recipe is created and fixed from then on. Not BeerXML's `type` above,
  // which is the brewing method ("All Grain").
  beverage_type?: string
  // A brewed snapshot (#545, #552): the frozen copy a batch was brewed from.
  // The API refuses every write to it with a 409, so the recipe page shows it
  // read-only, linked back to its batch and to the recipe it came from.
  is_batch?: boolean | null
  origin_recipe_id?: number | null
  brewed_batch?: BrewedBatchRef | null
  version?: number
  style?: BeerStyle | string
  style_id?: number
  brewer?: string
  asst_brewer?: string
  description?: string
  source?: string
  batch_size: number
  boil_size: number
  boil_time: number
  efficiency: number
  notes?: string
  taste_notes?: string
  taste_rating?: number
  og?: number
  fg?: number
  image_url?: string
  est_og?: number
  est_fg?: number
  est_color?: number
  color?: number
  ibu?: number
  ibu_method?: string
  est_abv?: number
  abv?: number
  actual_efficiency?: number
  calories?: number
  fermentation_stages?: number
  primary_age?: number
  primary_temp?: number
  secondary_age?: number
  secondary_temp?: number
  tertiary_age?: number
  age?: number
  age_temp?: number
  carbonation?: number
  carbonation_temp?: number
  forced_carbonation?: boolean
  priming_sugar_name?: string
  priming_sugar_equiv?: number
  carbonation_used?: string
  carbonation_date?: string
  display_batch_size?: string
  display_boil_size?: string
  display_og?: string
  display_fg?: string
  display_primary_temp?: string
  display_secondary_temp?: string
  display_tertiary_temp?: string
  display_age_temp?: string
  created_at?: string
  updated_at?: string
  // Who added this recipe to this install (#444). Null is normal: rows that
  // predate the column, and anything created with AUTH_ENABLED off. The API
  // embeds the name because `GET /users/` is admin-only, so the client cannot
  // resolve an id. See `composables/useOwner.ts`.
  owner_id?: number | null
  owner?: OwnerRef | null
  fermentables?: RecipeFermentable[]
  hops?: RecipeHop[]
  yeasts?: RecipeYeast[]
  miscs?: RecipeMisc[]
  // Additional profile data
  style_profile?: StyleProfile
  style_guideline?: StyleGuideline
  /** Which brewhouse this recipe is written for (#451), resolved by the API. */
  equipment_id?: number | null
  equipment?: EquipmentProfile | null
  water_profiles?: WaterProfile[]
  mash_profile?: MashProfile
  /**
   * The shared recipe this one was copied from: its credit, its mash and its
   * water. Read-only; no request takes it.
   */
  shared_source?: SharedRecipeSource | null
  /** The recipe this one was made from with "Make it mine". Read-only. */
  made_from?: { id: number; name?: string | null } | null
}

export interface RecipeCreate {
  name: string
  type: string
  batch_size: number
  boil_size: number
  boil_time: number
  efficiency: number
  brewer?: string
  image_url?: string
  notes?: string
  [key: string]: unknown
}

/**
 * A hop line within a recipe (display-oriented superset of the backend
 * `RecipeHop` schema; `ibu_contribution` is computed client-side).
 */
export interface RecipeHop {
  id?: number
  name?: string
  type?: string
  origin?: string
  amount?: number
  display_amount?: string
  alpha?: number
  form?: string
  use?: string
  time?: number
  display_time?: string
  ibu_contribution?: number
  stock_item_id?: number // Link to inventory (stock_items)
}

/** A fermentable line within a recipe. */
export interface RecipeFermentable {
  id?: number
  name?: string
  type?: string
  origin?: string
  amount?: number
  display_amount?: string
  yield_?: number
  color?: number
  percentage?: number
  stock_item_id?: number // Link to inventory (stock_items)
  /** The gravity of 1 lb in 1 US gallon; for a juice, its own gravity. */
  potential?: number | null
  /** False: the amount is litres (a juice). Null or true: kilograms. */
  amount_is_weight?: boolean | null
  /** Yeast does not ferment it: it stays and sweetens. */
  not_fermentable?: boolean | null
  /** Juice: heat treated; the label lists a preservative. */
  pasteurised?: boolean | null
  has_preservatives?: boolean | null
}

/** A misc line within a recipe. */
export interface RecipeMisc {
  id?: number
  name?: string
  type?: string
  use?: string
  time?: number
  display_time?: string
  amount?: number
  display_amount?: string
  amount_is_weight?: boolean
  use_for?: string
  notes?: string
  stock_item_id?: number // Link to inventory (stock_items)
}

/** A yeast line within a recipe. */
export interface RecipeYeast {
  id?: number
  name?: string
  type?: string
  form?: string
  laboratory?: string
  product_id?: string
  amount?: number
  amount_is_weight?: boolean | null
  display_amount?: string
  min_temperature?: number
  max_temperature?: number
  attenuation?: number
  flocculation?: string
  max_reuse?: number
  add_to_secondary?: boolean
  stock_item_id?: number // Link to inventory (stock_items)
}
