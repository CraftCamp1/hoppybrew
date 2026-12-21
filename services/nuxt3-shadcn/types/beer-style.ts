/**
 * Beer style domain types.
 *
 * Single source of truth for beer-style shapes shared across composables,
 * pages and components. Mirrors the backend Pydantic schemas in
 * `Database/Schemas/beer_styles.py` / `style_guidelines.py`.
 */

export interface BeerStyle {
  id?: number
  guideline_source_id?: number
  category_id?: number
  name: string
  style_code?: string
  subcategory?: string
  /** What the style describes: 'beer' or 'cider' (lib/beverageTypes.ts). */
  beverage_type?: string

  // Basic Parameters
  abv_min?: number
  abv_max?: number
  og_min?: number
  og_max?: number
  fg_min?: number
  fg_max?: number
  ibu_min?: number
  ibu_max?: number
  color_min_ebc?: number
  color_max_ebc?: number
  color_min_srm?: number
  color_max_srm?: number

  // Descriptions
  description?: string
  aroma?: string
  appearance?: string
  flavor?: string
  mouthfeel?: string
  overall_impression?: string
  comments?: string
  history?: string
  ingredients?: string
  comparison?: string
  examples?: string

  is_custom?: boolean
  created_at?: string
  updated_at?: string

  // Provenance and fact-check state (#45), on responses only
  source_url?: string | null
  fact_check_status?: string | null
  fact_check_notes?: string | null
  verified_by?: string | null
  verified_at?: string | null
}

export interface StyleGuidelineSource {
  id?: number
  name: string
  year?: number
  abbreviation?: string
  description?: string
  is_active?: boolean
  created_at?: string
  updated_at?: string
}

export interface StyleCategory {
  id?: number
  guideline_source_id: number
  name: string
  code?: string
  description?: string
  parent_category_id?: number
}

export interface BeerStyleSearchParams {
  query?: string
  guideline_source_id?: number
  category_id?: number
  abv_min?: number
  abv_max?: number
  ibu_min?: number
  ibu_max?: number
  color_min_srm?: number
  color_max_srm?: number
  is_custom?: boolean
  limit?: number
  offset?: number
}
