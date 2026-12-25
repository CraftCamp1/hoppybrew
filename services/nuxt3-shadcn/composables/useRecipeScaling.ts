/**
 * Scaling a recipe to a different batch size (#452).
 *
 * The owner's words: *"if i however do have a recipe which is scaled to lets say
 * 15 liters, and id like to scale it up to 50 liters, it would be very helpful
 * to have a auto scaling button."*
 *
 * The backend could already compute a scaled recipe before this existed, and
 * could not save one -- `POST /recipes/{id}/scale` returned the new numbers
 * and wrote nothing, and nothing in the frontend called it. So there was no
 * button at all. This composable plus `POST /recipes/{id}/scale/apply` is the
 * missing half, and the rules live here rather than in the sheet for the
 * reason `useBatchEquipmentSelection` was extracted: a component cannot be
 * unit-tested and this arithmetic is exactly what needs to be.
 *
 * The rules:
 *
 * 1. **The target is held as the string the box gives.** `v-model.number` on
 *    an emptied number input yields `NaN`, which cannot be told apart from a
 *    deliberate 0 -- and 0 litres is the one target that must be refused
 *    rather than silently read as "leave it alone". Same reasoning as
 *    `BatchTasteSheet`'s rating box.
 * 2. **No factor without both volumes.** A recipe with no `batch_size` has no
 *    starting point, so the sheet says so and offers nothing to press. 0 is
 *    not a stand-in for a missing volume: it would make every factor
 *    infinite.
 * 3. **Scaling is shown as before -> after, never as a bare new number.** The
 *    point a brewer needs to see is that OG, IBU and colour come out the
 *    *same*; a column of new weights alone does not say that.
 * 4. **The estimates are expected to be unchanged, and that is asserted here
 *    too.** `beerIsUnchanged` compares the preview's metrics with the
 *    recipe's own. It is shown as reassurance when it holds, and as a warning
 *    when it does not -- because if scaling ever did move OG or IBU, that is
 *    the single most important thing on the screen and not something to find
 *    out after brewing.
 * 5. **Yeast is flagged, not silently trusted.** The stored amount scales
 *    like everything else, but pitching is not linear in packets. The sheet
 *    says so instead of presenting "1.4 packets" as an answer.
 * 6. **Both columns come from the same calculator.** "Now" is the scale
 *    endpoint called at the size the recipe already is, not the recipe's
 *    stored estimates. Live recipe 18's stored `ibu` is Brewfather's 89.2
 *    while this app's Tinseth sum over the same hops is 96.9, so a table
 *    reading stored-against-computed showed an 8 IBU jump that had nothing to
 *    do with scaling -- and rule 4 then flagged a change, correctly, for
 *    entirely the wrong reason. Found on the preview, not in a unit test, and
 *    it is the reason the sheet makes two requests rather than one.
 *
 * Why uniform scaling is the right maths at all: gravity points are
 * `(weight x yield x efficiency) / volume` (Palmer, *How to Brew* 3rd ed.
 * ch. 12), Tinseth IBU is `utilisation x alpha mg/litre`, and Morey colour
 * takes MCU = `weight x colour / volume`. Every one has the factor top and
 * bottom, so it cancels: the beer does not change, only how much of it there
 * is. `modules/recipe_scaling.py` carries the same note on the writing side.
 */

import { computed, ref, type Ref } from 'vue'
import { tx, uiLocale } from '@/lib/translate'

/** One amount, before and after, as the preview table renders it. */
export interface ScaledAmountRow {
  kind: string
  name: string
  unit: string
  before: number | null
  after: number | null
}

/** The estimates that must come out unchanged. */
export interface ScaleMetrics {
  abv: number | null
  ibu: number | null
  srm: number | null
}

/** `POST /recipes/{id}/scale` as this composable reads it. */
export interface ScalePreview {
  original_batch_size: number
  target_batch_size: number
  scale_factor: number
  scaled_recipe: Record<string, unknown>
  metrics: ScaleMetrics
}

/**
 * The unit each collection's `amount` is stored in. These are the Brewfather
 * conventions the backend calculators already assume: kilograms for
 * fermentables, grams for hops. Written down because a table that labelled hop
 * grams as kilograms would be a 1000x error nobody would notice until
 * brew day.
 */
const AMOUNT_UNITS = {
  fermentables: 'kg',
  hops: 'g',
  miscs: 'g',
  yeasts: 'g',
} as const

const COLLECTION_LABELS = {
  fermentables: tx('Fermentables'),
  hops: tx('Hops'),
  miscs: tx('Miscellaneous'),
  yeasts: tx('Yeast'),
}

type CollectionKey = keyof typeof AMOUNT_UNITS

/** A finite number, or null for anything else -- including NaN and "". */
export function finiteOrNull(value: unknown): number | null {
  if (value === null || value === undefined || value === '') return null
  const n = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(n) ? n : null
}

/**
 * A volume as it reads in the UI: at most two decimals, no trailing zeroes.
 *
 * `null` comes back as a dash rather than 0, because a recipe with no batch
 * size has no batch size -- showing 0 L would be a number the brewer never typed
 * (a standing rule: never show a missing value as 0).
 */
export function formatQuantity(value: number | null, unit = ''): string {
  if (value === null) return '--'
  const rounded = Math.round(value * 100) / 100
  const text = rounded.toLocaleString(uiLocale('en-GB'), { maximumFractionDigits: 2 })
  return unit ? `${text} ${unit}` : text
}

/**
 * How far an estimate may move before it counts as changed: half of the last
 * digit it is displayed at.
 *
 * So gravity, shown to three decimals, tolerates 0.0005 -- half a gravity
 * point -- while IBU, shown whole, tolerates half a unit. "Unchanged" then
 * means exactly what the brewer sees: the number still renders the same.
 */
export function toleranceFor(digits: number): number {
  return 0.5 * Math.pow(10, -digits)
}

/** The fields of an ingredient line the amount table reads. */
interface AmountItem {
  name?: string | null
  amount?: unknown
}

/**
 * The fields of a recipe scaling reads: its size, whether it is a batch's
 * copy, and the ingredient lists. A `Recipe` and a plain record both fit.
 */
export type ScalableRecipe = Partial<Record<CollectionKey | 'batch_size' | 'is_batch', unknown>>

/** Build the before/after rows for one recipe and its scaled preview. */
export function buildAmountRows(
  recipe: ScalableRecipe | null,
  scaled: Record<string, unknown> | null
): ScaledAmountRow[] {
  if (!recipe) return []
  const rows: ScaledAmountRow[] = []
  for (const key of Object.keys(AMOUNT_UNITS) as CollectionKey[]) {
    const beforeList = recipe[key]
    const afterList = scaled?.[key]
    const before: (AmountItem | null | undefined)[] = Array.isArray(beforeList) ? beforeList : []
    const after: (AmountItem | null | undefined)[] = Array.isArray(afterList) ? afterList : []
    before.forEach((item, index) => {
      // Matched by position, which is how the backend returns them: it copies
      // each collection in order and changes only `amount`. Matching by name
      // would collapse two additions of the same hop at different times into
      // one row -- and a recipe with Citra at 10 min and Citra at flameout is
      // completely ordinary.
      rows.push({
        kind: COLLECTION_LABELS[key],
        name: item?.name || 'Unnamed',
        unit: AMOUNT_UNITS[key],
        before: finiteOrNull(item?.amount),
        after: finiteOrNull(after[index]?.amount),
      })
    })
  }
  return rows
}

export function useRecipeScaling(recipe: Ref<ScalableRecipe | null>) {
  /** The box's contents, verbatim. See rule 1. */
  const targetInput = ref('')
  const preview = ref<ScalePreview | null>(null)
  /**
   * The same endpoint at the size the recipe already is, i.e. a factor of 1.
   *
   * It is what the "Now" column shows, so both columns are the app's own
   * arithmetic and the only difference between them is the scaling. See rule 6
   * and `metricComparison`.
   */
  const baseline = ref<ScalePreview | null>(null)
  const previewing = ref(false)
  const applying = ref(false)
  const errorMessage = ref<string | null>(null)

  /** The volume the recipe is written for, or null when it has none. */
  const currentBatchSize = computed(() => finiteOrNull(recipe.value?.batch_size))

  /** The volume the brewer typed, or null while the box is empty or junk. */
  const targetBatchSize = computed(() => {
    const value = finiteOrNull(targetInput.value)
    return value !== null && value > 0 ? value : null
  })

  const scaleFactor = computed(() => {
    const from = currentBatchSize.value
    const to = targetBatchSize.value
    if (from === null || to === null || from <= 0) return null
    return to / from
  })

  /**
   * A recipe the app cannot scale, with the sentence saying why -- so the
   * sheet explains itself instead of showing a disabled button.
   */
  const blockedReason = computed(() => {
    if (!recipe.value) return tx('No recipe loaded.')
    if (currentBatchSize.value === null || currentBatchSize.value <= 0) {
      return (
        tx('This recipe does not say what batch size it is written for, so there is nothing to scale from. Set its batch size first.')
      )
    }
    if (recipe.value.is_batch) {
      return (
        tx('This is the recipe a batch was brewed from. Its amounts are a record of that brew, so they cannot be changed -- scale the recipe it came from instead.')
      )
    }
    return null
  })

  const canScale = computed(
    () =>
      blockedReason.value === null &&
      scaleFactor.value !== null &&
      // Scaling to the size it already is would write a snapshot and change
      // nothing, which is a confusing thing for a button to do.
      Math.abs(scaleFactor.value - 1) > 1e-9
  )

  const amountRows = computed(() =>
    buildAmountRows(recipe.value, preview.value?.scaled_recipe ?? null)
  )

  /**
   * The estimates now, beside the estimates after scaling.
   *
   * Both columns come from a **preview**, not from the recipe's stored
   * numbers, and that is the correction the preview run forced (see rule 6 in
   * the module note). The stored `ibu` on live recipe 18 is Brewfather's 89.2
   * while this app's Tinseth sum over the same hops is 96.9, so putting the
   * stored value in "Now" and the app's in "After scaling" showed an 8 IBU
   * jump that scaling had nothing to do with -- and `beerIsUnchanged` then
   * correctly reported a change, for entirely the wrong reason.
   *
   * `baseline` is the same endpoint called at the size the recipe already is,
   * so the two columns are computed by the same code and the only difference
   * between them is the scaling. Gravity is read off the scaled recipe rather
   * than the metrics because the endpoint carries OG/FG through untouched,
   * which is the point.
   */
  const metricComparison = computed(() => {
    const now = baseline.value
    const after = preview.value
    return [
      {
        label: tx('Original gravity'),
        before: finiteOrNull(now?.scaled_recipe?.og),
        after: finiteOrNull(after?.scaled_recipe?.og),
        digits: 3,
      },
      {
        label: tx('Final gravity'),
        before: finiteOrNull(now?.scaled_recipe?.fg),
        after: finiteOrNull(after?.scaled_recipe?.fg),
        digits: 3,
      },
      {
        label: 'ABV',
        before: finiteOrNull(now?.metrics?.abv),
        after: finiteOrNull(after?.metrics?.abv),
        digits: 1,
      },
      {
        label: 'IBU',
        before: finiteOrNull(now?.metrics?.ibu),
        after: finiteOrNull(after?.metrics?.ibu),
        digits: 0,
      },
      {
        label: tx('Colour (SRM)'),
        before: finiteOrNull(now?.metrics?.srm),
        after: finiteOrNull(after?.metrics?.srm),
        digits: 1,
      },
    ]
  })

  /**
   * True when every estimate that both sides have came out the same. See rule
   * 4: this is the claim scaling makes, so it is checked rather than assumed.
   *
   * A pair where either side is missing is skipped rather than counted as a
   * difference -- a recipe with no stored IBU is not evidence that scaling
   * changed it.
   *
   * The tolerance is **per metric**, derived from the precision each one is
   * shown at, and that is not a detail. One shared tolerance was the first
   * version of this and it was wrong: 0.05 is sensible for ABV and colour and
   * absurd for gravity, where it spans 50 gravity points -- so OG moving from
   * 1.055 to 1.042 would have been reported as "unchanged, as it should be".
   * Tying the tolerance to `digits` makes the rule one a brewer can read off
   * the screen: unchanged means *it still renders the same*.
   */
  const beerIsUnchanged = computed(() => {
    if (!preview.value) return null
    const pairs = metricComparison.value.filter(
      (row) => row.before !== null && row.after !== null
    )
    if (!pairs.length) return null
    return pairs.every(
      (row) =>
        Math.abs((row.after as number) - (row.before as number)) <
        toleranceFor(row.digits)
    )
  })

  /** Reset to a freshly opened sheet, prefilled with the current size. */
  function reset() {
    const current = currentBatchSize.value
    targetInput.value = current === null ? '' : String(current)
    preview.value = null
    baseline.value = null
    errorMessage.value = null
    previewing.value = false
    applying.value = false
  }

  return {
    targetInput,
    preview,
    baseline,
    previewing,
    applying,
    errorMessage,
    currentBatchSize,
    targetBatchSize,
    scaleFactor,
    blockedReason,
    canScale,
    amountRows,
    metricComparison,
    beerIsUnchanged,
    reset,
  }
}
