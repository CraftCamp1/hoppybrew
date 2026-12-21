<template>
  <div class="space-y-6">
    <!--
      The record itself, rendered by the one component that owns "what was
      actually recorded for this batch" (design note T7b2: extend
      `BatchMeasuredResults`, do not add a parallel summary card). Every field
      that was never recorded reads "not recorded" there -- which is most of
      them on the 33 imported batches.
    -->
    <BatchMeasuredResults :batch="batch" section="packaging" />

    <!-- Still carbonating in the keg: the same guide as on the conditioning
         page, so the regulator setting is where the brewer now looks. -->
    <BatchCarbonationGuide v-if="showCarbonationGuide" :batch="batch" />

    <Card>
      <CardHeader>
        <CardTitle>Packaged</CardTitle>
        <CardDescription data-testid="packaged-headline">
          {{ headline }}
        </CardDescription>
      </CardHeader>
      <CardContent class="space-y-3">
        <!--
          Only on a batch that is actually in packaging. Viewing a phase is not
          being in it, so this card is reachable on a batch archived in 2021,
          where "Mark Complete" is an invitation to press something that cannot
          work.
        -->
        <template v-if="canComplete">
          <!--
            Finishing needs a packaging record (#640): the server refuses
            `complete` for a batch with no packaging date. So Mark Complete is
            offered only to a batch that has one; without one, pressing it
            could only fetch that refusal.
          -->
          <Button
            v-if="hasRecord"
            class="h-11 w-full sm:w-auto"
            data-testid="mark-complete"
            @click="$emit('complete-batch')"
          >
            <Icon name="mdi:check-circle" class="mr-2 h-4 w-4" />
            Mark Complete
          </Button>
          <!--
            A batch moved into packaging without a record (before #640, or by
            hand) cannot use Package Beer either, which works only from
            conditioning (#664). This moves it back there -- a status change,
            which the server allows from packaging -- and the page follows it
            to the Conditioning phase, where Package Beer records the run and
            brings it back here with a record.
          -->
          <div
            v-else
            class="space-y-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-900/20 dark:text-amber-200"
            data-testid="no-packaging-record"
          >
            <p>
              This batch has no packaging record yet, and a batch is marked
              complete only once it has one. Move it back to conditioning,
              then record the run with <strong>Package Beer</strong>.
            </p>
            <Button
              variant="outline"
              class="h-11 w-full sm:w-auto"
              data-testid="back-to-conditioning"
              @click="$emit('back-to-conditioning')"
            >
              <Icon name="mdi:arrow-left" class="mr-2 h-4 w-4" />
              Back to conditioning
            </Button>
          </div>
          <!--
            The ready-to-drink date is a soft warning, never a block (design
            note 4.3): a refused transition because a date has not arrived
            yet is worse than a record with a gap. (The packaging record
            above is the one thing finishing does need.)
          -->
          <p
            v-if="hasRecord && daysUntilReady !== null"
            class="text-xs text-muted-foreground"
            data-testid="not-ready-warning"
          >
            You recorded {{ readyOn }} as the ready-to-drink date, which is
            {{ daysUntilReady }}
            {{ daysUntilReady === 1 ? 'day' : 'days' }} away. You can still
            mark it complete now.
          </p>
        </template>
        <p
          v-else
          class="text-sm text-muted-foreground"
          data-testid="packaged-readonly-note"
        >
          You are looking at this batch's packaging record.
        </p>
      </CardContent>
    </Card>

    <!-- The whole batch's trend, with the keg readings added by hand. -->
    <FermentationTracker
      :batch-id="batch.id"
      phase="conditioning"
      :conditioning-start="batch.conditioning_start_date ?? null"
      :packaged-on="batch.packaging_date ?? null"
      :as-brewed="batch.as_brewed ?? null"
    />
  </div>
</template>

<script setup lang="ts">
/**
 * The packaged phase card (T7b2, wording corrected in T7d).
 *
 * This was 37 lines saying "Packaged phase component - placeholder for now"
 * above a Mark Complete button, which meant the packaging record a brewer had
 * just entered was nowhere on screen. It now shows the record and keeps the
 * one action.
 *
 * T7d's point 5: **the wording follows `batch.status`, not the phase being
 * viewed.** It used to read "Beer has been packaged and is carbonating" on a
 * batch archived in 2021 -- present tense about something that finished five
 * years ago, offered next to a button that could not work. A finished batch
 * now reads as finished and is told only what it is, not what to do.
 *
 * While a kegged batch is still carbonating, the conditioning page's
 * carbonation guide is shown here too, and under the card the whole batch's
 * trend with the keg readings (`FermentationTracker`, `phase="conditioning"`).
 */
import { formatDate } from '@/lib/dates'
import { computed } from 'vue'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Icon } from '#components'
import BatchMeasuredResults from '@/components/batch/BatchMeasuredResults.vue'
import BatchCarbonationGuide from '@/components/batch/BatchCarbonationGuide.vue'
import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import { showsCarbonationGuide } from '@/lib/carbonationGuide'
import type { Batch } from '@/composables/useBatches'

const props = defineProps<{ batch: Batch }>()
defineEmits<{
  'complete-batch': []
  'back-to-conditioning': []
  'update-batch': [data: Partial<Batch>]
}>()

/** Kegged and carbonating: the regulator setting still matters. */
const showCarbonationGuide = computed(() => showsCarbonationGuide(props.batch))

/** Viewing this phase is not being in it; only a packaging batch can finish. */
const canComplete = computed(() => props.batch?.status === 'packaging')

/** The packaging record is its date: `POST /batches/{id}/package` requires it (#640). */
const hasRecord = computed(() => Boolean(props.batch?.packaging_date))

/**
 * Whole days from today to the recorded ready-to-drink date, or null when
 * there is no date to count to -- rather than 0, which would read as "ready
 * today" for every batch that has never been given one.
 */
const daysUntilReady = computed<number | null>(() => {
  const recorded = props.batch?.ready_to_drink_date
  if (!recorded) return null
  const ready = new Date(`${String(recorded).slice(0, 10)}T00:00:00`)
  if (Number.isNaN(ready.getTime())) return null
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const days = Math.round((ready.getTime() - today.getTime()) / 86400000)
  return days > 0 ? days : null
})

/** The recorded ready-to-drink date as a brewer reads it, or null. */
const readyOn = computed<string | null>(() => {
  const recorded = props.batch?.ready_to_drink_date
  if (!recorded) return null
  return formatDate(String(recorded).slice(0, 10), { empty: '' }) || null
})

/**
 * The card's one-line description, in the tense the batch is actually in.
 *
 * Four cases, and the last two are the T7d fix: a `complete` or `archived`
 * batch is not carbonating, and saying it is on a beer that was drunk years
 * ago is the same class of mistake as showing a missing value as 0.
 */
const headline = computed(() => {
  const status = props.batch?.status
  if (status === 'complete' || status === 'archived') {
    return 'This beer was packaged and is finished.'
  }
  if (!canComplete.value) {
    return 'The packaging record for this batch.'
  }
  // Not "Packaged. It is carbonating.": nothing says it was packaged (#664).
  if (!hasRecord.value) {
    return 'In packaging, but no packaging run is recorded.'
  }
  if (props.batch?.ready_to_drink_date && daysUntilReady.value === null) {
    return 'This beer should be ready to drink.'
  }
  return 'Packaged. It is carbonating.'
})
</script>
