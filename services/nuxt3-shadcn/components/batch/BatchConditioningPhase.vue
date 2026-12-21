<template>
  <div class="space-y-6">
    <!-- 1. The summary ---------------------------------------------------- -->
    <Card data-testid="conditioning-summary">
      <CardHeader>
        <CardTitle>Conditioning</CardTitle>
        <CardDescription data-testid="conditioning-headline">
          {{ headline }}
        </CardDescription>
      </CardHeader>
      <CardContent class="space-y-4">
        <!--
          Days in conditioning, derived from the start date and nothing else.
          Hidden rather than shown as 0 when there is no start date: a batch
          that has never been dated has not been conditioning for no days.
        -->
        <div
          v-if="daysInConditioning !== null"
          class="rounded-lg border border-border bg-muted/30 p-4"
          data-testid="conditioning-days"
        >
          <p class="text-xs text-muted-foreground">In conditioning</p>
          <p class="text-3xl font-bold">
            {{ daysInConditioning }}
            <span class="text-base font-normal">{{
              daysInConditioning === 1 ? 'day' : 'days'
            }}</span>
          </p>
        </div>

        <dl class="divide-y divide-border" data-testid="conditioning-record">
          <div
            v-for="row in rows"
            :key="row.label"
            class="flex items-baseline justify-between gap-4 py-2"
          >
            <dt class="text-sm text-muted-foreground">{{ row.label }}</dt>
            <dd v-if="row.value" class="text-sm font-semibold text-right">
              {{ row.value }}
            </dd>
            <!-- Never 0, and never a bare dash that reads like a value. -->
            <dd v-else class="text-sm italic text-muted-foreground text-right">
              not recorded
            </dd>
          </div>
        </dl>

        <!-- Notes get their own block: a paragraph does not fit a value row. -->
        <div class="space-y-1">
          <p class="text-sm text-muted-foreground">Notes</p>
          <p
            v-if="batch?.conditioning_notes"
            class="whitespace-pre-line text-sm"
            data-testid="conditioning-notes-text"
          >
            {{ batch.conditioning_notes }}
          </p>
          <p v-else class="text-sm italic text-muted-foreground">not recorded</p>
        </div>

        <div class="flex flex-wrap gap-2">
          <Button
            variant="outline"
            class="h-11 w-full sm:w-auto"
            data-testid="open-conditioning-sheet"
            @click="showConditioningSheet = true"
          >
            <Icon name="mdi:pencil" class="mr-2 h-4 w-4" />
            Edit
          </Button>
          <Button
            v-if="conditioningNow && hasRecord"
            variant="outline"
            class="h-11 w-full sm:w-auto"
            data-testid="edit-packaging"
            @click="openPackaging(null)"
          >
            <Icon name="mdi:bottle-wine" class="mr-2 h-4 w-4" />
            Edit packaging
          </Button>
          <!--
            Finishing needs a packaging record (#640): the server refuses
            `complete` for a batch with no packaging date, so Finish waits for
            one. Without it, the prompt below is the way.
          -->
          <Button
            v-if="conditioningNow && hasRecord"
            class="h-11 w-full sm:w-auto"
            data-testid="finish-batch"
            @click="$emit('complete-batch')"
          >
            <Icon name="mdi:check-circle" class="mr-2 h-4 w-4" />
            Finish
          </Button>
        </div>
        <!--
          The ready-to-drink date is a soft warning, never a block (design
          note 4.3): a refused transition because a date has not arrived yet
          is worse than a record with a gap.
        -->
        <p
          v-if="conditioningNow && hasRecord && daysUntilReady !== null"
          class="text-xs text-muted-foreground"
          data-testid="not-ready-warning"
        >
          You recorded {{ readyOn }} as the ready-to-drink date, which is
          {{ daysUntilReady }} {{ daysUntilReady === 1 ? 'day' : 'days' }}
          away. You can still finish it now.
        </p>
      </CardContent>
    </Card>

    <!-- 2. How it is packaged decides the second card --------------------- -->
    <Card v-if="guide === 'prompt'" data-testid="packaging-prompt">
      <CardHeader>
        <CardTitle>How did you package it?</CardTitle>
        <CardDescription>
          Record the kegs or bottles, and this page shows what to do next.
          The batch stays in conditioning.
        </CardDescription>
      </CardHeader>
      <CardContent class="flex flex-wrap gap-2">
        <Button
          class="h-11 w-full sm:w-auto"
          data-testid="prompt-kegs"
          @click="openPackaging('keg')"
        >
          <Icon name="mdi:keg" class="mr-2 h-4 w-4" />
          Kegs
        </Button>
        <Button
          class="h-11 w-full sm:w-auto"
          data-testid="prompt-bottles"
          @click="openPackaging('bottles')"
        >
          <Icon name="mdi:bottle-wine" class="mr-2 h-4 w-4" />
          Bottles
        </Button>
      </CardContent>
    </Card>

    <!-- Kegs: regulator pressure and keg temperature. -->
    <BatchCarbonationGuide v-else-if="guide === 'keg'" :batch="batch" />

    <!-- Bottles: the priming record and when to test one. -->
    <Card v-else-if="guide === 'bottles'" data-testid="bottle-conditioning">
      <CardHeader>
        <CardTitle>Bottle conditioning</CardTitle>
        <CardDescription data-testid="bottle-guidance">
          Keep the bottles at 18–22 °C for about 2–3 weeks, then chill one and
          test it.
        </CardDescription>
      </CardHeader>
      <CardContent class="space-y-3">
        <dl class="divide-y divide-border" data-testid="priming-record">
          <div
            v-for="row in primingRows"
            :key="row.label"
            class="flex items-baseline justify-between gap-4 py-2"
          >
            <dt class="text-sm text-muted-foreground">{{ row.label }}</dt>
            <dd v-if="row.value" class="text-sm font-semibold text-right">
              {{ row.value }}
            </dd>
            <dd v-else class="text-sm italic text-muted-foreground text-right">
              not recorded
            </dd>
          </div>
        </dl>
        <p v-if="testOn" class="text-sm" data-testid="bottle-test-date">
          Test a bottle on <strong>{{ testOn }}</strong>.
        </p>
      </CardContent>
    </Card>

    <!-- 3. The trend for the whole batch, with where conditioning began, and
         the readings added by hand under it. -->
    <FermentationTracker
      :batch-id="batch.id"
      phase="conditioning"
      :conditioning-start="batch.conditioning_start_date ?? null"
      :packaged-on="batch.packaging_date ?? null"
      :as-brewed="batch.as_brewed ?? null"
    />

    <BatchConditioningSheet
      v-model:open="showConditioningSheet"
      :batch="batch"
      @saved="$emit('conditioning-saved')"
    />

    <BatchPackagingSheet
      v-model:open="showPackagingSheet"
      :batch="batch"
      :record-only="true"
      :preset="packagingPreset"
      @packaged="$emit('packaged')"
    />
  </div>
</template>

<script setup lang="ts">
/**
 * The conditioning phase (T7c, reworked for 2.3.0).
 *
 * Kegging or bottling is the step from fermentation into conditioning, and
 * the beer conditions and carbonates in the keg or the bottle. So this page
 * follows how it was packaged, in three cards:
 *
 *  1. **The summary**: how it was packaged (kegs or bottles, and the volume),
 *     when conditioning started (the packaging date), days in conditioning,
 *     the temperature, the ready-to-drink date and the notes. Edit opens the
 *     conditioning sheet; Finish moves the batch to complete.
 *  2. **What to do next**, by the packaging record (`lib/conditioningPage.ts`):
 *     for kegs the carbonation guide, for bottles the priming record and when
 *     to test a bottle, and with no record yet one prompt -- "How did you
 *     package it? Kegs / Bottles" -- that opens the packaging sheet in its
 *     record-only mode. A batch moved here with the plain status button has
 *     no record until then.
 *  3. **The trend** for the whole batch (`FermentationTracker` with
 *     `phase="conditioning"`), where readings are added by hand.
 *
 * What it deliberately does not do:
 *
 *  - **Invent a date.** Every empty field reads "not recorded", and the
 *    "days in conditioning" panel is absent rather than 0 when there is no
 *    start date.
 *  - **Show a temperature twice.** For a kegged beer the conditioning
 *    temperature is the keg temperature, and the guide shows and edits it; the
 *    summary row appears only when the guide does not.
 *  - **Show cold crash and dry hop.** They happen in the fermenter, and the
 *    fermentation page's plan already shows them.
 */
import { formatDate } from '@/lib/dates'
import { computed, ref } from 'vue'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Icon } from '#components'
import BatchConditioningSheet from '@/components/batch/BatchConditioningSheet.vue'
import BatchPackagingSheet from '@/components/batch/BatchPackagingSheet.vue'
import BatchCarbonationGuide from '@/components/batch/BatchCarbonationGuide.vue'
import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import {
  SUGAR_TEXT,
  bottleTestDate,
  conditioningGuide,
  daysUntil,
  hasPackagingRecord,
  isConditioningNow,
  packagedIntoText,
} from '@/lib/conditioningPage'
import type { PackagingPreset } from '@/composables/packagingSheet'
import type { Batch } from '@/composables/useBatches'

const props = defineProps<{ batch: Batch }>()

defineEmits<{
  /** A packaging record was saved; the parent refetches the batch. */
  packaged: []
  /** The conditioning record was saved; the parent refetches the batch. */
  'conditioning-saved': []
  /** Finish: the parent moves the batch to complete. */
  'complete-batch': []
  'update-batch': [data: Partial<Batch>]
}>()

const showConditioningSheet = ref(false)
const showPackagingSheet = ref(false)
const packagingPreset = ref<PackagingPreset | null>(null)

/** Open the record-only packaging sheet, with "Kegs" or "Bottles" if picked. */
function openPackaging(preset: PackagingPreset | null) {
  packagingPreset.value = preset
  showPackagingSheet.value = true
}

/** Viewing a phase is not being in it: only a conditioning batch acts here. */
const conditioningNow = computed(() => isConditioningNow(props.batch))
const hasRecord = computed(() => hasPackagingRecord(props.batch))
const guide = computed(() => conditioningGuide(props.batch))

/** A date column as a brewer reads it, or null when the column is empty. */
function fmtDate(value: unknown): string | null {
  if (!value) return null
  return formatDate(String(value).slice(0, 10), { empty: '' }) || null
}

/**
 * Whole days from the recorded start date to today, or null.
 *
 * Null -- so the panel disappears -- when there is no start date, and also for
 * a start date in the future, which is a correction in progress rather than a
 * beer that has been conditioning for minus three days. Day 1 is the day it
 * went in, which is how a brewer counts.
 */
const daysInConditioning = computed<number | null>(() => {
  const recorded = props.batch?.conditioning_start_date ?? props.batch?.packaging_date
  if (!recorded) return null
  const start = new Date(`${String(recorded).slice(0, 10)}T00:00:00`)
  if (Number.isNaN(start.getTime())) return null
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const days = Math.round((today.getTime() - start.getTime()) / 86400000) + 1
  return days >= 1 ? days : null
})

const daysUntilReady = computed(() => daysUntil(props.batch?.ready_to_drink_date))
const readyOn = computed(() => fmtDate(props.batch?.ready_to_drink_date))

const rows = computed(() => {
  const b: Partial<Batch> = props.batch ?? {}
  const rows: { label: string; value: string | null }[] = [
    { label: 'Packaged into', value: packagedIntoText(b) },
    {
      label: 'Started',
      value: fmtDate(b.conditioning_start_date) ?? fmtDate(b.packaging_date),
    },
  ]
  // The keg temperature is in the guide; once on the page is enough.
  if (guide.value !== 'keg') {
    rows.push({
      label: 'Temperature',
      value:
        b.conditioning_temp_c == null ? null : `${Number(b.conditioning_temp_c)} °C`,
    })
  }
  rows.push({ label: 'Ready to drink', value: fmtDate(b.ready_to_drink_date) })
  return rows
})

const primingRows = computed(() => {
  const b: Partial<Batch> = props.batch ?? {}
  return [
    {
      label: 'Priming sugar',
      value: b.priming_sugar_type ? SUGAR_TEXT[b.priming_sugar_type] ?? b.priming_sugar_type : null,
    },
    {
      label: 'Amount',
      value: b.priming_sugar_g == null ? null : `${Number(b.priming_sugar_g)} g`,
    },
    {
      label: 'Target carbonation',
      value: b.target_co2_volumes == null ? null : `${Number(b.target_co2_volumes)} volumes`,
    },
  ]
})

const testOn = computed(() => fmtDate(bottleTestDate(props.batch)))

/**
 * The card's one-line description.
 *
 * It says what is actually known, in the tense the batch is in: a finished
 * batch viewed here is told what it was, not what to do.
 */
const headline = computed(() => {
  if (!conditioningNow.value) return 'The conditioning record for this batch.'
  if (!hasRecord.value) {
    return 'Conditioning. How it was packaged is not recorded yet.'
  }
  if (props.batch?.ready_to_drink_date && daysUntilReady.value === null) {
    return 'This beer should be ready to drink.'
  }
  switch (props.batch?.package_type) {
    case 'keg':
      return 'Conditioning in kegs.'
    case 'bottles':
      return 'Conditioning in bottles.'
    case 'both':
      return 'Conditioning in kegs and bottles.'
    default:
      return 'Conditioning.'
  }
})
</script>
