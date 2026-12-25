/**
 * What a write may send (GitHub #430).
 *
 * Every POST/PUT/PATCH body on the backend refuses a key its schema does not
 * declare: `{"alpha_acd": 12}` is a 422 naming `alpha_acd`, not a 200 that
 * quietly ignored it. A page that saves by sending back the row it fetched
 * (`{...supplier}`, `{...step}`) would send `id`, `created_at` and whatever
 * the read schema adds, and get that 422.
 *
 * So those pages send `pickWriteFields(row, 'SchemaName')` instead: only the
 * keys the request schema declares, taken from the row. The lists below are
 * the backend schemas' fields, word for word, and
 * `services/backend/tests/test_endpoints/test_write_schema_extra_keys.py`
 * re-reads this file and fails if one drifts from its schema -- in either
 * direction, so a field added to a schema is not silently left behind here.
 */

export const WRITE_SCHEMA_KEYS = {
  // POST /batches (the duplicate-batch flow sends a whole batch otherwise)
  BatchCreate: [
    'recipe_id',
    'batch_name',
    'batch_number',
    'batch_size',
    'brewer',
    'brew_date',
    'status',
    'equipment_id',
    'mash_profile_id',
    'water_profile_id',
    'source_water_profile_id',
    'target_water_profile_id',
    'fermentation_profile_id',
    'yeast_calc_settings',
  ],
  // PUT /fermentation-steps/{id}
  FermentationStepUpdate: [
    'step_order',
    'name',
    'step_type',
    'temperature',
    'duration_days',
    'ramp_days',
    'pressure_psi',
    'notes',
  ],
  // POST /equipment-profiles, PUT /equipment-profiles/{id}
  EquipmentProfileBase: [
    'name',
    'version',
    'notes',
    'image_url',
    'max_volume',
    'tun_volume',
    'display_tun_volume',
    'tun_weight',
    'display_tun_weight',
    'tun_specific_heat',
    'trub_chiller_loss',
    'display_trub_chiller_loss',
    'lauter_deadspace',
    'display_lauter_deadspace',
    'top_up_water',
    'display_top_up_water',
    'top_up_kettle',
    'display_top_up_kettle',
    'evap_rate',
    'hop_utilization',
    'calc_boil_volume',
    'mash_efficiency',
    'brewhouse_efficiency',
    'heat_profile',
  ],
  // PUT /references/{id}
  ReferenceUpdate: ['name', 'url', 'description', 'category', 'favicon_url'],
  // PUT /suppliers/{id}
  ScrapingSupplierUpdate: [
    'name',
    'website_url',
    'country_code',
    'currency',
    'contact_email',
    'contact_phone',
    'is_active',
    'notes',
    'delivery',
    'delivers_to',
  ],
  // PUT /suppliers/{id}/scraper-config
  ScraperConfigUpdate: [
    'scraper_type',
    'base_url',
    'selectors',
    'pagination_config',
    'request_headers',
    'rate_limit_seconds',
    'include_categories',
    'exclude_categories',
    'is_active',
    'notes',
  ],
  // POST/PUT /recipes/{id}/ingredients/fermentables (the recipe page's ingredient editor)
  RecipeFermentableBase: [
    'name',
    'type',
    'yield_',
    'color',
    'origin',
    'supplier',
    'notes',
    'potential',
    'amount',
    'cost_per_unit',
    'manufacturing_date',
    'expiry_date',
    'lot_number',
    'exclude_from_total',
    'not_fermentable',
    'pasteurised',
    'has_preservatives',
    'description',
    'substitutes',
    'used_in',
    'stock_item_id',
    'stage',
    'duration',
    'amount_is_weight',
  ],
  // POST/PUT /recipes/{id}/ingredients/hops
  RecipeHopBase: [
    'name',
    'origin',
    'alpha',
    'type',
    'form',
    'beta',
    'hsi',
    'amount',
    'use',
    'time',
    'notes',
    'display_amount',
    'inventory',
    'display_time',
    'stock_item_id',
    'stage',
    'duration',
  ],
  // POST/PUT /recipes/{id}/ingredients/yeasts
  RecipeYeastBase: [
    'name',
    'type',
    'form',
    'amount',
    'amount_is_weight',
    'laboratory',
    'product_id',
    'min_temperature',
    'max_temperature',
    'flocculation',
    'attenuation',
    'notes',
    'best_for',
    'times_cultured',
    'max_reuse',
    'add_to_secondary',
    'stock_item_id',
    'stage',
    'duration',
  ],
  // POST/PUT /recipes/{id}/ingredients/miscs
  RecipeMiscBase: [
    'name',
    'type',
    'use',
    'amount_is_weight',
    'use_for',
    'notes',
    'amount',
    'time',
    'display_amount',
    'inventory',
    'display_time',
    'batch_size',
    'stock_item_id',
    'stage',
    'duration',
  ],
} as const

export type WriteSchemaName = keyof typeof WRITE_SCHEMA_KEYS

/**
 * The keys of `source` that the request schema `schema` declares, and no
 * others. A key the row does not have is left out (not sent as undefined), so
 * a partial update stays partial.
 */
export function pickWriteFields(
  source: object,
  schema: WriteSchemaName
): Record<string, unknown> {
  const row = source as Record<string, unknown>
  const picked: Record<string, unknown> = {}
  for (const key of WRITE_SCHEMA_KEYS[schema]) {
    if (key in row) picked[key] = row[key]
  }
  return picked
}
