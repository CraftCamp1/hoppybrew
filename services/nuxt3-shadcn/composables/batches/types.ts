/**
 * The batch types: a batch, its tasks and schedule, and what each of its
 * saves sends and answers.
 *
 * Internal to `composables/useBatches`, which is the public face of these
 * modules and re-exports what callers use. This folder is not auto-imported
 * by Nuxt (only the top level of `composables/` is).
 */

import type { OwnerRef } from '~/types/owner'
import type { BrewDayPayload, BrewLosses, SpillStep } from '@/composables/brewVolumes'
import type { PlannedOgBasis } from '@/composables/useBatchEquipmentSelection'
import type { AsBrewed } from '@/composables/asBrewed'
import type { BatchFinishing } from '@/lib/finishing'
import type {
  InventoryFermentable,
  InventoryHop,
  InventoryMisc,
  InventoryYeast,
} from '~/types/inventory'

export interface BatchTask {
  id: number
  batch_id: number
  parent_id: number | null
  title: string
  is_milestone: boolean
  milestone_type: string | null
  scheduled_date: string | null   // YYYY-MM-DD
  duration_days: number | null
  completed_at: string | null     // ISO datetime or null
  notes: string | null
  sort_order: number
}

export interface BatchTaskCreate {
  title: string
  is_milestone?: boolean
  milestone_type?: string | null
  scheduled_date?: string | null
  duration_days?: number | null
  notes?: string | null
  sort_order?: number
  parent_id?: number | null
}

export interface BatchTaskUpdate {
  title?: string
  is_milestone?: boolean
  milestone_type?: string | null
  scheduled_date?: string | null
  duration_days?: number | null
  completed_at?: string | null
  notes?: string | null
  sort_order?: number
  parent_id?: number | null
}

/**
 * A batch's status. `packaging` is a legacy value (2.3.0): kegging or
 * bottling is the step from fermenting into conditioning, not a phase, and
 * migration 0096 moved every batch in it to conditioning. It stays here
 * because old rows and imports may still carry it; the page shows such a
 * batch as conditioning (`phaseOfStatus`).
 */
export type BatchStatus =
  | 'planning'
  | 'brewing'
  | 'fermenting'
  | 'conditioning'
  | 'packaging'
  | 'complete'
  | 'archived'

/** The parts of a batch's Brewfather import the app reads (see `Batch`). */
export interface BrewfatherData {
  measured?: Record<string, unknown> | null
  estimated?: Record<string, unknown> | null
  [key: string]: unknown
}

export interface Batch {
  id: string
  recipe_id: string
  batch_name: string
  batch_number?: string
  batch_size: number
  boil_size?: number
  status: BatchStatus
  // What it makes: 'beer', 'cider', ... (lib/beverageTypes.ts). Taken from
  // the recipe when the batch is created; the API never changes it.
  beverage_type?: string
  brew_date?: string
  packaging_date?: string
  // `fermentation_start_date` and `completion_date` used to be declared here.
  // **Neither column has ever existed** -- not in the model, not in any
  // migration, not in the API response -- so every read of them was
  // `undefined`, and the two places that read them (the fermentation and
  // complete pips in `BatchPhaseNavigation`, and `BatchCard`'s "days in
  // stage") silently fell through to a fallback or showed nothing at all.
  // Declaring them made that invisible to `vue-tsc`. Removed rather than
  // added to the backend: #368 settled that these two phases are
  // dated from `batch_workflow_history` instead, because a new column would
  // have been NULL on all 30 of live's finished batches with nothing honest to
  // backfill it from. See `composables/useBatchPhase.ts`.
  //
  // `fermentation_started_at` (0074) is a different thing on purpose: not
  // "when did the status change" (history still answers that) but "when was
  // the yeast pitched", the anchor the fermentation plan counts from. The
  // status change defaults it; the brewer corrects it, because the two were 8
  // hours apart on batch 34 (7 Dec 2026). Backfilled from that same history
  // where a row exists, NULL (plan "not started") where none does.
  fermentation_started_at?: string | null
  og?: number
  fg?: number
  abv?: number
  ibu?: number
  srm_color?: number
  // The batch's general notes (#403, T8). Declared here long before it was
  // true: there was no `batches.notes` column and no `notes` field on
  // `BatchUpdate`, so the planning box's saves were dropped by pydantic and
  // every read of this was `undefined`. `0069` adds the column, `0070` fills
  // it from `brewfather_data.notes.batchNotes` on 6 batches, and the box now
  // loads what it saved. Absent means no note, never an empty one.
  notes?: string
  created_at: string
  updated_at?: string

  // Who brewed this batch (#444). Null on every batch until an admin adopts
  // the pre-#444 rows. The API embeds the name rather than just the id,
  // because `GET /users/` is admin-only (#436) and a brewer could not resolve
  // one. See `composables/useOwner.ts`.
  owner_id?: number | null
  owner?: OwnerRef | null

  // Packaging (#399). Written by POST /batches/{id}/package and
  // backfilled from brewfather_data by 0065; `packaging_date` above predates
  // this and was never populated until now. All optional, and every one of
  // them renders as "not recorded" rather than 0 when absent -- most are empty
  // on the 33 imported batches.
  package_type?: 'keg' | 'bottles' | 'both'
  packaged_volume_l?: number
  measured_og?: number
  measured_fg?: number
  measured_abv?: number
  carbonation_method?: 'priming' | 'forced' | 'none'
  target_co2_volumes?: number
  priming_sugar_type?: 'table' | 'corn' | 'dme' | 'honey'
  priming_sugar_g?: number
  priming_temp_c?: number
  carb_pressure_psi?: number
  carb_temp_c?: number
  ready_to_drink_date?: string
  /**
   * The CO2 in the beer when it was packaged, in volumes, as the brewer
   * entered it on the conditioning page. Null leaves it to the estimate.
   */
  packaged_co2_volumes?: number | null
  /** The kegs it went into, when the record lists them; else empty. */
  kegs?: BatchKeg[]
  /** Derived from the inputs above by the backend, never stored. */
  co2_volumes?: number

  // Conditioning (#368 T7c). Empty on every live batch today -- 0066
  // added the columns and backfilled nothing -- so all four read "not
  // recorded". `conditioning_start_date` is also what dates the conditioning
  // phase in `useBatchPhase`.
  conditioning_start_date?: string
  conditioning_temp_c?: number
  planned_packaging_date?: string
  conditioning_notes?: string

  // Brew-day volumes (#457), in litres. Null on every batch when 0082 ships:
  // nothing is backfilled, so all four read "not recorded".
  water_in_volume_l?: number | null
  pre_boil_volume_l?: number | null
  post_boil_volume_l?: number | null
  fermenter_volume_l?: number | null
  // Inside the steps (#457, 0094): leftovers, a spill and its step, and the
  // pre-boil gravity. Null until recorded.
  kettle_left_volume_l?: number | null
  fermenter_left_volume_l?: number | null
  spilled_volume_l?: number | null
  spilled_step?: SpillStep | null
  pre_boil_gravity?: number | null
  /** Where the wort went: derived by the backend on every read, never stored. */
  brew_losses?: BrewLosses | null
  /**
   * The recipe copy's OG and efficiency, and the kettle sugar's share of that
   * OG (#457): what the planner re-works the OG from at the pot's measured
   * efficiency. Derived on every read, never stored.
   */
  planned_og_basis?: PlannedOgBasis | null

  // Complete (#368 T7d). Backfilled from brewfather_data by 0068
  // onto 10 batches (notes) and 8 (rating). The rating is **out of 100** and
  // is never 0: null is the one representation of unrated.
  taste_notes?: string
  taste_rating?: number
  /** Keys of the flavour wheel (lib/flavours), in the order they were picked. */
  taste_flavours?: string[]
  // Sent by the API all along (its `Batch` schema) and read by the batch
  // components, but not declared here, so those components typed their
  // `batch` prop as `any` (#239). Declared optional: a type, not a promise
  // that every answer carries them.
  brewer?: string
  equipment_id?: number | null
  // The planning card's choices (BatchBase in the API schema): the water
  // profiles and the yeast calculator, read by `WaterProfileCard` and
  // `YeastCard`. The legacy `water_profile_id` is kept in step with the
  // target.
  water_profile_id?: number | null
  source_water_profile_id?: number | null
  target_water_profile_id?: number | null
  yeast_calc_settings?: Record<string, unknown> | null
  // The mash and fermentation profiles chosen on the planning card.
  mash_profile_id?: number | null
  fermentation_profile_id?: number | null
  /**
   * The supplier product linked to each ingredient, by kind and then by
   * ingredient name (`PATCH /batches/{id}/ingredient-sourcing`).
   */
  ingredient_sourcing?: Partial<
    Record<'fermentable' | 'hop' | 'misc' | 'yeast', Record<string, number>>
  > | null
  /** The brew day screen's saved state (`saveBrewDayState`). */
  brew_day_state?: Record<string, unknown> | null
  /**
   * What the Brewfather import stored, as it came. The complete card reads
   * its `measured` and `estimated` blocks; their keys are Brewfather's, so
   * the values are left `unknown` and formatted where they are shown.
   */
  brewfather_data?: BrewfatherData | null
  /** The as-brewed figures, derived by the backend on every read. */
  as_brewed?: AsBrewed | null
  /**
   * What was done to a cider after fermentation (stabilised, back-sweetened)
   * and the ABV it leaves; null for a beer. Derived on every read.
   */
  finishing?: BatchFinishing | null
  // The batch's own copies of the recipe's ingredients.
  inventory_fermentables?: InventoryFermentable[]
  inventory_hops?: InventoryHop[]
  inventory_miscs?: InventoryMisc[]
  inventory_yeasts?: InventoryYeast[]

  // Lightweight recipe reference (name + style) for display on cards.
  recipe?: {
    id?: number
    name?: string | null
    // The recipe copy's figures and style (`BatchRecipeRef`), which the
    // planning card compares against the style guide.
    og?: number | null
    fg?: number | null
    abv?: number | null
    ibu?: number | null
    est_color?: number | null
    style_id?: number | null
    style_name?: string | null
    // Minutes. What the planning card and the brew-day timer time the boil
    // against (#425), now that the equipment profile carries no boil time (#451).
    boil_time?: number | null
  }
}

/**
 * The body of `PUT /batches/{id}`: any of the batch's own fields, and
 * `style_id`, which the API writes onto the batch's recipe copy (the planning
 * card's style picker). The batch itself has no `style_id`; it reads back as
 * `recipe.style_id`.
 */
export type BatchUpdate = Partial<Batch> & { style_id?: number | null }

export interface BatchCreate {
  recipe_id: string
  batch_name: string
  batch_size: number
  brew_date?: string
  notes?: string
  [key: string]: unknown
}

export interface BatchStatusUpdate {
  status: BatchStatus
  notes?: string
}

/** Which of the batch's own ingredient lists a row is in (#604). */
export type BatchIngredientKind = 'fermentables' | 'hops' | 'miscs' | 'yeasts'

/**
 * How a planning-card save ended (#604): the batch as the server now holds
 * it, or the server's sentence for why it was refused. Never both.
 */
export interface BatchSaveResult {
  batch: Batch | null
  error: string | null
}

/**
 * The body of `POST /batches/{id}/package` (design note 4.3).
 *
 * `packaging_date` and `package_type` are the server's only hard
 * requirements; everything else is optional because most of it is genuinely
 * unknown on most batches. Note what that means for an edit: the endpoint
 * assigns all fourteen columns from the request, so a field left out of the
 * payload is stored as null. The sheet therefore pre-fills from the record it
 * is about to overwrite.
 */
/**
 * What the conditioning card saves.
 *
 * The temperature is `number | string` on purpose. A box holding something
 * that is not a number is sent **as typed** rather than quietly turned into
 * null: converting it would look like a save that cleared the field, and the
 * one definition of what is a valid temperature lives in the schema, not in
 * two places that can disagree. The server refuses it with a sentence and the
 * sheet shows that sentence.
 *
 * `status` is deliberately absent. Since #399 this path cannot set it, and
 * entering conditioning -- which is what dates the phase -- is a transition,
 * not a field edit.
 */
export interface BatchConditioningPayload {
  conditioning_start_date: string | null
  conditioning_temp_c: number | string | null
  /** No longer sent by the sheet (2.3.0); the column stays for the calendar. */
  planned_packaging_date?: string | null
  conditioning_notes: string | null
}

/**
 * What the conditioning page's carbonation guide saves: the target and the
 * temperature the kegs are held at while they carbonate. Null clears one.
 */
export interface BatchCarbonationPlanPayload {
  target_co2_volumes: number | null
  /** The keg temperature, which is the conditioning temperature (2.3.0). */
  conditioning_temp_c: number | null
  /** The same value, for the packaging record (the achieved CO2 reads it). */
  carb_temp_c: number | null
}

/**
 * The conditioning page's "CO2 in the beer at packaging": the brewer's own
 * figure for where the carbonation estimate starts. Null hands it back to
 * the estimate.
 */
export interface BatchPackagedCo2Payload {
  packaged_co2_volumes: number | null
}

/**
 * What the complete card's tasting sheet saves.
 *
 * The rating is `number | string` for the same reason the conditioning
 * temperature is: a box holding something that is not a valid rating is sent
 * **as typed** rather than quietly turned into null, so the server's sentence
 * is what the brewer sees instead of a save that appeared to clear the field.
 * The one definition of a valid rating -- an integer 1..100 -- lives in the
 * schema and in `ck_batches_taste_rating`, not in a third copy here.
 *
 * `status` is deliberately absent. Archiving is a transition through
 * `PUT /batches/{id}/status`, not a field edit (#399).
 */
export interface BatchTastePayload {
  taste_notes: string | null
  taste_rating: number | string | null
  taste_flavours: string[]
}

/**
 * What the brew-day volumes are saved with (#457): null for a box left empty
 * -- that is how "not recorded" is stored. The sheet sends every field, built by
 * `buildBrewDayPayload` in `composables/brewVolumes.ts`. The guided brew day
 * sends one at a time, as each is measured, so the keys are optional: the
 * server only writes the keys it is sent, and the others stay as they
 * are.
 */
export type BatchBrewVolumesPayload = BrewDayPayload

/** A keg of the packaging record: what it holds and what went in (litres). */
export interface BatchKeg {
  id?: number
  /** The order they were listed in: 1, 2, 3. */
  position?: number
  label?: string | null
  size_l: number
  volume_l: number
}

/**
 * A keg as the packaging sheet sends it. A box left empty goes as null and
 * the server says which one, like every other field of the sheet.
 */
export interface BatchKegPayload {
  label?: string | null
  size_l: number | null
  volume_l: number | null
}

export interface BatchPackagePayload {
  packaging_date: string | null
  package_type: 'keg' | 'bottles' | 'both' | null
  packaged_volume_l?: number | null
  /**
   * The kegs, one by one. Left out, the server keeps the rows the batch
   * has; `[]` removes them. For `keg` the packaged volume is their sum.
   */
  kegs?: BatchKegPayload[]
  measured_og?: number | null
  measured_fg?: number | null
  measured_abv?: number | null
  carbonation_method?: 'priming' | 'forced' | 'none' | null
  target_co2_volumes?: number | null
  priming_sugar_type?: 'table' | 'corn' | 'dme' | 'honey' | null
  priming_sugar_g?: number | null
  priming_temp_c?: number | null
  carb_pressure_psi?: number | null
  carb_temp_c?: number | null
  ready_to_drink_date?: string | null
  notes?: string | null
}

export interface BatchPackageResult {
  batch: Batch
  /** Soft warnings: worth telling the brewer, never a reason to refuse. */
  warnings: string[]
  /**
   * Devices that were still assigned to the batch and that packaging took off
   * it, by name (the beer has left the fermenter they measure). Optional: an
   * older server does not send it.
   */
  unassigned_devices?: string[]
  /** Derived from what was saved, never stored. Null, not 0. */
  co2_volumes: number | null
  suggested_ready_to_drink_date: string | null
}

/** `GET /batches/package-defaults`: days from packaging to ready, per method. */
export interface PackageDefaults {
  ready_to_drink_days: Record<string, number | null>
}

export interface WorkflowHistoryEntry {
  id: string
  batch_id: string
  from_status: BatchStatus | null
  to_status: BatchStatus
  changed_at: string
  notes?: string
}

export interface ValidTransitions {
  current_status: BatchStatus
  valid_transitions: BatchStatus[]
}

export interface BatchReading {
  id?: string
  batch_id: string
  reading_date: string
  gravity: number
  temperature: number
  ph?: number
  notes?: string
}

export interface BatchScheduleItem {
  step: string
  scheduled_date: string | null
  completed_date: string | null
  notes: string | null
}
