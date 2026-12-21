/**
 * The fermentation tracker's trend chart: the toolbar's state (time window,
 * dragged zoom, hidden metrics and fermenters, "Show whole plan"), the phone
 * layout, and drawing the chart into its element.
 *
 * Extracted from `FermentationTracker.vue` (#66) with no change to when the
 * chart is drawn. The tracker keeps the chart's element and the chart library
 * itself (it passes `createChart`, ECharts through `lib/echarts.ts`), so the
 * library still travels with the component that draws it (see
 * test/build/chartLibrary.spec.ts). The watchers are registered here in the
 * order the tracker used to register them.
 */
import { computed, onBeforeUnmount, nextTick, ref, watch, type ComputedRef, type Ref } from 'vue'
import { useResizeObserver } from '@vueuse/core'
import {
  annotationOverlay,
  withAnnotations,
  type BatchAnnotation,
  type ChartClick,
} from '@/composables/batchAnnotations'
import {
  buildFermentationChartOptions,
  chartAxes,
  chartExtent,
  compactRange,
  isCompactChart,
  loadChartFilters,
  rangeForPreset,
  saveChartFilters,
  type ChartFilters,
  type ChartData,
  type ChartToggleKey,
  type FermentationPlan,
  type RangePreset,
  type ReadingSource,
} from '@/composables/useFermentationSeries'
// Not on the facade, which keeps the names it had before the split (#66).
import { isShortChart } from '@/composables/fermentationSeries/layout'
import { chartTheme, METRIC_TOGGLES, toggleIn } from '@/composables/fermentationTracker'
import { usePressureUnit } from '@/composables/usePressureUnit'
import { NO_PHASE_MARKS, type PhaseMarks } from '@/composables/fermentationSeries/phaseMarks'

/** What drawing needs from the chart library: a chart that can be destroyed. */
export interface DrawnChart {
  destroy: () => void
}

export interface FermentationChartOptions {
  batchId: () => number | string
  plan: () => FermentationPlan | null
  /** The chart's element (only in the page while the Trend view is shown). */
  chartEl: Ref<HTMLElement | null>
  chartData: Ref<ChartData | null>
  chartSources: ComputedRef<ReadingSource[]>
  annotations: Ref<BatchAnnotation[]>
  loading: Ref<boolean>
  /** The view shown; the chart is in the page while it is `trend`. */
  view: Ref<string>
  colorMode: Ref<string>
  isDark: Ref<boolean>
  /** `drawChart(el, options)` (lib/echarts.ts). */
  createChart: (el: HTMLElement, options: Record<string, unknown>) => DrawnChart
  onPointClick: (readingId: number) => void
  onChartClick: (click: ChartClick) => void
  onNoteClick: (noteId: number) => void
  /** Called just before each drawing (the "Add note here" box closes). */
  beforeDraw: () => void
  /**
   * Bands and lines for the batch's phases (where conditioning started,
   * `fermentationSeries/phaseMarks`). Drawn with the notes' but not switched
   * off with them. Optional: none by default.
   */
  phaseMarks?: () => PhaseMarks
  /**
   * The toolbar's switches, when the page has its own list (the conditioning
   * page: no gravity or pH, and the carbonation estimate). The fermentation
   * page's by default.
   */
  metricToggles?: () => { key: ChartToggleKey; label: string }[]
  /**
   * A last pass over the chart's options before the notes are merged in (the
   * conditioning page adds its carbonation curve here). Must not change the
   * options it is given.
   */
  decorate?: (
    options: Record<string, unknown>,
    view: { dark: boolean; compact: boolean; hiddenMetrics: ChartToggleKey[] }
  ) => Record<string, unknown>
  /**
   * Whether a phone's open-ended window ends a little after now
   * (`compactRange`), with "Show whole plan" to undo it. On by default; off
   * on the conditioning page, whose chart is a week or two and is shown whole.
   */
  compactWindow?: () => boolean
  /**
   * The smallest span each value axis may be fitted to, by axis id
   * (`ChartView.minSpan`). None by default.
   */
  minSpan?: () => Record<string, number> | undefined
}

export function useFermentationChart(o: FermentationChartOptions) {
  let fermentationChart: DrawnChart | null = null
  // The element the chart was last drawn into; whether the chart data and notes
  // have come in at all, and again since that drawing: see the watch on
  // `chartEl` below.
  let renderedInto: HTMLElement | null = null
  let chartReady = false
  let chartStale = false

  // Chart filters: remembered per batch (localStorage), so coming back to the
  // batch shows the same window and the same lines.
  const filters = ref<ChartFilters>(loadChartFilters(o.batchId()))
  // A window dragged on the chart. Not remembered: a zoom is a look, a preset is
  // a preference.
  const zoomRange = ref<{ min: number; max: number } | null>(null)

  const persistFilters = () => saveChartFilters(o.batchId(), filters.value)

  // Laid out for a phone: decided on the chart's own width (isCompactChart),
  // first from the tracker's box at mount so the toolbar and help text do not
  // flash their desktop form, then from the chart as it is resized.
  const compact = ref(false)
  // Short: a phone held sideways (isShortChart of the chart's height, #695).
  const short = ref(false)
  // The tooltip says a pressure in psi and bar, this one first.
  const pressureFirst = usePressureUnit()
  // "Show whole plan" on a phone: the open-ended windows run to the end of the
  // plan, as on a desktop. A look, not a preference: not remembered.
  const wholePlan = ref(false)

  const setPreset = (preset: RangePreset) => {
    filters.value = { ...filters.value, preset }
    zoomRange.value = null
    wholePlan.value = false
    persistFilters()
    renderCharts()
  }

  const resetZoom = () => {
    zoomRange.value = null
    renderCharts()
  }

  const toggleMetric = (key: ChartToggleKey) => {
    filters.value = { ...filters.value, hiddenMetrics: toggleIn(filters.value.hiddenMetrics, key) }
    persistFilters()
    renderCharts()
  }

  const toggleSource = (key: string) => {
    filters.value = { ...filters.value, hiddenSources: toggleIn(filters.value.hiddenSources, key) }
    persistFilters()
    renderCharts()
  }

  const pitchedAt = computed(() => o.plan()?.started_at ?? null)

  /** Pressed: the whole plan under "All", with no zoom on top. */
  const wholePlanOn = computed(
    () => wholePlan.value && filters.value.preset === 'all' && !zoomRange.value
  )

  const toggleWholePlan = () => {
    if (wholePlanOn.value) {
      wholePlan.value = false
      zoomRange.value = null
      renderCharts()
      return
    }
    filters.value = { ...filters.value, preset: 'all' }
    persistFilters()
    zoomRange.value = null
    wholePlan.value = true
    renderCharts()
  }

  /** Readings' and plan's span, for a phone's default window. */
  const extent = computed(() => chartExtent(o.chartSources.value, o.plan()))

  const compactWindow = () => o.compactWindow?.() ?? true
  const metricToggles = () => o.metricToggles?.() ?? METRIC_TOGGLES

  // Offered on a phone when the plan runs on past the phone's window.
  const showWholePlanToggle = computed(
    () =>
      compactWindow() &&
      compact.value &&
      (wholePlan.value ||
        compactRange({ min: null, max: null }, extent.value, Date.now()).max != null)
  )

  // On a phone, only the switches for what this batch has (no pH button on a
  // batch without a pH reading); on a desktop, all of them, as before.
  const shownMetricToggles = computed(() => {
    if (!compact.value) return metricToggles()
    const axes = chartAxes(o.chartSources.value, o.plan(), true)
    const has: Record<ChartToggleKey, boolean> = {
      ...axes,
      target: !!o.plan()?.target?.length,
      notes: o.annotations.value.length > 0,
      // Only on a page that lists it, and that page always has it.
      carbonation: true,
    }
    return metricToggles().filter((t) => has[t.key])
  })

  /**
   * The visible window: a dragged zoom wins over the remembered preset. On a
   * phone an open-ended preset ends a little after now (compactRange) unless
   * "Show whole plan" is on.
   */
  const visibleRange = () => {
    if (zoomRange.value) return zoomRange.value
    const now = Date.now()
    const range = rangeForPreset(filters.value.preset, now, pitchedAt.value)
    return compactWindow() && compact.value && !wholePlan.value
      ? compactRange(range, extent.value, now)
      : range
  }

  const renderCharts = () => {
    const el = o.chartEl.value
    // While the readings load, the spinner is about to replace the chart's
    // element: drawing into it would be lost. The watch on the element draws
    // into the new one.
    if (!o.chartData.value || !el || o.loading.value) return
    // The chart is laid out by now: its width decides the layout.
    const width = el.clientWidth
    if (width > 0) compact.value = isCompactChart(width)
    const height = el.clientHeight
    if (height > 0) short.value = isShortChart(height)
    const range = visibleRange()
    const built = buildFermentationChartOptions(
      o.chartSources.value,
      chartTheme(o.colorMode.value === 'dark'),
      o.plan(),
      Date.now(),
      {
        dark: o.isDark.value,
        hiddenMetrics: filters.value.hiddenMetrics,
        hiddenSources: filters.value.hiddenSources,
        xMin: range.min,
        xMax: range.max,
        compact: compact.value,
        short: short.value,
        pressureUnit: pressureFirst.value,
        minSpan: o.minSpan?.(),
        onPointClick: o.onPointClick,
        onZoom: (next) => {
          zoomRange.value = next
          renderCharts()
        },
        // Panned or scrolled: the chart has already moved; remember the window
        // so a refresh or a filter change keeps it, and offer Reset zoom. Back
        // to all the data under "All" is simply "All" again.
        onWindowMove: (range, coversAll) => {
          zoomRange.value = coversAll && filters.value.preset === 'all' ? null : range
        },
      }
    )
    const options = o.decorate
      ? o.decorate(built, {
          dark: o.isDark.value,
          compact: compact.value,
          hiddenMetrics: filters.value.hiddenMetrics,
        })
      : built
    // The timeline notes on top (0076), unless switched off in the toolbar.
    // Merged in rather than built in: see composables/batchAnnotations.
    const notesOn = !filters.value.hiddenMetrics.includes('notes')
    const notes = notesOn
      ? annotationOverlay(o.annotations.value, o.chartSources.value, {
          dark: o.isDark.value,
          hiddenSources: filters.value.hiddenSources,
        })
      : { plotLines: [], plotBands: [], markers: [], spans: [] }
    // The phases go under the notes (first in the marks), on with or without them.
    const phases = o.phaseMarks?.() ?? NO_PHASE_MARKS
    const withNotes = withAnnotations(
      options,
      {
        ...notes,
        plotBands: [...phases.plotBands, ...notes.plotBands],
        plotLines: [...phases.plotLines, ...notes.plotLines],
      },
      { onChartClick: o.onChartClick, onNoteClick: o.onNoteClick }
    )
    o.beforeDraw()
    // Re-rendering (refresh, colour mode) used to stack new charts on old ones.
    fermentationChart?.destroy()
    fermentationChart = o.createChart(el, withNotes)
    renderedInto = el
    chartStale = false
  }

  /** The chart leaves the page (another view): let it go. */
  const destroyChart = () => {
    fermentationChart?.destroy()
    fermentationChart = null
  }

  /**
   * The chart data and the notes are in: draw once the chart's element is laid
   * out. Otherwise the chart measures a 0-width element and is drawn at a
   * fallback size, which overflowed narrow (mobile) viewports.
   */
  const drawWhenLaidOut = async () => {
    chartReady = true
    chartStale = true
    await nextTick()
    // Unless the watch on the chart's element has drawn it meanwhile.
    if (chartStale) renderCharts()
  }

  /** Another batch's page reuses the component: its own remembered filters. */
  const resetForBatch = (id: number | string) => {
    filters.value = loadChartFilters(id)
    zoomRange.value = null
  }

  // Draw into the chart's element whenever a new one appears: back from another
  // view, or out from under the loading spinner. The chart data and the readings
  // load side by side; when the chart data won, its render found no element (the
  // spinner was still up) and the trend stayed empty until a refresh -- one page
  // load in three on a phone in testing.
  watch(
    o.chartEl,
    (el) => {
      if (el && chartReady && (el !== renderedInto || chartStale)) renderCharts()
    },
    { flush: 'post' }
  )

  // A phone turned sideways, or a desktop window narrowed past the breakpoint:
  // redraw in the other layout. Within a layout the chart fits its box by
  // itself (lib/echarts.ts).
  // Turned sideways, the chart is also short (#695).
  useResizeObserver(o.chartEl, (entries) => {
    const width = entries[0]?.contentRect.width ?? 0
    if (width > 0) compact.value = isCompactChart(width)
    const height = entries[0]?.contentRect.height ?? 0
    if (height > 0) short.value = isShortChart(height)
  })
  watch([compact, short], () => {
    if (o.chartData.value && o.view.value === 'trend') renderCharts()
  })

  onBeforeUnmount(() => {
    fermentationChart?.destroy()
    fermentationChart = null
  })

  return {
    filters,
    zoomRange,
    compact,
    short,
    wholePlan,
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
  }
}
