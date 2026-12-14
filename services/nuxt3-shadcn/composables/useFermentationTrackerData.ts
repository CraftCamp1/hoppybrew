/**
 * What the fermentation tracker shows: the batch's readings, the chart data,
 * the devices feeding it, and what is derived from them (one line per
 * fermenter, its colour, its latest values, the per-fermenter counts).
 *
 * Extracted from `FermentationTracker.vue` (#66) with the requests unchanged:
 * the tracker decides when to load (see its `refreshData`), this holds the
 * state and the three loaders.
 */
import { computed, ref, type Ref } from 'vue'
import { refusedAs } from '@/composables/useApi'
import { useDevices, type Device } from '@/composables/useDevices'
import {
  useFermentationReadings,
  type FermentationReading,
} from '@/composables/useFermentationReadings'
import {
  groupBySource,
  latestPerSource,
  sourceColors,
  type ChartData,
  type SourceLatest,
} from '@/composables/useFermentationSeries'
import { readingSummaryRows } from '@/composables/fermentationTracker'
import { errorMessage } from '@/lib/errors'

export function useFermentationTrackerData(
  batchId: () => number | string,
  isDark: Ref<boolean>
) {
  const { listReadings, getChartData } = useFermentationReadings()
  const { listBatchDevices } = useDevices()

  const loading = ref(false)
  const error = ref<string | null>(null)
  const readings = ref<FermentationReading[]>([])
  const chartData = ref<ChartData | null>(null)
  const feedingDevices = ref<Device[]>([])

  const fetchReadings = async () => {
    try {
      loading.value = true
      error.value = null

      readings.value = await listReadings(batchId()).catch(
        refusedAs('Failed to fetch readings')
      )
    } catch (err) {
      error.value = errorMessage(err, String(err))
      console.error('Error fetching readings:', err)
    } finally {
      loading.value = false
    }
  }

  const fetchChartData = async () => {
    try {
      chartData.value = await getChartData<ChartData>(batchId())
    } catch (err) {
      console.error('Error fetching chart data:', err)
    }
  }

  const fetchFeedingDevices = async () => {
    // Reuses the existing /devices list with a batch filter -- no new read
    // surface for what is at most a handful of rows.
    try {
      feedingDevices.value = await listBatchDevices(batchId())
    } catch (err) {
      // A missing device list must never hide the readings themselves, which are
      // the point of this view. Log it and show the charts.
      console.error('Error fetching devices for batch:', err)
      feedingDevices.value = []
    }
  }

  // Readings per source (each iSpindel, then "Manual"), from chart-data, which
  // has already blanked the gravity of flat readings and left out hidden ones.
  const chartSources = computed(() => groupBySource(chartData.value))
  const multiSource = computed(() => chartSources.value.length > 1)
  // One colour per fermenter, the same on the chart, the cards, the toolbar and
  // the readings table.
  const colorBySource = computed<Record<string, string>>(() =>
    Object.fromEntries(sourceColors(chartSources.value, isDark.value))
  )
  const deviceNames = computed<Record<string, string>>(() => {
    const names: Record<string, string> = {}
    for (const d of feedingDevices.value) names[String(d.id)] = d.name
    return { ...names, ...(chartData.value?.devices || {}) }
  })
  // Latest values per fermenter, for the status strip and the Stats view.
  const latestSources = computed<SourceLatest[]>(() => latestPerSource(chartSources.value))

  /** Per fermenter: how many readings, and when the newest arrived. */
  const readingSummary = computed(() => readingSummaryRows(readings.value, deviceNames.value))

  const readingCountOf = (key: string) =>
    readingSummary.value.find((row) => row.key === key)?.count ?? 0

  const flatReadingCount = computed(() =>
    Array.isArray(chartData.value?.flat_reading_id)
      ? chartData.value.flat_reading_id.length
      : 0
  )

  const excludedReadingCount = computed(() =>
    Array.isArray(chartData.value?.excluded_reading_id)
      ? chartData.value.excluded_reading_id.length
      : 0
  )

  return {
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
  }
}
