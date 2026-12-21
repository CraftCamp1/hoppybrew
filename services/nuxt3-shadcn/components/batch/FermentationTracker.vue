<template>
  <!-- Trend first (owner, 7 Dec 2026, after #471 went live: "the chart is the
       most important part"). One compact header -- the view switch, the
       actions, a one-line status strip and the devices' last report -- then
       the chosen view. Trend is the chart at full width; Plan, Readings and
       Stats hold what used to be cards stacked above and below it. The view
       is remembered per batch. -->
  <div ref="trackerEl" class="space-y-4">
    <FermentationTrackerHeader
      :view="view"
      :reading-count="readings.length"
      :plan="plan ?? null"
      :latest-sources="latestSources"
      :colors="colorBySource"
      :as-brewed="asBrewed ?? null"
      :feeding-devices="feedingDevices"
      :show-views="!kegPhase"
      @set-view="setView"
      @add-reading="showReadingDialog = true"
      @refresh="refreshData"
    >
      <template v-if="kegPhase" #title>
        <h2 class="text-base font-semibold">Trend for the whole batch</h2>
      </template>
    </FermentationTrackerHeader>

    <!-- The beer is in kegs, but a hydrometer is still assigned: whatever it
         sends from the bench or the next fermenter lands on this batch.
         Packaging unassigns it; until then, this says where to do it. -->
    <p
      v-if="kegPhase && feedingDevices.length"
      class="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-900/20 dark:text-amber-200"
      data-testid="devices-still-assigned"
    >
      Still assigned to this batch:
      {{ feedingDevices.map((d) => d.name).join(', ') }}.
      {{
        feedingDevices.length === 1
          ? 'Its readings keep landing here. Once it is out of the beer, unassign it in'
          : 'Their readings keep landing here. Once they are out of the beer, unassign them in'
      }}
      <NuxtLink to="/settings#devices" class="font-medium underline"
        >Settings &gt; External Devices</NuxtLink
      >; packaging the batch does it too.
    </p>

    <!-- Loading State -->
    <div v-if="loading" class="flex items-center justify-center h-64">
      <div class="text-center space-y-4">
        <div
          class="animate-spin rounded-full h-12 w-12 border-b-2 border-amber-600 mx-auto"
        ></div>
        <p class="text-muted-foreground">Loading fermentation data...</p>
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
           fermenters on and off; the choices are remembered per batch. -->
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
            @open-readings="setView('readings')"
          />
        </CardContent>
      </Card>

      <!-- Conditioning and packaged pages: the readings under the chart, not
           in a view of their own -- the keg readings are a handful a week.
           From conditioning's start when it has one, so a fermentation's
           worth of iSpindel rows does not bury them. -->
      <div v-if="kegPhase" ref="kegReadingsEl" class="space-y-2" data-testid="keg-readings">
        <h2 class="text-base font-semibold">Recent readings</h2>
        <p class="text-xs text-muted-foreground">
          {{ kegReadingsNote }}
        </p>
        <FermentationReadingsView
          :batch-id="batchId"
          :readings="kegReadings"
          :summary="readingSummary"
          :excluded-reading-count="excludedReadingCount"
          :device-names="deviceNames"
          :colors="colorBySource"
          :flat-ids="chartData?.flat_reading_id ?? []"
          @edit="editReading"
          @changed="refreshData"
          @hide-with-note="openNoteDialog({ mode: 'hide', draft: $event.draft, selection: $event.selection })"
        />
      </div>

      <!-- Plan: where the plan is, the pitch time, and every step with its
           notes (#471's cards, unchanged, one click away from the chart). -->
      <FermentationPlanCard
        v-if="!kegPhase && view === 'plan'"
        :plan="plan ?? null"
        :started-at="startedAt ?? null"
        :saving="savingPitch"
        @update-pitch-time="emit('update-pitch-time', $event)"
      />

      <!-- Notes: everything written on the timeline (0076), the brewer's and
           HoppyBrew's own, with a filter by fermenter and kind. -->
      <Card v-else-if="!kegPhase && view === 'notes'">
        <CardContent class="p-3 sm:p-4">
          <BatchAnnotationsList
            :notes="annotations"
            :colors="colorBySource"
            :device-names="deviceNames"
            :dark="isDark"
            @add="openNoteDialog({ draft: { startsAt: Date.now() } })"
            @edit="openNoteDialog({ note: $event })"
            @delete="deleteNote"
          />
        </CardContent>
      </Card>

      <FermentationReadingsView
        v-else-if="!kegPhase && view === 'readings'"
        :batch-id="batchId"
        :readings="readings"
        :summary="readingSummary"
        :excluded-reading-count="excludedReadingCount"
        :device-names="deviceNames"
        :colors="colorBySource"
        :flat-ids="chartData?.flat_reading_id ?? []"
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
    </template>

    <FermentationReadingDialog
      v-model:open="showReadingDialog"
      v-model:form="formData"
      :editing-reading="editingReading"
      :fermenter-required="fermenterRequired"
      :feeding-devices="feedingDevices"
      :phase="phase"
      @save="saveReading"
      @delete="deleteReading"
    />

    <BatchAnnotationDialog
      v-model:open="noteDialog.open"
      :note="noteDialog.note"
      :draft="noteDialog.draft"
      :mode="noteDialog.mode"
      :devices="noteDevices"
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
 * The conditioning and packaged pages show it too (`phase="conditioning"`):
 * the chart for the whole batch with a band from where conditioning started,
 * the readings under it instead of a view switch, and a reading dialog worded
 * for kegs.
 *
 * The chart's element and the chart library (ECharts, `lib/echarts.ts`) stay
 * here: the library travels with the component that draws it
 * (test/build/chartLibrary.spec.ts).
 */
import type { AsBrewed } from '@/composables/asBrewed'
import { computed, ref, onMounted, watch, nextTick } from 'vue'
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
import {
  isCompactChart,
  loadFermentationView,
  saveFermentationView,
  type FermentationPlan,
  type FermentationView,
} from '@/composables/useFermentationSeries'
import { useFermentationTrackerData } from '@/composables/useFermentationTrackerData'
import { useFermentationChart } from '@/composables/useFermentationChart'
import { useFermentationNotes } from '@/composables/useFermentationNotes'
import { useFermentationReadingForm } from '@/composables/useFermentationReadingForm'
import { conditioningMarks, phaseDateMs } from '@/composables/fermentationSeries/phaseMarks'
import { formatDate } from '@/lib/dates'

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
   * Which page shows the tracker. `conditioning` (the conditioning and
   * packaged pages): the chart for the whole batch with the readings under
   * it and no view switch, filters remembered apart from the fermentation
   * page's, a reading dialog worded for kegs that never asks for a fermenter,
   * and a warning while a hydrometer is still assigned.
   */
  phase?: 'fermentation' | 'conditioning'
  /** `batches.conditioning_start_date`: where the chart's conditioning band starts. */
  conditioningStart?: string | null
  /** `batches.packaging_date`: a line on the chart where it was packaged. */
  packagedOn?: string | null
}>()

const phase = computed(() => props.phase ?? 'fermentation')
const kegPhase = computed(() => phase.value === 'conditioning')

const emit = defineEmits<{
  /** The Plan view's corrected pitch time; the phase page saves it. */
  'update-pitch-time': [value: string | null]
}>()

const colorMode = useColorMode()
const isDark = computed(() => colorMode.value === 'dark')
const currentBatchId = () => props.batchId
const currentPlan = () => props.plan ?? null
// The chart's remembered window and switches: the conditioning page's apart
// from the fermentation page's, so "24 h" chosen while fermenting does not
// hide the fermentation half of the whole-batch chart.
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
} = useFermentationTrackerData(currentBatchId, isDark)

// Trend | Plan | Readings | Stats, remembered per batch; Trend by default.
// Always Trend on the conditioning page, which has no view switch.
const view = ref<FermentationView>(kegPhase.value ? 'trend' : loadFermentationView(props.batchId))
const kegReadingsEl = ref<HTMLElement | null>(null)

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
  annotations,
  loading,
  view,
  colorMode,
  isDark,
  createChart: drawChart,
  onPointClick: openReadingById,
  onChartClick,
  onNoteClick: openNoteById,
  beforeDraw: () => {
    chartClick.value = null
  },
  phaseMarks: () =>
    conditioningMarks(
      { conditioningStart: props.conditioningStart, packagedOn: props.packagedOn },
      { dark: isDark.value }
    ),
})

/**
 * The readings listed under the chart on the conditioning page: those from
 * the day conditioning started, or all of them when it has no start date.
 */
const kegStart = computed(() => phaseDateMs(props.conditioningStart))
const kegReadings = computed(() => {
  const start = kegStart.value
  if (start == null) return readings.value
  return readings.value.filter((r) => {
    const t = new Date(r.timestamp).getTime()
    return Number.isFinite(t) && t >= start
  })
})
const kegReadingsNote = computed(() => {
  if (kegStart.value == null) {
    return 'Every reading of this batch. Add a conditioning start date to list only the keg readings.'
  }
  const since = formatDate(String(props.conditioningStart).slice(0, 10), { empty: '' })
  return `Readings since conditioning started${since ? ` on ${since}` : ''}. The chart above shows the whole batch.`
})

const setView = async (next: FermentationView) => {
  if (kegPhase.value) {
    // No views here: "All readings" and "Manage" go to the list under the chart.
    if (next === 'readings') kegReadingsEl.value?.scrollIntoView?.({ behavior: 'smooth' })
    return
  }
  view.value = next
  saveFermentationView(props.batchId, next)
  if (next === 'trend') {
    // The chart's element is back in the page: the watch on it draws the
    // chart once it is laid out.
    await nextTick()
  } else {
    destroyChart()
  }
}

const refreshData = async () => {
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
    view.value = kegPhase.value ? 'trend' : loadFermentationView(id)
  }
)

// The conditioning band moves with a corrected start date or a packaging run.
watch(
  () => [props.conditioningStart, props.packagedOn],
  () => {
    if (chartData.value) renderCharts()
  }
)

// A note saved from the page's header menu: fetch the notes again.
watch(
  () => props.notesRevision,
  () => fetchAnnotations()
)

// The plan arrives separately (and changes when the pitch time is corrected).
watch(
  () => props.plan,
  () => {
    if (chartData.value) renderCharts()
  }
)
</script>
