<script setup lang="ts">
/**
 * Treat must (optional): what goes into the must before the yeast, and the
 * wait before pitching.
 *
 * The card's body is the shared add-and-wait step
 * (steps/TreatAndWaitStep.vue), which the Stabilise step after fermentation
 * uses too; this gives it the must's words, its additives (`use` "Must") and
 * what it offers to add: Campden and pectic enzyme.
 */
import TreatAndWaitStep, { type TreatAndWaitTexts } from '@/components/batch/steps/TreatAndWaitStep.vue'
import type { BrewDayMiscLine } from '@/composables/brewDay'
import type { BatchStepRecord } from '@/lib/batchSteps'
import { MUST_TREATMENTS, MUST_USE } from '@/lib/must'
import { tx } from '@/lib/translate'

defineProps<{
  batchId?: number | string | null
  /** The batch's additives that go into the must (`use` "Must"). */
  additives: readonly BrewDayMiscLine[]
  /** The litres of must, for the suggested doses; null when not known. */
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
  listTitle: tx('Into the must'),
  listEmpty: tx('Nothing planned for the must yet.'),
  waitLabel: tx('Wait before pitching'),
  waitUntilLead: tx('Pitch the yeast from'),
  waitOver: tx('The wait is over: pitch the yeast.'),
  doneLabel: tx('Treated'),
  recordWithWait: tx('Must treated: start the wait'),
  recordWithoutWait: tx('Must treated'),
  notDone: tx('The must was not treated.'),
}
</script>

<template>
  <TreatAndWaitStep
    :batch-id="batchId"
    :additives="additives"
    :treatments="MUST_TREATMENTS"
    :use="MUST_USE"
    :litres="litres"
    :record="record"
    :wait-remaining-ms="waitRemainingMs"
    :default-wait-hours="defaultWaitHours"
    :texts="TEXTS"
    test-id="must-treat"
    list-test-id="must-additives"
    treatment-test-id="must-treatment"
    :busy="busy"
    :error="error"
    :read-only="readOnly"
    @record="$emit('record', $event)"
    @undo="$emit('undo')"
    @refetch="$emit('refetch')"
  >
    <template #intro>
      <p class="mb-3 text-sm text-muted-foreground">
        Fresh-pressed juice carries wild yeast and bacteria. Campden (sulphite) holds them back, and
        the must then waits about a day before the yeast goes in, so the sulphite does not hold your
        own yeast back too. Pasteurised shop juice needs none of this: leave the step out.
      </p>
    </template>
  </TreatAndWaitStep>
</template>
