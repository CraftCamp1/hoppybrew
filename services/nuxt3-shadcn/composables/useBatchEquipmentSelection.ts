/**
 * Which brewhouse a batch is planned on: picking it, and showing the pick back.
 *
 * The bug this exists to end: choosing equipment in the planning
 * phase looked like it saved nothing. It did save -- every one of live's 34
 * batches has a `batches.equipment_id`, batch 34 has had profile 2 since
 * 2026-10-24 -- but the card said "No equipment selected" the moment the page
 * came back, so from the brewer's side nothing had happened.
 *
 * The cause was one strict comparison in `BatchPlanningPhase.vue`:
 *
 *     equipmentProfiles.value.find(e => e.id === String(props.batch.equipment_id))
 *
 * `GET /equipment-profiles` returns `id` as a JSON **number** (`EquipmentProfile.id:
 * int`) and the response went straight into the list, so this asked whether
 * `2 === "2"`. It never is. Every other selector in that file normalises both
 * sides -- mash and fermentation do `id: String(p.id)` as the response is
 * read, water compares `String(p.id) === selected` -- and equipment was the
 * one that did not.
 *
 * Why this is worse than a blank card: `selectedEquipment` also feeds
 * `equipmentBoilTime` (which falls back to 60 min) and the evaporation and
 * trub losses in `waterLossParams` (10 %/hr and 2 L). So a reloaded plan
 * computed its water and boil figures from generic defaults instead of from
 * the brewhouse on record -- on batch 34 that is a 50 L system read as a
 * nothing-in-particular one.
 *
 * Extracted from `BatchPlanningPhase.vue` for the same reason
 * `useBatchNotesBox` was: the component is ~4800 lines with a dozen fetches in
 * `onMounted`, so none of the rules below could be tested in place.
 *
 * The rules:
 *
 * 1. **Ids are strings, normalised as the response is read.** One
 *    representation, at the boundary, so no comparison downstream has to
 *    remember which side came from JSON.
 * 2. **The shown selection follows the batch.** Not read once in `onMounted`:
 *    the profile list and the batch prop arrive from two independent fetches
 *    in either order, and the parent replaces the batch after every save. A
 *    watcher re-derives the selection whenever either changes, which is what
 *    makes the restore immune to arrival order.
 * 3. **An open dialog is not overwritten.** A background refetch while the
 *    brewer is choosing would otherwise move the tick out from under them.
 * 4. **`equipment_id` goes out as a number**, because that is what
 *    `BatchUpdate.equipment_id: Optional[int]` accepts. An id that is not a
 *    whole number writes nothing at all and leaves the dialog open, rather
 *    than sending a `NaN` -- which serialises to `null` and would quietly
 *    clear the equipment the brewer already had. Unreachable against the real
 *    API, whose ids are an `integer` primary key; it is here so that the
 *    failure mode of a malformed row is "nothing happened" and not "your
 *    brewhouse was erased".
 */

import { computed, ref, watch, type Ref } from 'vue'
import type { EquipmentMeasured } from '@/composables/brewVolumes'
import { plural } from '@/lib/plural'
import { tx } from '@/lib/translate'

/** An equipment profile as the planning card uses it, with a normalised id. */
export interface EquipmentProfileSummary {
  id: string
  name: string
  // `batch_size`, `boil_size` and `boil_time` were here until #451 dropped
  // all three columns: they described the recipe, not the kettle. What is
  // left is what a pot actually is, and `max_volume` is the number that was
  // missing -- "a 70 liter pot can take up to 70 liters".
  max_volume: number | null
  brewhouse_efficiency: number | null
  mash_efficiency: number | null
  evap_rate: number | null
  trub_chiller_loss: number | null
  notes: string | null
  /**
   * What brews on this pot measured (#457), from `GET /equipment`. Optional:
   * a profile list from somewhere else (a test, an older backend) has none,
   * which reads the same as "nothing measured yet".
   */
  measured_from_brews?: EquipmentMeasured | null
}

// ---------------------------------------------------------------------------
// Planning losses: measured, then typed, then a labelled default (#457)
// ---------------------------------------------------------------------------

/** Where a planning figure came from. */
export type LossSource = 'measured' | 'profile' | 'default'

export interface PlanningFigure {
  value: number
  source: LossSource
  /** How many brews a measured figure is the mean of; 0 otherwise. */
  brews: number
}

/**
 * The figures the planner falls back on when a pot has neither a brew that
 * measured the loss nor a typed value above 0. Generic textbook numbers, not
 * a description of any pot -- which is why the card labels them "default".
 */
export const PLANNING_DEFAULTS = {
  /** % of the **pre-boil** volume per hour; see `useBatchWaterVolumes`. */
  evapRate: 10,
  /** Litres left behind in the kettle: trub, chiller and hoses. */
  trubLoss: 2,
  /** Litres per kg of mashed grain (absorption and mash tun deadspace). */
  grainAbsorption: 1.0,
  /** % from grain to fermenter. Shown on the card; the water plan does not use it. */
  brewhouseEfficiency: 70,
} as const

export interface PlanningLosses {
  evapRate: PlanningFigure
  trubLoss: PlanningFigure
  grainAbsorption: PlanningFigure
  brewhouseEfficiency: PlanningFigure
}

/** The part of a profile `planningLosses` reads. */
export interface PlanningLossProfile {
  evap_rate?: number | null
  trub_chiller_loss?: number | null
  brewhouse_efficiency?: number | null
  measured_from_brews?: EquipmentMeasured | null
}

function finite(value: unknown): number | null {
  if (value === null || value === undefined || value === '') return null
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

/**
 * One figure, from the first of three sources that has it:
 *
 * 1. the pot's `measured_from_brews` mean, when at least one brew measured it
 *    (a measured 0 counts: it was measured);
 * 2. the typed profile value, but only above 0 -- a typed 0 means "not set".
 *    The Brewfather import left `evap_rate` at 0 on every live profile, and
 *    the planner used to read that 0 as "use 10" without saying so;
 * 3. the default above.
 */
function pick(
  measured: EquipmentMeasured | null | undefined,
  measuredKey: string,
  typed: unknown,
  fallback: number
): PlanningFigure {
  const figure = measured?.[measuredKey]
  const mean = finite(figure?.mean)
  const brews = Number(figure?.brews) || 0
  if (brews >= 1 && mean !== null && mean >= 0) {
    return { value: mean, source: 'measured', brews }
  }
  const typedValue = finite(typed)
  if (typedValue !== null && typedValue > 0) {
    return { value: typedValue, source: 'profile', brews: 0 }
  }
  return { value: fallback, source: 'default', brews: 0 }
}

/**
 * The loss figures a batch is planned from, each with its source.
 *
 * Grain absorption has no typed field on a profile, so it is measured or
 * default. The measured one is the whole mash loss (water in minus pre-boil)
 * per kg of mashed grain, which is exactly what the planner subtracts.
 */
export function planningLosses(equipment: PlanningLossProfile | null | undefined): PlanningLosses {
  const measured = equipment?.measured_from_brews
  return {
    evapRate: pick(measured, 'evaporation_pct_per_h', equipment?.evap_rate, PLANNING_DEFAULTS.evapRate),
    trubLoss: pick(measured, 'trub_chiller_loss_l', equipment?.trub_chiller_loss, PLANNING_DEFAULTS.trubLoss),
    grainAbsorption: pick(measured, 'grain_absorption_l_per_kg', null, PLANNING_DEFAULTS.grainAbsorption),
    brewhouseEfficiency: pick(
      measured,
      'brewhouse_efficiency_pct',
      equipment?.brewhouse_efficiency,
      PLANNING_DEFAULTS.brewhouseEfficiency
    ),
  }
}

/** "measured over 3 brews", "from profile" or "default". */
export function lossSourceLabel(figure: Pick<PlanningFigure, 'source' | 'brews'>): string {
  if (figure.source === 'measured') {
    return tx('measured over {0}', [plural(figure.brews, 'brew')])
  }
  return figure.source === 'profile' ? tx('from profile') : tx('default')
}

// ---------------------------------------------------------------------------
// The recipe's OG at the pot's measured efficiency (#457)
// ---------------------------------------------------------------------------

/**
 * What the batch's recipe copy planned its OG at: `batch.planned_og_basis`,
 * derived by the backend from the batch's own grain bill
 * (`modules/brew_losses.py::planned_og_basis`). Each figure is null when
 * unknown.
 */
export interface PlannedOgBasis {
  og: number | null
  efficiency_pct: number | null
  /**
   * Share of the OG's gravity points that kettle sugar and extract give: 0
   * for an all-grain bill. Those dissolve completely, so an efficiency does
   * not move them.
   */
  kettle_sugar_share: number | null
}

/**
 * The recipe's OG re-worked at another brewhouse efficiency, or null.
 *
 * Only the mashed part of the gravity moves with the efficiency:
 *
 *     points at E = points x ((1 - share) x E / planned + share)
 *
 * The split itself is the backend's extract maths; this is only the scaling.
 * It starts from the recipe's own OG, so whatever volume and losses the
 * recipe was written for stay as they are and only the efficiency changes.
 */
export function ogAtEfficiency(
  basis: PlannedOgBasis | null | undefined,
  efficiencyPct: number
): number | null {
  const og = finite(basis?.og)
  const planned = finite(basis?.efficiency_pct)
  const share = finite(basis?.kettle_sugar_share)
  if (og === null || og <= 1 || planned === null || planned <= 0 || share === null) return null
  if (share < 0 || share >= 1 || !Number.isFinite(efficiencyPct) || efficiencyPct <= 0) return null
  const points = (og - 1) * 1000
  const atEfficiency = points * ((1 - share) * (efficiencyPct / planned) + share)
  return 1 + atEfficiency / 1000
}

export interface MeasuredOgHint {
  /** The OG the recipe would reach at the pot's measured efficiency. */
  og: number
  /** That efficiency, with its source: always measured, over 1 or more brews. */
  efficiency: PlanningFigure
}

/**
 * "At your measured 74.2%: OG 1.059" -- but only when at least one brew on
 * this pot measured its brewhouse efficiency. A typed or default efficiency
 * is not a measurement and gets no hint: the recipe's own OG already rests
 * on a planned figure. Null too when the recipe's OG cannot be re-worked.
 */
export function measuredOgHint(
  basis: PlannedOgBasis | null | undefined,
  equipment: PlanningLossProfile | null | undefined
): MeasuredOgHint | null {
  const efficiency = planningLosses(equipment).brewhouseEfficiency
  if (efficiency.source !== 'measured' || efficiency.brews < 1 || efficiency.value <= 0) return null
  const og = ogAtEfficiency(basis, efficiency.value)
  return og === null ? null : { og, efficiency }
}

/** The part of a batch this needs. */
export interface EquipmentSelectionBatch {
  equipment_id?: number | string | null
}

export interface BatchEquipmentSelection {
  /** `v-model:open` for the selection dialog. */
  dialogOpen: Ref<boolean>
  /** The choices, ids normalised to strings. */
  profiles: Ref<EquipmentProfileSummary[]>
  /** True while `refresh` is in flight. */
  loading: Ref<boolean>
  /** The batch's equipment, for the card and the water/boil maths. */
  selected: Ref<EquipmentProfileSummary | null>
  /** The row ticked in the dialog -- a pick, not yet a save. */
  selectedId: Ref<string | null>
  /** Tick a row. */
  select: (equip: { id: string | number }) => void
  /** Write the ticked row to the batch and close the dialog. */
  confirm: () => void
  /** (Re)load the profile list. */
  refresh: () => Promise<void>
}

/** `String()`, except that nothing stays nothing. */
function asId(value: unknown): string | null {
  if (value === null || value === undefined || value === '') return null
  return String(value)
}

/**
 * @param batch        the batch being planned; its `equipment_id` is the truth
 * @param onSave       emits the `update-batch` payload the parent PUTs
 * @param loadProfiles fetches the raw `GET /equipment` rows (injected so the
 *                     component keeps owning the transport, and so the test
 *                     can hand over number ids like the API really sends)
 */
export function useBatchEquipmentSelection(
  batch: Ref<EquipmentSelectionBatch | null | undefined>,
  onSave: (payload: { equipment_id: number }) => void,
  loadProfiles: () => Promise<unknown[]>
): BatchEquipmentSelection {
  const dialogOpen = ref(false)
  const profiles = ref<EquipmentProfileSummary[]>([])
  const loading = ref(false)
  const selected = ref<EquipmentProfileSummary | null>(null)
  const selectedId = ref<string | null>(null)

  /** Rule 1: the one place an id crosses from JSON into this component. */
  function normalise(rows: unknown[]): EquipmentProfileSummary[] {
    return rows.map((row) => {
      const raw = row as Record<string, unknown>
      return { ...raw, id: String(raw.id) } as EquipmentProfileSummary
    })
  }

  async function refresh() {
    loading.value = true
    try {
      profiles.value = normalise(await loadProfiles())
    } catch (error) {
      // Same as before the extraction: the dialog's empty state is what the
      // brewer sees, and it already offers "Create Equipment Profile".
      console.error('Failed to fetch equipment profiles:', error)
    } finally {
      loading.value = false
    }
  }

  const batchEquipmentId = computed(() => asId(batch.value?.equipment_id))

  // Rule 2, and rule 3 in the early return. `immediate` so a list that is
  // already loaded (the dialog is reopened, or `<KeepAlive>` brought the card
  // back) restores without waiting for a change.
  watch(
    () => [batchEquipmentId.value, profiles.value] as const,
    ([wanted, list]) => {
      if (dialogOpen.value) return
      if (!wanted) {
        selected.value = null
        selectedId.value = null
        return
      }
      const match = list.find((equip) => equip.id === wanted)
      // A list that has not arrived yet must not clear a selection that has;
      // the watcher runs again when it does.
      if (!match) {
        if (list.length > 0) {
          selected.value = null
          selectedId.value = null
        }
        return
      }
      selected.value = match
      selectedId.value = match.id
    },
    { immediate: true }
  )

  function select(equip: { id: string | number }) {
    selectedId.value = String(equip.id)
  }

  function confirm() {
    const equip = profiles.value.find((row) => row.id === selectedId.value)
    if (!equip) return
    // Rule 4. `Number` rather than `parseInt`, so "2x" is refused instead of
    // being read as 2 and written to somebody else's brewhouse.
    const id = Number(equip.id)
    if (!Number.isInteger(id)) return
    selected.value = equip
    dialogOpen.value = false
    onSave({ equipment_id: id })
  }

  return {
    dialogOpen,
    profiles,
    loading,
    selected,
    selectedId,
    select,
    confirm,
    refresh,
  }
}
