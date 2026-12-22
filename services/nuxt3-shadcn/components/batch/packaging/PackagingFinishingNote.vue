<script setup lang="ts">
/**
 * What the packaging sheet says about a cider that was stabilised or
 * back-sweetened (docs/beverage-types.md). It adds no field and sends
 * nothing: the save is the sheet's, unchanged.
 *
 * - **The final ABV.** The alcohol was made before the sweetener went in, so
 *   "OG minus FG" understates it once the FG includes the sweetener. With
 *   the ABV box left empty the server stores the final ABV instead
 *   (`record_packaging`). This says which figure that will be: the server's
 *   own (`batch.finishing`), which holds while the OG in the sheet is the
 *   batch's. With another OG typed it says the figure is worked out on the
 *   save; no ABV formula lives in the browser (#428). A figure already in
 *   the ABV box (a batch packaged before it was sweetened comes back with
 *   its old one) is stored as it is, so the note offers to empty the box.
 * - **The warning.** A fermentable sweetener in a cider that was not
 *   stabilised, or was stabilised without sorbate, said before the save; the
 *   server says it again in the save's own warnings. (What priming would do
 *   to the cider is said beside the carbonation choice:
 *   PackagingCarbonationFields.vue.)
 *
 * Draws nothing for a beer, or for a cider with nothing to say.
 */
import { computed } from 'vue'
import { Button } from '@/components/ui/button'
import type { PackagingRaw } from '@/composables/packagingSheet'
import { parseGravity, stabilisedWording, type BatchFinishing } from '@/lib/finishing'

const props = defineProps<{
  finishing?: BatchFinishing | null
  raw: PackagingRaw
  /** The batch's stored OG, which the server's two ABVs were counted from. */
  measuredOg?: number | null
}>()

const typedOg = computed(() => parseGravity(props.raw.measured_og))
/** The server's ABVs, while the OG in the sheet is the one they were counted from. */
const abv = computed(() => {
  const given = props.finishing
  if (given?.fermented_abv == null || given.final_abv == null) return null
  if (typedOg.value == null || props.measuredOg == null) return null
  if (Math.abs(typedOg.value - props.measuredOg) >= 0.00005) return null
  return { fermented: given.fermented_abv, final: given.final_abv }
})
/** Another OG is typed than the batch's: the save works the final ABV out from it. */
const onSave = computed(
  () => !abv.value && typedOg.value != null && props.finishing?.gravity_before != null
)
/**
 * What the ABV box holds, as the note names it: a stored figure comes back
 * with all its decimals, so a number is shown to two. Empty when the box is.
 */
const heldAbv = computed(() => {
  const held = String(props.raw.measured_abv ?? '').trim()
  if (held === '') return ''
  const number = Number(held.replace(',', '.'))
  return Number.isFinite(number) ? String(Math.round(number * 100) / 100) : held
})
/**
 * The box is the sheet's (`raw`, which the fields above write to as well):
 * emptied, the save stores the final ABV. It is the brewer's to do, because
 * a figure typed there on purpose (a lab's) must not be dropped for him.
 */
function clearAbv() {
  props.raw.measured_abv = ''
}
</script>

<template>
  <div
    v-if="finishing && (finishing.back_sweetened || finishing.warning)"
    class="space-y-2"
    data-testid="packaging-finishing"
  >
    <p
      v-if="finishing.warning"
      class="flex items-start gap-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-900/20 dark:text-amber-200"
      role="alert"
      data-testid="packaging-refermentation-warning"
    >
      <Icon name="mdi:alert" class="mt-0.5 h-4 w-4 shrink-0" />
      <span>{{ finishing.warning }}</span>
    </p>
    <div
      v-if="finishing.back_sweetened && (abv || onSave)"
      class="rounded-md border bg-muted/40 p-3 text-sm"
      :data-testid="abv ? 'packaging-final-abv' : 'packaging-final-abv-on-save'"
    >
      <p>
        This cider was back-sweetened{{ finishing.stabilised ? ` and ${stabilisedWording(finishing)}` : '' }}<template
          v-if="abv"
        >: the fermentation made
          <span class="font-semibold tabular-nums">{{ abv.fermented.toFixed(1) }} %</span>, and
          what was added leaves a final ABV of
          <span class="font-semibold tabular-nums">{{ abv.final.toFixed(1) }} %</span></template>.
        <template v-if="heldAbv">
          The ABV box above holds {{ heldAbv }} %, and that is stored as it is.
        </template>
        <template v-else-if="abv">
          Leave the ABV box empty and that is what is stored; the OG and FG alone would understate
          it, because the FG now includes the sweetener.
        </template>
        <template v-else>
          Leave the ABV box empty and the save works out its final ABV: from the OG above down to
          the gravity before sweetening ({{ finishing.gravity_before!.toFixed(3) }}), thinned by
          what was added.
        </template>
      </p>
      <Button
        v-if="heldAbv"
        type="button"
        variant="outline"
        size="sm"
        class="mt-2 min-h-11 !px-3"
        data-testid="packaging-final-abv-clear"
        @click="clearAbv"
      >
        Empty the box, to store the final ABV
      </Button>
    </div>
    <p
      v-else-if="finishing.back_sweetened"
      class="rounded-md border bg-muted/40 p-3 text-sm"
      data-testid="packaging-final-abv-missing"
    >
      This cider was back-sweetened. Its final ABV needs the measured OG above and the gravity
      before sweetening (on the Back-sweeten step); without them the ABV is worked out from the
      OG and FG, which understates it.
    </p>
  </div>
</template>
