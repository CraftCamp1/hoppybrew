/**
 * Fermentation readings as one combined chart, one colour per fermenter.
 *
 * Batch 34 (2026-12-06) was split into two FermZillas with an iSpindel in each.
 * The tracker drew every reading as one line, so the curve zigzagged between
 * two vessels and "current gravity" was whichever sensor spoke last. Each
 * reading now carries its source (`device_id`, null for a reading typed in
 * without a fermenter), and the chart draws:
 *
 * - **colour = source** (FermZilla A orange, B blue, a third aqua, "Manual"
 *   violet), so the two vessels can be told apart at a glance. Until 7 Dec 2026
 *   colour was the metric and line style the source, and on the brewer's screen
 *   both iSpindels were the same amber -- the dash pattern was the only cue.
 *   The palette is the dataviz skill's validated categorical order (adjacent
 *   CVD and normal-vision separation pass in light and dark mode), stepped for
 *   the dark surface rather than reused;
 * - **line style / marker = metric**: gravity a solid line, temperature a
 *   short-dashed thinner line, pH and pressure markers (circle, diamond),
 *   because they are hand-read spot checks and a line between two of them days
 *   apart would invent a curve. With a single source (one iSpindel, nothing
 *   typed in) colour goes back to the metric, since there is then no fermenter
 *   to tell apart;
 * - **markers for every "Manual" series**, for the same reason;
 * - **the plan's targets in neutral grey**, behind the readings.
 *
 * Colour follows the entity, never its position: hiding FermZilla A in the
 * filters must not repaint B. So colours are assigned over all sources before
 * the view's filters are applied.
 *
 * One chart rather than four, with a shared crosshair and tooltip, because the
 * point is correlation: a temperature step and the gravity reacting to it
 * should be readable at a glance. ABV and attenuation are left off the chart
 * (they are gravity, rescaled) and stay in the stat cards.
 *
 * Pure functions, so the rules are tested without mounting the tracker.
 */

// ---------------------------------------------------------------------------
// The modules behind this file (#66). It was one 1,200-line file; the code now
// lives in `composables/fermentationSeries/`, one module per concern, and this
// file re-exports exactly the names it always exported, so no caller changed.
// The folder is not scanned by Nuxt's auto-import (only the top level of
// `composables/` is), so its internal helpers -- `num`, `ms`, the dark metric
// colours -- stay internal and the auto-imported names are the ones below.
//
//   sources       readings grouped per fermenter, latest values
//   palette       source and metric colours, axis ids
//   plan          plan types, target lines, step bands, "now" line
//   layout        view/filter types, phone layout, axes, window moves
//   tooltip       the hovered-time tooltip
//   chartOptions  the ECharts options, put together
//   preferences   range presets, remembered filters and view
// ---------------------------------------------------------------------------

import { planOverlay as overlayForPlan } from './fermentationSeries/plan'
import { buildFermentationChartOptions as chartOptionsFor } from './fermentationSeries/chartOptions'
import type { ReadingSource } from './fermentationSeries/sources'
import type { FermentationPlan } from './fermentationSeries/plan'
import type { ChartTheme, ChartView } from './fermentationSeries/layout'

export {
  MANUAL_SOURCE_NAME,
  groupBySource,
  latestPerSource,
} from './fermentationSeries/sources'
export type {
  ChartData,
  SeriesPoint,
  ReadingSource,
  SourceLatest,
} from './fermentationSeries/sources'

export {
  SOURCE_COLORS,
  METRIC_COLORS,
  METRIC_COLORS_DARK,
  TARGET_COLORS,
  TARGET_COLORS_DARK,
  sourceColors,
  AXIS_IDS,
} from './fermentationSeries/palette'

export { psiToBar } from './fermentationSeries/plan'

/*
 * The two that hand ECharts options to the rest of the app, typed here as
 * they always were: open records the callers and their specs read freely.
 * The modules write them as `Record<string, unknown>` (#239: no new `any` in
 * composables/); this file is on that rule's backlog list, and these two
 * types are what still keep it there. The values are the modules' own
 * functions, not wrappers.
 */
export const planOverlay: (
  plan: FermentationPlan | null | undefined,
  now?: number,
  dark?: boolean
) => {
  series: Record<string, any>[]
  plotBands: any[]
  plotLines: any[]
  hasPressure: boolean
} = overlayForPlan

export const buildFermentationChartOptions: (
  sources: ReadingSource[],
  theme?: ChartTheme,
  plan?: FermentationPlan | null,
  now?: number,
  view?: ChartView
) => Record<string, any> = chartOptionsFor

export type {
  PlanStep,
  PlanTargetPoint,
  FermentationPlan,
} from './fermentationSeries/plan'

export {
  COMPACT_CHART_WIDTH,
  isCompactChart,
  COMPACT_LOOKAHEAD_MS,
  COMPACT_LOOKBEHIND_MS,
  chartExtent,
  compactRange,
  chartAxes,
  windowFromExtremes,
} from './fermentationSeries/layout'
export type {
  ChartMetricKey,
  ChartToggleKey,
  ChartTheme,
  ChartView,
  ChartExtent,
  ChartAxes,
} from './fermentationSeries/layout'

export {
  TOOLTIP_READING_WINDOW_MS,
  nearestReading,
  targetAt,
  tooltipRows,
  stepAt,
  fermentationTooltip,
} from './fermentationSeries/tooltip'
export type { TooltipSeries, TooltipRow } from './fermentationSeries/tooltip'

export {
  RANGE_PRESETS,
  rangeForPreset,
  DEFAULT_CHART_FILTERS,
  chartFiltersKey,
  loadChartFilters,
  saveChartFilters,
  FERMENTATION_VIEWS,
  fermentationViewKey,
  loadFermentationView,
  saveFermentationView,
} from './fermentationSeries/preferences'
export type {
  RangePreset,
  ChartFilters,
  FermentationView,
} from './fermentationSeries/preferences'
