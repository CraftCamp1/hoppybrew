<script setup lang="ts">
/**
 * The conditioning page's Setup view: what is set once and looked up now
 * and then, out of the way of the chart.
 *
 * - **Packaging**: how the beer was packaged, with "Edit packaging"; or,
 *   with no record yet, the one prompt -- "How did you package it? Kegs /
 *   Bottles" -- that opens the packaging sheet in its record-only mode.
 * - **Carbonation**: for kegs the carbonation guide (target volumes and keg
 *   temperature, and the regulator pressure they give); for bottles the
 *   priming record, the 18-22 °C they carbonate at and when to test one.
 * - **CO2 in the beer at packaging**: where the carbonation estimate starts.
 *   Shown with the estimate's own figure; the brewer can enter theirs
 *   (`batches.packaged_co2_volumes`) and hand it back to the estimate.
 * - **Dates and notes**: started, ready to drink, the notes; "Edit" opens
 *   the conditioning sheet. The tastings so far are here too
 *   (`BatchTastings`), the same ones as on the finished batch.
 *
 * Nothing here invents a value: an empty field reads "not recorded". A
 * viewer, and anyone looking back at a finished batch, sees the record
 * without the buttons.
 */
import { computed, ref, watch } from 'vue'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Icon } from '#components'
import BatchCarbonationGuide from '@/components/batch/BatchCarbonationGuide.vue'
import BatchTastings from '@/components/batch/BatchTastings.vue'
import { useBatches, type Batch } from '@/composables/useBatches'
import type { CarbonationEstimate } from '@/composables/fermentationSeries/conditioning'
import type { PackagingPreset } from '@/composables/packagingSheet'
import type { EstimateFormat } from '@/lib/carbonationEstimate'
import { formatDate } from '@/lib/dates'
import {
  SUGAR_TEXT,
  bottleTestDate,
  conditioningGuide,
  conditioningStartDay,
  hasPackagingRecord,
  isBottleConditioned,
  kegsText,
  packagedIntoText,
} from '@/lib/conditioningPage'
import { useBeverageNoun } from '@/composables/useBeverageNoun'
import { tx } from '@/lib/translate'

// What the batch on screen makes, for the sentences below: "beer", "cider".
const { noun } = useBeverageNoun()

const props = defineProps<{
  batch: Batch
  estimate: CarbonationEstimate | null
  format: EstimateFormat
  /** The beer is conditioning now and the user may change it. */
  canAct: boolean
}>()

const emit = defineEmits<{
  /** Open the record-only packaging sheet, with "Kegs" or "Bottles" if picked. */
  'open-packaging': [preset: PackagingPreset | null]
  /** Open the conditioning sheet (start date, temperature, notes). */
  'open-conditioning': []
  /** A tasting was added, changed or deleted. */
  'taste-saved': []
}>()

const { updateCarbonationPlan } = useBatches()

const hasRecord = computed(() => hasPackagingRecord(props.batch))
const guide = computed(() => conditioningGuide(props.batch))
const bottles = computed(() => hasRecord.value && isBottleConditioned(props.batch))

/** A date column as a brewer reads it, or null when the column is empty. */
const day = (value: unknown): string | null =>
  value ? formatDate(String(value).slice(0, 10), { empty: '' }) || null : null

const METHOD_TEXT: Record<string, string> = {
  forced: tx('Forced (CO2 from the cylinder)'),
  priming: tx('Priming sugar'),
  none: tx('None (packaged still)'),
}

const packagingRows = computed(() => [
  { label: tx('Packaged into'), value: packagedIntoText(props.batch) },
  // Only for a record that lists its kegs: no "not recorded" for one total.
  ...(kegsText(props.batch) ? [{ label: tx('Kegs'), value: kegsText(props.batch) }] : []),
  { label: tx('Packaged on'), value: day(props.batch.packaging_date) },
  {
    label: tx('Carbonation'),
    value: props.batch.carbonation_method
      ? METHOD_TEXT[props.batch.carbonation_method] ?? props.batch.carbonation_method
      : null,
  },
])

const primingRows = computed(() => {
  const b = props.batch
  return [
    {
      label: tx('Priming sugar'),
      value: b.priming_sugar_type ? SUGAR_TEXT[b.priming_sugar_type] ?? b.priming_sugar_type : null,
    },
    { label: tx('Amount'), value: b.priming_sugar_g == null ? null : `${Number(b.priming_sugar_g)} g` },
    {
      label: tx('Target carbonation'),
      value: b.target_co2_volumes == null ? null : tx('{0} volumes', [Number(b.target_co2_volumes)]),
    },
  ]
})
const testOn = computed(() => day(bottleTestDate(props.batch)))

const dateRows = computed(() => {
  const b = props.batch
  const rows: { label: string; value: string | null; estimate?: boolean }[] = [
    { label: tx('Started'), value: day(conditioningStartDay(b)) },
  ]
  // A keg's temperature is in the guide beside this; once is enough.
  if (guide.value !== 'keg') {
    rows.push({
      label: tx('Temperature'),
      value: b.conditioning_temp_c == null ? null : props.format.temperature(Number(b.conditioning_temp_c)),
    })
  }
  rows.push({ label: tx('Ready to drink'), value: day(b.ready_to_drink_date) })
  if (props.estimate?.available && props.estimate.ready_at) {
    rows.push({
      // Kegs that are not equally full: the date is the last keg's.
      label:
        (props.estimate.curves?.length ?? 0) > 1
          ? tx('All kegs carbonated (estimate)')
          : tx('Carbonated (estimate)'),
      value: `~${props.format.date(props.estimate.ready_at)}`,
      estimate: true,
    })
  }
  return rows
})

// --- CO2 in the beer at packaging -------------------------------------------

const start = computed(() => (props.estimate?.available ? props.estimate.start ?? null : null))
const two = (n: number) => String(Math.round(n * 100) / 100)

const startText = ref('')
const startEdited = ref(false)
const startSaving = ref(false)
const startError = ref<string | null>(null)

/** The box shows the brewer's figure when there is one, else the estimate's. */
const startShown = computed(() => {
  const own = props.batch.packaged_co2_volumes
  if (own != null) return two(Number(own))
  return start.value ? two(start.value.estimated_volumes) : ''
})
watch(
  startShown,
  (text) => {
    if (!startEdited.value) startText.value = text
  },
  { immediate: true }
)
// Another batch in the same page: start again from its record.
watch(
  () => props.batch.id,
  () => {
    startEdited.value = false
    startError.value = null
    startText.value = startShown.value
  }
)

const startValue = computed(() => {
  const text = String(startText.value ?? '').trim().replace(',', '.')
  if (text === '') return null
  const n = Number(text)
  return Number.isFinite(n) && n >= 0 && n <= 6 ? n : null
})
const overridden = computed(() => props.batch.packaged_co2_volumes != null)
const canSaveStart = computed(
  () =>
    !startSaving.value &&
    startValue.value !== null &&
    startEdited.value &&
    two(startValue.value) !== startShown.value
)

const startHint = computed(() => {
  const s = start.value
  if (!s) return ''
  const pressure =
    s.pressure_source === 'none'
      ? tx('no pressure on the fermenter')
      : tx('{0} on the fermenter', [props.format.pressure(s.pressure_psi) ?? ''])
  const basis = tx('what the {0} held at {1} with {2}', [noun.value, props.format.temperature(s.temperature_c), pressure])
  return overridden.value
    ? tx('Your figure. The estimate would be {0} vol: {1}.', [two(s.estimated_volumes), basis])
    : tx('Estimated: {0}. Enter your own if you know better (after spunding, for example).', [basis])
})

async function saveStart(value: number | null) {
  startSaving.value = true
  startError.value = null
  const { error } = await updateCarbonationPlan(String(props.batch.id), {
    packaged_co2_volumes: value,
  })
  startSaving.value = false
  if (error.value) {
    startError.value = error.value
    return
  }
  startEdited.value = false
  startText.value = startShown.value
}
</script>

<template>
  <Card data-testid="setup-view">
    <CardContent class="grid gap-x-8 gap-y-6 p-3 sm:p-4 lg:grid-cols-2">
      <div class="space-y-6">
        <!-- Packaging -->
        <section class="space-y-2" data-testid="setup-packaging">
          <h3 class="text-sm font-semibold">Packaging</h3>
          <template v-if="hasRecord">
            <dl class="divide-y divide-border" data-testid="packaging-record">
              <div
                v-for="row in packagingRows"
                :key="row.label"
                class="flex items-baseline justify-between gap-4 py-1.5"
              >
                <dt class="text-sm text-muted-foreground">{{ row.label }}</dt>
                <dd v-if="row.value" class="text-right text-sm font-medium">{{ row.value }}</dd>
                <dd v-else class="text-right text-sm italic text-muted-foreground">not recorded</dd>
              </div>
            </dl>
            <Button
              v-if="canAct"
              variant="outline"
              size="sm"
              class="pointer-coarse:min-h-11"
              data-testid="edit-packaging"
              @click="emit('open-packaging', null)"
            >
              <Icon name="mdi:bottle-wine" class="mr-2 h-4 w-4" />
              Edit packaging
            </Button>
          </template>
          <!-- No record yet: one prompt. The batch stays in conditioning. -->
          <div v-else-if="canAct" class="space-y-2" data-testid="packaging-prompt">
            <p class="text-sm font-medium">How did you package it?</p>
            <p class="text-xs text-muted-foreground">
              Record the kegs or bottles, and this page follows the carbonation.
              The batch stays in conditioning.
            </p>
            <div class="flex flex-wrap gap-2">
              <Button class="h-11 w-full sm:w-auto" data-testid="prompt-kegs" @click="emit('open-packaging', 'keg')">
                <Icon name="mdi:keg" class="mr-2 h-4 w-4" />
                Kegs
              </Button>
              <Button class="h-11 w-full sm:w-auto" data-testid="prompt-bottles" @click="emit('open-packaging', 'bottles')">
                <Icon name="mdi:bottle-wine" class="mr-2 h-4 w-4" />
                Bottles
              </Button>
            </div>
          </div>
          <p v-else class="text-sm italic text-muted-foreground">not recorded</p>
        </section>

        <!-- Dates and notes -->
        <section class="space-y-2" data-testid="setup-dates">
          <h3 class="text-sm font-semibold">Dates and notes</h3>
          <dl class="divide-y divide-border" data-testid="conditioning-record">
            <div
              v-for="row in dateRows"
              :key="row.label"
              class="flex items-baseline justify-between gap-4 py-1.5"
            >
              <dt class="text-sm text-muted-foreground">{{ row.label }}</dt>
              <dd v-if="row.value" class="text-right text-sm font-medium">{{ row.value }}</dd>
              <!-- Never 0, and never a bare dash that reads like a value. -->
              <dd v-else class="text-right text-sm italic text-muted-foreground">not recorded</dd>
            </div>
          </dl>
          <div class="space-y-1">
            <p class="text-sm text-muted-foreground">Notes</p>
            <p
              v-if="batch.conditioning_notes"
              class="whitespace-pre-line text-sm"
              data-testid="conditioning-notes-text"
            >
              {{ batch.conditioning_notes }}
            </p>
            <p v-else class="text-sm italic text-muted-foreground">not recorded</p>
          </div>
          <Button
            v-if="canAct"
            variant="outline"
            size="sm"
            class="pointer-coarse:min-h-11"
            data-testid="open-conditioning-sheet"
            @click="emit('open-conditioning')"
          >
            <Icon name="mdi:pencil" class="mr-2 h-4 w-4" />
            Edit
          </Button>
          <BatchTastings
            :batch-id="batch.id"
            :can-edit="canAct"
            label="Tastings"
            class="pt-2"
            @changed="emit('taste-saved')"
          />
        </section>
      </div>

      <div class="space-y-6">
        <!-- Bottles: the priming record and when to test one. -->
        <section v-if="bottles" class="space-y-2" data-testid="bottle-conditioning">
          <h3 class="text-sm font-semibold">Bottle conditioning</h3>
          <p class="text-sm" data-testid="bottle-guidance">
            Keep the bottles at 18–22 °C for about 2–3 weeks, then chill one and
            test it. Below 12 °C the yeast is too cold to carbonate them.
          </p>
          <dl class="divide-y divide-border" data-testid="priming-record">
            <div
              v-for="row in primingRows"
              :key="row.label"
              class="flex items-baseline justify-between gap-4 py-1.5"
            >
              <dt class="text-sm text-muted-foreground">{{ row.label }}</dt>
              <dd v-if="row.value" class="text-right text-sm font-medium">{{ row.value }}</dd>
              <dd v-else class="text-right text-sm italic text-muted-foreground">not recorded</dd>
            </div>
          </dl>
          <p v-if="testOn" class="text-sm" data-testid="bottle-test-date">
            Test a bottle on <strong>{{ testOn }}</strong>.
          </p>
        </section>
        <!-- Kegs, or nothing recorded yet: the regulator pressure and the
             keg temperature. Only while the beer is conditioning. -->
        <BatchCarbonationGuide v-else-if="guide === 'keg' || guide === 'prompt'" :batch="batch" />

        <!-- Where the estimate starts. -->
        <section v-if="start" class="space-y-2" data-testid="setup-start-co2">
          <Label for="start-co2" class="text-sm font-semibold">CO2 in the {{ noun }} at packaging</Label>
          <div class="flex flex-wrap items-center gap-2">
            <Input
              id="start-co2"
              v-model="startText"
              type="number"
              inputmode="decimal"
              step="0.05"
              min="0"
              max="6"
              class="h-11 w-28"
              :disabled="!canAct"
              data-testid="start-co2"
              @input="startEdited = true"
            />
            <span class="text-sm text-muted-foreground">volumes</span>
            <template v-if="canAct">
              <Button
                variant="outline"
                class="h-11"
                :disabled="!canSaveStart"
                data-testid="start-co2-save"
                @click="saveStart(startValue)"
              >
                {{ startSaving ? 'Saving...' : 'Save' }}
              </Button>
              <Button
                v-if="overridden"
                variant="ghost"
                class="h-11"
                :disabled="startSaving"
                data-testid="start-co2-reset"
                @click="saveStart(null)"
              >
                Use the estimate
              </Button>
            </template>
          </div>
          <p class="text-xs text-muted-foreground" data-testid="start-co2-hint">{{ startHint }}</p>
          <p v-if="startError" class="text-sm text-destructive" data-testid="start-co2-error">
            {{ startError }}
          </p>
        </section>
      </div>
    </CardContent>
  </Card>
</template>
