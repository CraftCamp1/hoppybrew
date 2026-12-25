<script setup lang="ts">
import { formatDate } from '@/lib/dates'
import { computed } from 'vue'
import BatchBrewVolumes from '@/components/batch/BatchBrewVolumes.vue'
import { hasAnyVolume } from '@/composables/brewVolumes'
import { usePressureUnit } from '@/composables/usePressureUnit'
import { formatPressure } from '~/lib/pressure'
import type { Batch } from '@/composables/useBatches'
import { useBeverageNoun } from '@/composables/useBeverageNoun'
import { isWortBased } from '@/lib/beverageTypes'
import { tx } from '@/lib/translate'

// What the batch on screen makes, for the sentences below: "beer", "cider".
const { noun, Noun } = useBeverageNoun()

/**
 * Read-only results card for a batch, in two sections.
 *
 * `section="measured"` (the default) is what this component always was: the
 * brew-day and fermentation numbers captured from the Brewfather import
 * (`batches.brewfather_data.measured`), alongside the recipe's estimates where
 * useful. It renders nothing when there is no measured data, so it only
 * appears for batches that actually have results.
 *
 * `section="packaging"` is the packaging record (T7b2): the fourteen columns
 * `POST /batches/{id}/package` writes and the 0065 backfill filled in for the
 * imported batches. It lives here rather than in a second summary card
 * because that is what the design note asked for -- one component owns "what
 * was actually recorded for this batch", so the two cannot drift into saying
 * different things about the same OG.
 *
 * The house rule the packaging section exists to honour: a field that was
 * never recorded reads "not recorded". Never 0 -- a batch with no measured FG
 * did not finish at 1.000 -- and never a bare dash, which looks like a value
 * somebody entered.
 *
 * The measured section also holds the brew-day volumes and the losses
 * between them (#457, `BatchBrewVolumes`), open. It renders on its own
 * conditions, so a batch with no Brewfather results still gets it. The
 * measured section is the complete phase's (owner, 9 Dec 2026); the
 * fermentation page shows the volumes card on its own, folded.
 */
const props = withDefaults(
  defineProps<{
    batch: Batch
    section?: 'measured' | 'packaging'
  }>(),
  { section: 'measured' }
)

const measured = computed<Record<string, unknown>>(
  () => props.batch?.brewfather_data?.measured ?? {}
)
const estimated = computed<Record<string, unknown>>(
  () => props.batch?.brewfather_data?.estimated ?? {}
)

const anyVolume = computed(() => hasAnyVolume(props.batch))
// "Where the wort went" is a wort's volumes and its efficiency: a drink not
// made from wort (a cider) has no such card (lib/beverageTypes.ts).
const wortBased = computed(() => isWortBased(props.batch?.beverage_type))

const hasData = computed(() =>
  Object.values(measured.value).some((v) => v !== null && v !== undefined)
)

const fmtGravity = (v: unknown) =>
  v == null ? null : Number(v).toFixed(3)
const fmtPct = (v: unknown) => (v == null ? null : `${Number(v).toFixed(1)}%`)
// The keg pressure in psi and bar, the preferred unit first (`lib/pressure`).
const pressureFirst = usePressureUnit()

const fmtNum = (v: unknown, unit = '') =>
  v == null ? null : `${Number(v).toFixed(1)}${unit}`

// label, measured value, estimated value (optional). The three gravity/ABV
// rows prefer the batch's own columns, which is where a batch packaged
// through the sheet records them, and fall back to the import blob for the
// historic rows that only ever had it there.
const tiles = computed(() =>
  [
    {
      label: 'OG',
      m: fmtGravity(props.batch?.measured_og ?? measured.value.measuredOg),
      e: fmtGravity(estimated.value.og),
    },
    {
      label: 'FG',
      m: fmtGravity(props.batch?.measured_fg ?? measured.value.measuredFg),
      e: fmtGravity(estimated.value.fg),
    },
    {
      label: 'ABV',
      m: fmtPct(props.batch?.measured_abv ?? measured.value.measuredAbv),
      e: fmtPct(estimated.value.abv),
    },
    { label: tx('Attenuation'), m: fmtPct(measured.value.measuredAttenuation), e: null },
    { label: tx('Efficiency'), m: fmtPct(measured.value.measuredEfficiency), e: null },
    { label: tx('Mash pH'), m: fmtNum(measured.value.measuredMashPh), e: null },
    { label: tx('Pre-boil SG'), m: fmtGravity(measured.value.measuredPreBoilGravity), e: null },
    { label: tx('Batch size'), m: fmtNum(measured.value.measuredBatchSize, ' L'), e: null },
  ].filter((t) => t.m != null)
)

// ── The packaging record ────────────────────────────────────────────────────

const PACKAGE_TYPE_LABELS: Record<string, string> = {
  keg: tx('Keg'),
  bottles: tx('Bottles'),
  both: tx('Keg and bottles'),
}

const CARBONATION_LABELS: Record<string, string> = {
  priming: tx('Priming sugar'),
  forced: tx('Forced CO2'),
  none: tx('Not carbonated'),
}

const SUGAR_LABELS: Record<string, string> = {
  table: tx('Table sugar (sucrose)'),
  corn: tx('Corn sugar (dextrose)'),
  dme: tx('Dry malt extract'),
  honey: tx('Honey'),
}

/** A date column as a brewer reads it, or null when the column is empty. */
const fmtDate = (v: unknown) => {
  if (!v) return null
  return formatDate(String(v).slice(0, 10), { empty: '' }) || null
}

const method = computed<string | null>(
  () => props.batch?.carbonation_method ?? null
)

/** True when anything at all was recorded at packaging. */
const hasPackagingRecord = computed(() =>
  ([
    'packaging_date',
    'package_type',
    'packaged_volume_l',
    'measured_og',
    'measured_fg',
    'measured_abv',
    'carbonation_method',
    'target_co2_volumes',
    'priming_sugar_type',
    'priming_sugar_g',
    'priming_temp_c',
    'carb_pressure_psi',
    'carb_temp_c',
    'ready_to_drink_date',
  ] satisfies (keyof Batch)[]).some((key) => props.batch?.[key] !== null && props.batch?.[key] !== undefined)
)

/**
 * The rows of the packaging card.
 *
 * `value: null` is the whole point of the shape: the row still renders, and
 * the template writes "not recorded" into it. The core rows are always
 * present -- an imported batch with nothing but a bottling date should say so
 * -- while the carbonation detail follows the method, because a keg pressure
 * row on a bottled batch is a question nobody asked.
 */
const packagingRows = computed(() => {
  const b: Partial<Batch> = props.batch ?? {}
  const rows: { label: string; value: string | null }[] = [
    { label: tx('Packaged on'), value: fmtDate(b.packaging_date) },
    {
      label: tx('Packaged into'),
      value: b.package_type ? PACKAGE_TYPE_LABELS[b.package_type] ?? b.package_type : null,
    },
    { label: tx('Packaged volume'), value: fmtNum(b.packaged_volume_l, ' L') },
    { label: tx('Measured OG'), value: fmtGravity(b.measured_og) },
    { label: tx('Measured FG'), value: fmtGravity(b.measured_fg) },
    { label: tx('Final ABV'), value: fmtPct(b.measured_abv) },
    {
      label: tx('Carbonation'),
      value: method.value ? CARBONATION_LABELS[method.value] ?? method.value : null,
    },
  ]

  if (method.value !== 'none') {
    rows.push({
      label: tx('Target carbonation'),
      value: fmtNum(b.target_co2_volumes, tx(' volumes')),
    })
  }

  if (method.value === 'priming') {
    rows.push(
      {
        label: tx('Priming sugar'),
        value: b.priming_sugar_type
          ? SUGAR_LABELS[b.priming_sugar_type] ?? b.priming_sugar_type
          : null,
      },
      { label: tx('Priming sugar amount'), value: fmtNum(b.priming_sugar_g, ' g') },
      { label: tx('{0} temperature when primed', [Noun.value]), value: fmtNum(b.priming_temp_c, ' C') }
    )
  }

  if (method.value === 'forced') {
    rows.push(
      { label: tx('Keg pressure'), value: formatPressure(b.carb_pressure_psi, pressureFirst.value) },
      { label: tx('Keg temperature'), value: fmtNum(b.carb_temp_c, ' C') }
    )
  }

  rows.push({ label: tx('Ready to drink'), value: fmtDate(b.ready_to_drink_date) })
  return rows
})

/**
 * The carbonation the record implies, derived by the backend from the stored
 * inputs and never stored itself (so it cannot drift away from them). Shown
 * only where the record can support it: a priming row with no temperature has
 * no answer, and inventing one would be worse than leaving it out.
 */
const achievedCo2 = computed(() => {
  if (method.value !== 'priming' && method.value !== 'forced') return null
  const v = props.batch?.co2_volumes
  return v == null ? null : Number(v).toFixed(2)
})
</script>

<template>
  <!-- Measured results: the brew-day and fermentation numbers. -->
  <!--
    A fragment, not a wrapper div: the page spaces its cards with
    `space-y-6`, and an empty wrapper on a planning batch would still take a
    gap.
  -->
  <template v-if="section === 'measured'">
    <Card v-if="hasData">
      <CardHeader class="pb-3">
        <CardTitle class="flex items-center gap-2 text-lg">
          <Icon name="mdi:beaker-check-outline" class="h-5 w-5 text-stage-fermenting" />
          Measured Results
        </CardTitle>
        <CardDescription>Actual values recorded for this batch.</CardDescription>
      </CardHeader>
      <CardContent>
        <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4">
          <div
            v-for="tile in tiles"
            :key="tile.label"
            class="rounded-lg border border-border bg-muted/30 p-3"
          >
            <p class="text-xs text-muted-foreground">{{ tile.label }}</p>
            <p class="text-xl font-bold">{{ tile.m }}</p>
            <p v-if="tile.e" class="text-xs text-muted-foreground">est. {{ tile.e }}</p>
          </div>
        </div>
      </CardContent>
    </Card>

    <!-- Where the wort went (#457). Folded when nothing was recorded: on a
         finished beer a column of "not recorded" is not a result. -->
    <BatchBrewVolumes v-if="wortBased" :batch="batch" :collapsible="!anyVolume" />
  </template>

  <!-- The packaging record. -->
  <Card v-else-if="section === 'packaging'" data-testid="packaging-record">
    <CardHeader class="pb-3">
      <CardTitle class="flex items-center gap-2 text-lg">
        <Icon name="mdi:bottle-wine-outline" class="h-5 w-5 text-stage-packaging" />
        Packaging
      </CardTitle>
      <CardDescription>
        <template v-if="hasPackagingRecord">
          What was recorded when this {{ noun }} was packaged.
        </template>
        <template v-else>
          Nothing has been recorded for this batch's packaging yet.
        </template>
      </CardDescription>
    </CardHeader>
    <CardContent class="space-y-4">
      <!-- The number the brewer is checking, where the record supports it. -->
      <div
        v-if="achievedCo2"
        class="rounded-lg border border-border bg-muted/30 p-4"
        data-testid="packaging-achieved-co2"
      >
        <p class="text-xs text-muted-foreground">Carbonation in the {{ noun }}</p>
        <p class="text-3xl font-bold">
          {{ achievedCo2 }}
          <span class="text-base font-normal">volumes of CO2</span>
        </p>
        <p class="text-xs text-muted-foreground">
          Worked out from what is recorded below, not stored -- so it always
          follows these numbers.
        </p>
      </div>

      <dl class="divide-y divide-border">
        <div
          v-for="row in packagingRows"
          :key="row.label"
          class="flex items-baseline justify-between gap-4 py-2"
        >
          <dt class="text-sm text-muted-foreground">{{ row.label }}</dt>
          <dd
            v-if="row.value"
            class="text-sm font-semibold text-right"
          >
            {{ row.value }}
          </dd>
          <!-- Never 0, and never a bare dash that reads like a value. -->
          <dd v-else class="text-sm italic text-muted-foreground text-right">
            not recorded
          </dd>
        </div>
      </dl>
    </CardContent>
  </Card>
</template>
