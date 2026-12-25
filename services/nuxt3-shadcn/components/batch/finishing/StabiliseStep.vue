<script setup lang="ts">
/**
 * Stabilise (optional): sorbate and Campden once fermentation is over, so a
 * sweetened cider does not ferment again, and the wait before sweetening or
 * packaging.
 *
 * The card's body is the shared add-and-wait step
 * (steps/TreatAndWaitStep.vue), which Treat must uses too: the additives the
 * recipe planned for stabilising (`use` "Stabilise") are listed, sorbate and
 * Campden can be added here, and the record starts the same wait, with the
 * same countdown and the same task on the Brew Schedule.
 */
import { computed } from 'vue'
import TreatAndWaitStep, { type TreatAndWaitTexts } from '@/components/batch/steps/TreatAndWaitStep.vue'
import type { BrewDayMiscLine } from '@/composables/brewDay'
import type { BatchStepRecord } from '@/lib/batchSteps'
import { STABILISERS, STABILISE_RULE, STABILISE_USE } from '@/lib/finishing'
import { tx } from '@/lib/translate'

const props = defineProps<{
  batchId?: number | string | null
  /** The batch's additives that go in at stabilising (`use` "Stabilise"). */
  additives: readonly BrewDayMiscLine[]
  /**
   * What those additives say about sorbate, as the server reads them
   * (`finishing.sorbate`): true, false, or null with none listed.
   */
  sorbate?: boolean | null
  /** The litres of cider, for the suggested doses; null when not known. */
  litres: number | null
  record: BatchStepRecord | null
  /** What is left of the wait, in milliseconds; 0 when over or none. */
  waitRemainingMs: number
  /** The step's own wait, in hours (lib/beverageTypes.ts). */
  defaultWaitHours: number | null
  busy?: boolean
  error?: string | null
  readOnly?: boolean
}>()

defineEmits<{
  /** Record the step with this wait, in hours (0 for none). */
  record: [waitHours: number]
  undo: []
  /** An additive was added to the batch: read the batch again. */
  refetch: []
}>()

const TEXTS: TreatAndWaitTexts = {
  listTitle: tx('Into the cider'),
  listEmpty: tx('Nothing planned for stabilising yet.'),
  waitLabel: tx('Wait before sweetening'),
  waitUntilLead: tx('Back-sweeten or package from'),
  waitOver: tx('The wait is over: back-sweeten or package.'),
  doneLabel: tx('Stabilised'),
  recordWithWait: tx('Stabilised: start the wait'),
  recordWithoutWait: tx('Stabilised'),
  notDone: tx('The cider was not stabilised.'),
}

/**
 * Something is on the list and none of it is sorbate, or the step is recorded
 * with nothing listed. The first is the server's reading, the one its
 * re-fermentation warning follows; the second is only this hint.
 */
const sorbateMissing = computed(
  () => props.sorbate === false || (props.sorbate == null && props.record != null)
)
</script>

<template>
  <TreatAndWaitStep
    :batch-id="batchId"
    :additives="additives"
    :treatments="STABILISERS"
    :use="STABILISE_USE"
    :litres="litres"
    :record="record"
    :wait-remaining-ms="waitRemainingMs"
    :default-wait-hours="defaultWaitHours"
    :texts="TEXTS"
    test-id="stabilise"
    list-test-id="stabilise-additives"
    treatment-test-id="stabiliser"
    :busy="busy"
    :error="error"
    :read-only="readOnly"
    @record="$emit('record', $event)"
    @undo="$emit('undo')"
    @refetch="$emit('refetch')"
  >
    <template #intro>
      <p class="mb-2 text-sm text-muted-foreground">
        Stabilising keeps a sweetened cider from fermenting again. Do it once fermentation has
        finished and the cider has cleared, then wait about a day before you sweeten or package.
        A dry cider that gets no sweetener needs none of this: leave the step out.
      </p>
      <p
        class="mb-3 rounded-md border bg-muted/40 p-3 text-sm"
        data-testid="stabilise-rule"
      >
        <Icon name="mdi:information-outline" class="mr-1 inline h-4 w-4 align-text-bottom text-muted-foreground" />
        {{ STABILISE_RULE }}
      </p>
      <p
        v-if="sorbateMissing"
        class="mb-3 rounded-md border border-warn/40 bg-warn/10 p-3 text-sm text-foreground"
        role="alert"
        data-testid="stabilise-no-sorbate"
      >
        There is no sorbate on this batch. Without it the yeast can start again on anything
        fermentable you sweeten with.
      </p>
    </template>
  </TreatAndWaitStep>
</template>
