<template>
  <!-- Trend first (owner, 7 Dec 2026, after #471 went live: "the chart is the
       most important part"). One compact header -- the view switch, the
       actions, a one-line status strip and the devices' last report -- then
       the chosen view. Trend is the chart at full width; Plan, Readings and
       Stats hold what used to be cards stacked above and below it. The view
       is remembered per batch.

       The conditioning page is the same skeleton with its own parts: a
       title, its views (Trend, Readings, Notes, Setup), Add reading and
       Finish, and a strip with the target, the latest reading and the
       carbonation estimate. -->
  <div ref="trackerEl" class="space-y-4">
    <FermentationTrackerHeader
      :view="view"
      :views="kegPhase ? CONDITIONING_VIEWS : undefined"
      :views-label="kegPhase ? 'Conditioning views' : undefined"
      :reading-count="readings.length"
      :plan="plan ?? null"
      :latest-sources="latestSources"
      :colors="colorBySource"
      :as-brewed="asBrewed ?? null"
      :feeding-devices="feedingDevices"
      @set-view="setView"
      @add-reading="showReadingDialog = true"
      @refresh="refreshData"
    >
      <template v-if="kegPhase" #title>
        <h2 class="mr-1 text-base font-semibold" data-testid="conditioning-title">
          Conditioning<span
            v-for="part in page.titleDetails.value"
            :key="part"
            class="font-normal text-muted-foreground"
          > · {{ part }}</span>
        </h2>
      </template>
      <template v-if="kegPhase" #actions>
        <!-- One element always, so a page with no button to offer (a viewer,
             a finished batch) does not fall back to the fermentation page's
             Add reading. `contents`: the buttons lay out as the header's own. -->
        <div class="contents">
          <Button
            v-if="page.canAct.value"
            size="sm"
            variant="default"
            data-testid="add-reading"
            @click="showReadingDialog = true"
          >
            <Icon name="mdi:plus" class="mr-1 h-4 w-4" />
            Add reading
          </Button>
          <!-- Finishing needs a packaging record (#640): the server refuses
               `complete` for a batch with no packaging date, so Finish waits
               for one. Without it, the strip's prompt is the way. -->
          <Button
            v-if="page.canAct.value && page.hasRecord.value"
            size="sm"
            variant="outline"
            data-testid="finish-batch"
            @click="emit('finish')"
          >
            <Icon name="mdi:check-circle" class="mr-1 h-4 w-4" />
            Finish
          </Button>
        </div>
      </template>
      <template v-if="kegPhase" #strip>
        <ConditioningStatusStrip
          :estimate="page.estimate.value"
          :latest="page.latest.value"
          :has-record="page.hasRecord.value"
          :current="page.current.value"
          :format="page.format.value"
          :pressure-first="page.pressureFirst.value"
          :now="page.now.value"
          @open-setup="setView('setup')"
        />
        <!-- The ready-to-drink date is a soft warning, never a block: a
             refused transition because a date has not arrived yet is worse
             than a record with a gap. -->
        <p
          v-if="page.canAct.value && page.hasRecord.value && page.daysUntilReady.value !== null"
          class="text-xs text-muted-foreground"
          data-testid="not-ready-warning"
        >
          You recorded {{ page.readyOn.value }} as the ready-to-drink date, which is
          {{ page.daysUntilReady.value }} {{ page.daysUntilReady.value === 1 ? 'day' : 'days' }}
          away. You can still finish it now.
        </p>
      </template>
    </FermentationTrackerHeader>

    <!-- What the page has to say right under its header: a cider that can
         ferment again in the keg (BatchConditioningPhase.vue). -->
    <slot name="below-header" />

    <!-- The beer is in kegs, but a hydrometer is still assigned: whatever it
         sends from the bench or the next fermenter lands on this batch.
         Packaging unassigns it; until then, this says where to do it. -->
    <p
      v-if="kegPhase && page.current.value && feedingDevices.length"
      class="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-900/20 dark:text-amber-200"
      data-testid="devices-still-assigned"
    >
      Still assigned to this batch:
      {{ feedingDevices.map((d) => d.name).join(', ') }}.
      {{
        feedingDevices.length === 1
          ? `Its readings keep landing here. Once it is out of the ${noun}, unassign it in`
          : `Their readings keep landing here. Once they are out of the ${noun}, unassign them in`
      }}
      <NuxtLink to="/settings#devices" class="font-medium underline"
        >Settings &gt; External Devices</NuxtLink
      >; packaging the batch does it too.
    </p>

    <!-- Flavour (conditioning): what the beer should taste of. Worked out from
         the batch itself, so it waits for no readings. -->
    <Card v-if="kegPhase && view === 'flavour' && batch" data-testid="flavour-view">
      <CardContent class="p-3 sm:p-4">
        <BatchFlavourView :batch="batch" :can-taste="page.canAct.value" :storage-reading="page.storageReading.value" @taste-saved="emit('taste-saved')" />
      </CardContent>
    </Card>

    <!-- Loading State -->
    <div v-else-if="loading" class="flex items-center justify-center h-64">
      <div class="text-center space-y-4">
        <div
          class="animate-spin rounded-full h-12 w-12 border-b-2 border-amber-600 mx-auto"
        ></div>
        <p class="text-muted-foreground">
          {{ kegPhase ? 'Loading the readings...' : 'Loading fermentation data...' }}
        </p>
      </div>
    </div>

    <!-- Error State -->
    <div v-else-if="error" class="text-center py-12">
      <Card>
        <CardHeader>
          <Icon
            name="mdi:alert-circle"
            class="mx-auto h-12 w-12 text-red-500"
          />
          <CardTitle class="text-red-600">Error Loading Data</CardTitle>
          <CardDescription>{{ error }}</CardDescription>
        </CardHeader>
        <CardFooter class="justify-center">
          <Button variant="outline" @click="refreshData">
            <Icon name="mdi:refresh" class="mr-2 h-4 w-4" />
            Try Again
          </Button>
        </CardFooter>
      </Card>
    </div>

    <template v-else>
      <!-- Trend: one combined chart -- gravity, temperature, pH and pressure
           on a shared time axis, so a temperature step and the gravity's
           answer to it line up; the plan behind it as step bands, target
           lines and a "now" line. Hovering shows a crosshair and one tooltip
           with the step (and its notes), every fermenter and the target. Colour is the
           fermenter, line style or marker the metric (useFermentationSeries).
           The toolbar narrows the time window and switches metrics and
           fermenters on and off; the choices are remembered per batch.

           On the conditioning page the chart starts where conditioning did:
           the temperature and pressure typed in since, their targets as
           lines, and the estimated carbonation curve from packaging to the
           day it should be ready. Nothing from the fermenter. -->
      <Card v-if="view === 'trend'" data-testid="trend-view">
        <CardContent class="p-3 sm:p-4">
          <!-- Without a chart legend (a phone; a phone held sideways, #695)
               the toolbar's buttons show each line's style. -->
          <FermentationChartToolbar
            :filters="filters"
            :zoomed="!!zoomRange"
            :pitched-at="pitchedAt"
            :show-whole-plan-toggle="showWholePlanToggle"
            :whole-plan-on="wholePlanOn"
            :metric-toggles="shownMetricToggles"
            :compact="compact || short"
            :multi-source="multiSource"
            :sources="chartSources"
            :colors="colorBySource"
            :presets="kegPhase ? CONDITIONING_RANGE_PRESETS : undefined"
            :spot-checks="kegPhase ? ['temperature'] : undefined"
            @set-preset="setPreset"
            @toggle-whole-plan="toggleWholePlan"
            @reset-zoom="resetZoom"
            @toggle-metric="toggleMetric"
            @toggle-source="toggleSource"
          />
          <!-- Most of the screen: the chart is what this page is for. The
               "Add note here" box floats over it where it was clicked (0076),
               so offering it moves nothing.
               Never taller than the screen under the sticky bars, though
               (`--batch-sticky-bars`, assets/css/tailwind.css): the 440 px
               minimum did not fit a phone held sideways (#695). There the
               batch header is not sticky, so the chart gets all 342 px
               under the app bar (#716). Upright and on a desktop the cap
               is above the minimum, so nothing changes there. -->
          <div class="relative">
            <div
              ref="fermentationChartEl"
              class="h-[60vh] min-h-[min(360px,calc(100svh_-_var(--batch-sticky-bars,6.125rem)))] w-full min-w-0 sm:min-h-[min(440px,calc(100svh_-_var(--batch-sticky-bars,6.125rem)))]"
              data-testid="fermentation-chart"
            ></div>
            <!-- Nothing dates the conditioning chart yet: say what would. -->
            <p
              v-if="kegPhase && page.nothingToChart.value"
              class="pointer-events-none absolute inset-0 flex items-center justify-center p-6 text-center text-sm text-muted-foreground"
              data-testid="chart-empty"
            >
              Nothing to chart yet. Record how the {{ noun }} was packaged in Setup, or add a reading.
            </p>
            <FermentationChartNoteBox
              v-if="chartClick"
              :click="chartClick"
              :label="chartClickLabel"
              :compact="compact"
              @add="addNoteFromChart"
              @close="chartClick = null"
            />
          </div>
          <FermentationChartHelp
            :compact="compact"
            :reading-count="readings.length"
            :flat-reading-count="flatReadingCount"
            :excluded-reading-count="excludedReadingCount"
            :read-only="kegPhase && !page.canAct.value"
            @open-readings="setView('readings')"
          />
          <p
            v-if="kegPhase && page.estimate.value?.available"
            class="mt-1 text-xs text-muted-foreground"
            data-testid="carbonation-note"
          >
            The carbonation line is an estimate, not a measurement: solid up to
            {{ page.current.value ? 'now' : 'the end of conditioning' }}, dashed ahead, worked out from the
            readings and the target.
            <span v-if="page.curveKey.value.length" data-testid="carbonation-curve-key">
              One line per fill level:
              <span v-for="(curve, index) in page.curveKey.value" :key="curve.litres" class="whitespace-nowrap">
                <span
                  class="mr-1 inline-block h-[3px] w-4 rounded-full align-middle"
                  :style="{ backgroundColor: curve.colour }"
                  aria-hidden="true"
                />{{ curve.litres }}{{ index < page.curveKey.value.length - 1 ? ', ' : '. ' }}
              </span>
              A keg with less in it carbonates sooner.
            </span>
          </p>
        </CardContent>
      </Card>

      <!-- Plan: where the plan is, the pitch time, and every step with its
           notes (#471's cards, unchanged, one click away from the chart). -->
      <FermentationPlanCard
        v-else-if="!kegPhase && view === 'plan'"
        :plan="plan ?? null"
        :started-at="startedAt ?? null"
        :saving="savingPitch"
        @update-pitch-time="emit('update-pitch-time', $event)"
      />

      <!-- Notes: everything written on the timeline (0076), the brewer's and
           HoppyBrew's own, with a filter by fermenter and kind. On the
           conditioning page: the notes since conditioning started. -->
      <Card v-else-if="view === 'notes'">
        <CardContent class="p-3 sm:p-4">
          <BatchAnnotationsList
            :notes="shownAnnotations"
            :colors="colorBySource"
            :device-names="deviceNames"
            :dark="isDark"
            :plain="kegPhase"
            :read-only="kegPhase && !page.canAct.value"
            :empty-hint="kegPhase ? conditioningNotesHint : undefined"
            @add="openNoteDialog({ draft: { startsAt: Date.now() } })"
            @edit="openNoteDialog({ note: $event })"
            @delete="deleteNote"
          />
        </CardContent>
      </Card>

      <FermentationReadingsView
        v-else-if="view === 'readings'"
        :batch-id="batchId"
        :readings="readings"
        :summary="readingSummary"
        :excluded-reading-count="excludedReadingCount"
        :device-names="deviceNames"
        :colors="colorBySource"
        :flat-ids="chartData?.flat_reading_id ?? []"
        :layout="kegPhase ? 'conditioning' : 'fermentation'"
        :read-only="kegPhase && !page.canAct.value"
        :note="kegPhase ? page.readingsNote.value : undefined"
        @edit="editReading"
        @changed="refreshData"
        @hide-with-note="openNoteDialog({ mode: 'hide', draft: $event.draft, selection: $event.selection })"
      />

      <FermentationStatsView
        v-else-if="!kegPhase && view === 'stats'"
        :sources="latestSources"
        :colors="colorBySource"
        :reading-count-of="readingCountOf"
      />

      <!-- Setup (conditioning): how it was packaged, the target and what
           it takes, where the estimate starts, the dates and the notes. -->
      <template v-else-if="kegPhase && view === 'setup' && batch">
        <ConditioningSetupView
          :batch="batch"
          :estimate="page.estimate.value"
          :format="page.format.value"
          :can-act="page.canAct.value"
          @open-packaging="emit('open-packaging', $event)"
          @open-conditioning="emit('open-conditioning')"
          @taste-saved="emit('taste-saved')"
        />
        <!-- What else is set up in the keg: a cider's After fermentation card. -->
        <slot name="setup-extra" />
      </template>
    </template>

    <FermentationReadingDialog
      v-model:open="showReadingDialog"
      v-model:form="formData"
      :editing-reading="editingReading"
      :fermenter-required="fermenterRequired"
      :feeding-devices="feedingDevices"
      :phase="phase"
      :bottles="kegPhase && !page.hasPressure.value"
      @save="saveReading"
      @delete="deleteReading"
    />

    <BatchAnnotationDialog
      v-model:open="noteDialog.open"
      :note="noteDialog.note"
      :draft="noteDialog.draft"
      :mode="noteDialog.mode"
      :devices="kegPhase ? [] : noteDevices"
      :note-description="kegPhase ? 'A note on the batch timeline, shown on the chart.' : undefined"
      :busy="noteDialog.busy"
      :error="noteDialog.error"
      @save="saveNote"
      @delete="deleteNote"
    />
  </div>
</template>

<script setup lang="ts">
/**
 * A batch's fermentation: readings, the trend chart with the plan behind it,
 * timeline notes and per-fermenter stats.
 *
 * Split up for #66. This component composes the views and wires the
 * composables together; what each piece does is in its own file:
 *
 * - `useFermentationTrackerData` -- readings, chart data, devices, derived lines
 * - `useFermentationChart` -- toolbar state and drawing the chart
 * - `useFermentationNotes` -- timeline notes and "Add note here"
 * - `useFermentationReadingForm` -- the Add/Edit Reading dialog
 * - `fermentationTracker.ts` -- the plain helpers they share
 *
 * The conditioning page is this component too (`phase="conditioning"`,
 * with the `batch`): the same header and view switch with the page's own
 * views -- Trend, Readings, Notes, Flavour, Setup -- over the readings typed in since
 * the beer was packaged, the targets and the carbonation estimate
 * (`useConditioningPage`). Nothing of the fermentation is shown there: no
 * hydrometer series, no gravity, no fermenter colours. Those stay on the
 * fermentation page.
 *
 * The chart's element and the chart library (ECharts, `lib/echarts.ts`) stay
 * here: the library travels with the component that draws it
 * (test/build/chartLibrary.spec.ts).
 */
import type { AsBrewed } from '@/composables/asBrewed'
import { computed, defineAsyncComponent, ref, onMounted, watch, nextTick } from 'vue'
import { useColorMode } from '@vueuse/core'
import { drawChart } from '@/lib/echarts'
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
  CardFooter,
} from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import FermentationPlanCard from '@/components/batch/FermentationPlanCard.vue'
import BatchAnnotationDialog from '@/components/batch/BatchAnnotationDialog.vue'
import BatchAnnotationsList from '@/components/batch/BatchAnnotationsList.vue'
import FermentationTrackerHeader from '@/components/batch/fermentation/FermentationTrackerHeader.vue'
import FermentationChartToolbar from '@/components/batch/fermentation/FermentationChartToolbar.vue'
import FermentationChartNoteBox from '@/components/batch/fermentation/FermentationChartNoteBox.vue'
import FermentationChartHelp from '@/components/batch/fermentation/FermentationChartHelp.vue'
import FermentationReadingsView from '@/components/batch/fermentation/FermentationReadingsView.vue'
import FermentationStatsView from '@/components/batch/fermentation/FermentationStatsView.vue'
import FermentationReadingDialog from '@/components/batch/fermentation/FermentationReadingDialog.vue'
import ConditioningStatusStrip from '@/components/batch/conditioning/ConditioningStatusStrip.vue'
import ConditioningSetupView from '@/components/batch/conditioning/ConditioningSetupView.vue'
import {
  isCompactChart,
  loadFermentationView,
  saveFermentationView,
  type FermentationPlan,
  type FermentationView,
} from '@/composables/useFermentationSeries'
import {
  CONDITIONING_RANGE_PRESETS,
  CONDITIONING_VIEWS,
  loadConditioningView,
  saveConditioningView,
  type ConditioningView,
} from '@/composables/fermentationSeries/preferences'
import { useConditioningPage } from '@/composables/useConditioningPage'
import type { Batch } from '@/composables/useBatches'
import type { PackagingPreset } from '@/composables/packagingSheet'
import { useFermentationTrackerData } from '@/composables/useFermentationTrackerData'
import { useFermentationChart } from '@/composables/useFermentationChart'
import { useFermentationNotes } from '@/composables/useFermentationNotes'
import { useFermentationReadingForm } from '@/composables/useFermentationReadingForm'
import { conditioningMetricToggles, METRIC_TOGGLES } from '@/composables/fermentationTracker'
import { useBeverageNoun } from '@/composables/useBeverageNoun'

// What the batch on screen makes, for the sentences below: "beer", "cider".
const { noun } = useBeverageNoun()

// The ingredient lists come with it, so only when the Flavour view is opened.
const BatchFlavourView = defineAsyncComponent(() => import('@/components/batch/BatchFlavourView.vue'))

const props = defineProps<{
  batchId: number | string
  /**
   * The batch's fermentation plan (GET /batches/{id}/fermentation/plan), drawn
   * behind the readings as target lines and step bands, summed up in the
   * status strip and laid out in the Plan view. Fetched by the phase page;
   * absent means "readings only".
   */
  plan?: FermentationPlan | null
  /** `batches.fermentation_started_at`, for the Plan view's pitch-time field. */
  startedAt?: string | null
  /** A corrected pitch time is being saved by the page. */
  savingPitch?: boolean
  /** The batch's as-brewed figures (`batch.as_brewed`), for the strip's KPIs. */
  asBrewed?: AsBrewed | null
  /** Bumped by the page when it saved a note itself (header "Notes", #550). */
  notesRevision?: number
  /**
   * Bumped by the page when a process step was recorded or taken back (a
   * cider's After fermentation card): the step's note is new, and the chart's
   * ABV is counted differently from a back-sweetening on.
   */
  stepsRevision?: number
  /**
   * Which page shows the tracker. `conditioning`: the conditioning page --
   * its own views and header, only the readings typed in since the beer was
   * packaged, the carbonation estimate, filters and view remembered apart
   * from the fermentation page's, a reading dialog worded for kegs that
   * never asks for a fermenter, and a warning while a hydrometer is still
   * assigned.
   */
  phase?: 'fermentation' | 'conditioning'
  /** The batch, on the conditioning page: its packaging and conditioning record. */
  batch?: Batch | null
}>()

const phase = computed(() => props.phase ?? 'fermentation')
const kegPhase = computed(() => phase.value === 'conditioning')

const emit = defineEmits<{
  /** The Plan view's corrected pitch time; the phase page saves it. */
  'update-pitch-time': [value: string | null]
  /** Conditioning: Finish. The phase page moves the batch to complete. */
  finish: []
  /** Conditioning, Setup: open the record-only packaging sheet. */
  'open-packaging': [preset: PackagingPreset | null]
  /** Conditioning, Setup: open the conditioning sheet. */
  'open-conditioning': []
  /** Conditioning, Setup and Flavour: a tasting was added, changed or deleted. */
  'taste-saved': []
}>()

const colorMode = useColorMode()
const isDark = computed(() => colorMode.value === 'dark')
const currentBatchId = () => props.batchId
// The fermentation plan; on the conditioning page the targets of the keg or
// the bottles, which the chart takes as a plan with no steps.
const currentPlan = () => (kegPhase.value ? page.plan.value : props.plan ?? null)
// The chart's remembered window and switches: the conditioning page's apart
// from the fermentation page's, so "24 h" chosen while fermenting is not
// the keg chart's window too.
const filtersKey = (id: number | string) => (kegPhase.value ? `${id}.conditioning` : id)

const {
  loading,
  error,
  readings,
  chartData,
  feedingDevices,
  fetchReadings,
  fetchChartData,
  fetchFeedingDevices,
  chartSources,
  multiSource,
  colorBySource,
  deviceNames,
  latestSources,
  readingSummary,
  readingCountOf,
  flatReadingCount,
  excludedReadingCount,
} = useFermentationTrackerData(currentBatchId, isDark, {
  // The conditioning page: hand readings since the beer was packaged.
  conditioning: () =>
    kegPhase.value ? { since: page.since.value, pressure: page.hasPressure.value } : null,
})

// The conditioning page's own state (unused on the fermentation page).
const page = useConditioningPage({
  batch: () => (kegPhase.value ? props.batch ?? null : null),
  batchId: currentBatchId,
  readings,
  isDark,
})

// Trend | Plan | Readings | Stats, remembered per batch; Trend by default.
// The conditioning page remembers its own (Trend | Readings | Notes | Flavour | Setup).
const loadView = (id: number | string): FermentationView | ConditioningView =>
  kegPhase.value ? loadConditioningView(id) : loadFermentationView(id)
const view = ref<FermentationView | ConditioningView>(loadView(props.batchId))

const trackerEl = ref<HTMLElement | null>(null)
const fermentationChartEl = ref<HTMLElement | null>(null)

const {
  annotations,
  fetchAnnotations,
  noteDevices,
  noteDialog,
  openNoteDialog,
  saveNote,
  deleteNote,
  chartClick,
  onChartClick,
  chartClickLabel,
  addNoteFromChart,
  openNoteById,
} = useFermentationNotes({
  batchId: currentBatchId,
  feedingDevices,
  chartSources,
  chartEl: fermentationChartEl,
  hasChartData: () => !!chartData.value,
  renderCharts: () => renderCharts(),
  refreshData: () => refreshData(),
})

const {
  showReadingDialog,
  editingReading,
  formData,
  fermenterRequired,
  saveReading,
  editReading,
  openReadingById,
  deleteReading,
} = useFermentationReadingForm({
  batchId: currentBatchId,
  readings,
  feedingDevices,
  refreshData: () => refreshData(),
  fermenterOptional: () => kegPhase.value,
})

// The conditioning page lists and draws the notes since conditioning
// started; the fermentation's are on the fermentation page.
const shownAnnotations = computed(() =>
  kegPhase.value ? page.notesSince(annotations.value) : annotations.value
)
const conditioningNotesHint =
  'No notes since conditioning started. Click the chart where something happened to add one there.'
// Looking, not changing (a viewer, a finished batch): a click on the
// conditioning chart opens nothing.
const lookOnly = () => kegPhase.value && !page.canAct.value

const {
  filters,
  zoomRange,
  compact,
  short,
  pitchedAt,
  wholePlanOn,
  showWholePlanToggle,
  shownMetricToggles,
  setPreset,
  resetZoom,
  toggleMetric,
  toggleSource,
  toggleWholePlan,
  renderCharts,
  destroyChart,
  drawWhenLaidOut,
  resetForBatch,
} = useFermentationChart({
  batchId: () => filtersKey(props.batchId),
  plan: currentPlan,
  chartEl: fermentationChartEl,
  chartData,
  chartSources,
  annotations: shownAnnotations,
  loading,
  view,
  colorMode,
  isDark,
  createChart: drawChart,
  onPointClick: (readingId) => {
    if (!lookOnly()) openReadingById(readingId)
  },
  onChartClick: (click) => {
    if (!lookOnly()) onChartClick(click)
  },
  onNoteClick: (noteId) => {
    if (!lookOnly()) openNoteById(noteId)
  },
  beforeDraw: () => {
    chartClick.value = null
  },
  // The conditioning page: "now" and the estimated ready date as lines, the
  // carbonation curve merged in, its own switches, and the whole chart on a
  // phone too (a week or two, not a three-week plan).
  phaseMarks: () => (kegPhase.value ? page.marks() : { plotBands: [], plotLines: [] }),
  decorate: (options, chartView) =>
    kegPhase.value ? page.decorate(options, chartView) : options,
  metricToggles: () =>
    kegPhase.value ? conditioningMetricToggles(page.hasPressure.value) : METRIC_TOGGLES,
  compactWindow: () => !kegPhase.value,
  // A fridge holds a keg to a tenth of a degree: not the whole axis for that.
  minSpan: () => (kegPhase.value ? page.minSpan : undefined),
})

const setView = async (next: FermentationView | ConditioningView) => {
  view.value = next
  if (kegPhase.value) saveConditioningView(props.batchId, next as ConditioningView)
  else saveFermentationView(props.batchId, next as FermentationView)
  if (next === 'trend') {
    // The chart's element is back in the page: the watch on it draws the
    // chart once it is laid out.
    await nextTick()
  } else {
    destroyChart()
  }
}

// The conditioning page has loaded once: later refreshes keep the view on
// screen instead of swapping it for the spinner (the Setup view's boxes
// would lose what is being typed).
let conditioningLoaded = false

const refreshData = async () => {
  if (kegPhase.value) {
    // The chart is made from the readings and the estimate: drawn once all
    // of them, and the notes, are in.
    await Promise.all([
      fetchReadings({ quiet: conditioningLoaded }),
      page.refreshEstimate(),
      fetchAnnotations({ render: false }),
      fetchFeedingDevices(),
    ])
    conditioningLoaded = true
    await drawWhenLaidOut()
    return
  }
  // The chart is drawn once, when its data and its notes are both in, so the
  // notes do not arrive as a second redraw.
  const chart = Promise.all([fetchChartData(), fetchAnnotations({ render: false })]).then(
    drawWhenLaidOut
  )
  await Promise.all([fetchReadings(), fetchFeedingDevices(), chart])
}

// Lifecycle
onMounted(() => {
  // First from the tracker's box, so the toolbar and help text do not flash
  // their desktop form; then from the chart as it is resized.
  compact.value = isCompactChart(trackerEl.value?.clientWidth)
  if (kegPhase.value) {
    page.loadCurrentUser()
    // "Since pitch" may be remembered from before the page had its own
    // windows; it is not offered here.
    if (filters.value.preset === 'pitch') setPreset('all')
  }
  refreshData()
})

// Re-render charts when color mode changes
watch(() => colorMode.value, () => {
  if (chartData.value) {
    renderCharts()
  }
})

// Another batch's page reuses the component: its own remembered filters.
watch(
  () => props.batchId,
  (id) => {
    resetForBatch(filtersKey(id))
    view.value = loadView(id)
    conditioningLoaded = false
  }
)

// The conditioning page follows its batch: a packaging record, a corrected
// start date, a new target or keg temperature all move the readings listed,
// the targets and the estimate.
watch(
  () => {
    const b = kegPhase.value ? props.batch : null
    return b
      ? [
          b.id,
          b.status,
          b.packaging_date,
          b.conditioning_start_date,
          b.package_type,
          b.carbonation_method,
          b.target_co2_volumes,
          b.conditioning_temp_c,
          b.carb_temp_c,
          b.carb_pressure_psi,
          b.priming_temp_c,
          b.packaged_co2_volumes,
        ].join('|')
      : ''
  },
  (now, before) => {
    // Another batch is the watch above; its mount or reset loads it.
    if (kegPhase.value && before && now.split('|')[0] === before.split('|')[0]) refreshData()
  }
)

// A note saved from the page's header menu: fetch the notes again.
watch(
  () => props.notesRevision,
  () => fetchAnnotations()
)

// A process step recorded or taken back: its note, and on the fermentation
// page the chart's figures, which the server works out from the step.
watch(
  () => props.stepsRevision,
  () => {
    if (kegPhase.value) {
      fetchAnnotations()
      return
    }
    Promise.all([fetchChartData(), fetchAnnotations({ render: false })]).then(drawWhenLaidOut)
  }
)

// The plan arrives separately (and changes when the pitch time is corrected).
watch(
  () => props.plan,
  () => {
    if (chartData.value) renderCharts()
  }
)
</script>
