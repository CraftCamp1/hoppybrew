/**
 * What the fermentation page remembers per batch: the chart's time window,
 * the filters, and which view was open (part of
 * `composables/useFermentationSeries`).
 */
import { ms } from './shared'
import type { ChartToggleKey } from './layout'
import { tx } from '@/lib/translate'

// ---------------------------------------------------------------------------
// Time-range presets
// ---------------------------------------------------------------------------

export type RangePreset = '24h' | '3d' | '7d' | 'pitch' | 'all'

export const RANGE_PRESETS: { key: RangePreset; label: string }[] = [
  { key: '24h', label: '24 h' },
  { key: '3d', label: tx('3 days') },
  { key: '7d', label: tx('7 days') },
  { key: 'pitch', label: tx('Since pitch') },
  { key: 'all', label: tx('All') },
]

const HOUR = 3600 * 1000

/**
 * The visible window for a preset: `{min, max}` in ms, max null for "up to the
 * newest point". "Since pitch" without a pitch time falls back to everything.
 *
 * The last 24 h, 3 days and 7 days end now: the newest point is the plan's
 * target, weeks ahead, so "24 h" up to it showed three weeks of mostly future
 * (owner's batch 34, 7 Dec 2026). The plan ahead is a pan or a scroll away.
 */
export function rangeForPreset(
  preset: RangePreset,
  now: number,
  pitchedAt: string | null | undefined = null
): { min: number | null; max: number | null } {
  switch (preset) {
    case '24h':
      return { min: now - 24 * HOUR, max: now }
    case '3d':
      return { min: now - 72 * HOUR, max: now }
    case '7d':
      return { min: now - 168 * HOUR, max: now }
    case 'pitch': {
      const t = ms(pitchedAt ?? null)
      return { min: t, max: null }
    }
    default:
      return { min: null, max: null }
  }
}

// ---------------------------------------------------------------------------
// Remembered filter choices, per batch
// ---------------------------------------------------------------------------

export interface ChartFilters {
  preset: RangePreset
  hiddenMetrics: ChartToggleKey[]
  hiddenSources: string[]
}

export const DEFAULT_CHART_FILTERS: ChartFilters = {
  preset: 'all',
  hiddenMetrics: [],
  hiddenSources: [],
}

export const chartFiltersKey = (batchId: number | string) =>
  `hoppybrew.fermentationChart.${batchId}`

const PRESET_KEYS = new Set(RANGE_PRESETS.map((p) => p.key))
const TOGGLE_KEYS = new Set<string>(['gravity', 'temperature', 'ph', 'pressure', 'target', 'notes', 'carbonation'])

/**
 * The saved filters for a batch, or the defaults. What is stored is what is
 * *hidden*, so a fermenter added later shows up without anyone ticking it.
 * Anything unreadable is ignored rather than trusted.
 */
export function loadChartFilters(
  batchId: number | string,
  storage: Pick<Storage, 'getItem'> | null | undefined = typeof localStorage !== 'undefined'
    ? localStorage
    : null
): ChartFilters {
  try {
    const raw = storage?.getItem(chartFiltersKey(batchId))
    if (!raw) return { ...DEFAULT_CHART_FILTERS }
    const parsed = JSON.parse(raw)
    return {
      preset: PRESET_KEYS.has(parsed?.preset) ? parsed.preset : 'all',
      hiddenMetrics: Array.isArray(parsed?.hiddenMetrics)
        ? parsed.hiddenMetrics.filter((k: unknown) => typeof k === 'string' && TOGGLE_KEYS.has(k))
        : [],
      hiddenSources: Array.isArray(parsed?.hiddenSources)
        ? parsed.hiddenSources.filter((k: unknown) => typeof k === 'string')
        : [],
    }
  } catch {
    return { ...DEFAULT_CHART_FILTERS }
  }
}

export function saveChartFilters(
  batchId: number | string,
  filters: ChartFilters,
  storage: Pick<Storage, 'setItem'> | null | undefined = typeof localStorage !== 'undefined'
    ? localStorage
    : null
) {
  try {
    storage?.setItem(chartFiltersKey(batchId), JSON.stringify(filters))
  } catch {
    // Private mode or a full quota: the filters just will not be remembered.
  }
}

/**
 * The fermentation page's views (owner, 7 Dec 2026: trend first). Trend is
 * the chart; Plan the step timeline and the pitch time; Notes the timeline
 * notes (0076); Readings the table; Stats the per-fermenter numbers.
 */
export type FermentationView = 'trend' | 'plan' | 'notes' | 'readings' | 'stats'

export const FERMENTATION_VIEWS: { key: FermentationView; label: string; icon: string }[] = [
  { key: 'trend', label: tx('Trend'), icon: 'mdi:chart-line' },
  { key: 'plan', label: tx('Plan'), icon: 'mdi:chart-timeline-variant' },
  { key: 'notes', label: tx('Notes'), icon: 'mdi:note-text-outline' },
  { key: 'readings', label: tx('Readings'), icon: 'mdi:table' },
  { key: 'stats', label: tx('Stats'), icon: 'mdi:beer' },
]

export const fermentationViewKey = (batchId: number | string) =>
  `hoppybrew.fermentationView.${batchId}`

/** The view last chosen for this batch; Trend when none (or an unknown one). */
export function loadFermentationView(
  batchId: number | string,
  storage: Pick<Storage, 'getItem'> | null | undefined = typeof localStorage !== 'undefined'
    ? localStorage
    : null
): FermentationView {
  try {
    const value = storage?.getItem(fermentationViewKey(batchId))
    return FERMENTATION_VIEWS.some((v) => v.key === value) ? (value as FermentationView) : 'trend'
  } catch {
    return 'trend'
  }
}

export function saveFermentationView(
  batchId: number | string,
  view: FermentationView,
  storage: Pick<Storage, 'setItem'> | null | undefined = typeof localStorage !== 'undefined'
    ? localStorage
    : null
) {
  try {
    storage?.setItem(fermentationViewKey(batchId), view)
  } catch {
    // Not remembered; the page still works.
  }
}

// ---------------------------------------------------------------------------
// The conditioning page
// ---------------------------------------------------------------------------

/**
 * The conditioning page's time windows: the fermentation page's without
 * "Since pitch", which is not a moment in a keg's life. "All" is from the
 * day the beer was packaged.
 */
export const CONDITIONING_RANGE_PRESETS = RANGE_PRESETS.filter((p) => p.key !== 'pitch')

/**
 * The conditioning page's views. Trend is the chart; Readings the readings
 * typed in since the beer was packaged; Notes the timeline notes since then;
 * Flavour what the beer should taste of, next to what was tasted;
 * Setup what is set once (how it was packaged, the target, the dates).
 */
export type ConditioningView = 'trend' | 'readings' | 'notes' | 'flavour' | 'setup'

export const CONDITIONING_VIEWS: { key: ConditioningView; label: string; icon: string }[] = [
  { key: 'trend', label: tx('Trend'), icon: 'mdi:chart-line' },
  { key: 'readings', label: tx('Readings'), icon: 'mdi:table' },
  { key: 'notes', label: tx('Notes'), icon: 'mdi:note-text-outline' },
  { key: 'flavour', label: tx('Flavour'), icon: 'lucide:chart-pie' },
  { key: 'setup', label: tx('Setup'), icon: 'mdi:tune' },
]

/** Kept apart from the fermentation page's choice for the same batch. */
export const conditioningViewKey = (batchId: number | string) =>
  `hoppybrew.conditioningView.${batchId}`

/** The view last chosen for this batch; Trend when none (or an unknown one). */
export function loadConditioningView(
  batchId: number | string,
  storage: Pick<Storage, 'getItem'> | null | undefined = typeof localStorage !== 'undefined'
    ? localStorage
    : null
): ConditioningView {
  try {
    const value = storage?.getItem(conditioningViewKey(batchId))
    return CONDITIONING_VIEWS.some((v) => v.key === value) ? (value as ConditioningView) : 'trend'
  } catch {
    return 'trend'
  }
}

export function saveConditioningView(
  batchId: number | string,
  view: ConditioningView,
  storage: Pick<Storage, 'setItem'> | null | undefined = typeof localStorage !== 'undefined'
    ? localStorage
    : null
) {
  try {
    storage?.setItem(conditioningViewKey(batchId), view)
  } catch {
    // Not remembered; the page still works.
  }
}
