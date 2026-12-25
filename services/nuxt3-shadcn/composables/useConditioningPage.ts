/**
 * What the conditioning page is made from: the batch's packaging record, the
 * readings typed in since, and the carbonation estimate. Used by the tracker
 * when it shows the conditioning page (`phase="conditioning"`).
 *
 * It answers the page's questions in one place -- is the beer conditioning
 * now and may this user change it, kegs or bottles, since when, what the
 * header says -- and turns the estimate into what the chart draws: the
 * targets as a plan with no steps, the carbonation curve, and the "now" and
 * "ready" lines (`fermentationSeries/conditioning`).
 *
 * A finished batch looked back at, and a viewer, get the same page without
 * its buttons (`canAct`).
 */
import { computed, ref, type Ref } from 'vue'
import type { Batch } from '@/composables/useBatches'
import { useCarbonationEstimate } from '@/composables/useCarbonationEstimate'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { usePressureUnit } from '@/composables/usePressureUnit'
import { useUserPreferences } from '@/composables/useUserPreferences'
import type { BatchAnnotation } from '@/composables/batchAnnotations'
import type { ChartToggleKey } from '@/composables/fermentationSeries/layout'
import {
  CONDITIONING_MIN_SPAN,
  carbonationCurveKey,
  carbonationLines,
  conditioningPlan,
  conditioningSpan,
  withCarbonation,
  withMarkerLegend,
  type ConditioningReading,
} from '@/composables/fermentationSeries/conditioning'
import { phaseDateMs, type PhaseMarks } from '@/composables/fermentationSeries/phaseMarks'
import type { EstimateFormat } from '@/lib/carbonationEstimate'
import { formatKegTemp, suggestedTarget } from '@/lib/carbonationGuide'
import {
  conditioningDay,
  conditioningMethod,
  conditioningStartDay,
  daysUntil,
  hasPackagingRecord,
  isConditioningNow,
  packagedIntoText,
} from '@/lib/conditioningPage'
import { formatDate, formatShortDate } from '@/lib/dates'
import { formatPressure } from '@/lib/pressure'
import { tx } from '@/lib/translate'

export interface ConditioningPageOptions {
  /** The batch, or null where the tracker is not the conditioning page. */
  batch: () => Batch | null
  batchId: () => number | string
  /** The readings listed (hand readings since conditioning started). */
  readings: Ref<ConditioningReading[]>
  isDark: Ref<boolean>
}

export function useConditioningPage(o: ConditioningPageOptions) {
  const { estimate, fetchEstimate } = useCarbonationEstimate(o.batchId)
  const { readOnly, load: loadCurrentUser } = useCurrentUser()
  const { preferences } = useUserPreferences()
  const pressureFirst = usePressureUnit()
  // The moment the page's figures are for: moved on with each refresh.
  const now = ref(Date.now())

  /** Viewing a phase is not being in it: only a conditioning batch acts here. */
  const current = computed(() => isConditioningNow(o.batch()))
  const hasRecord = computed(() => hasPackagingRecord(o.batch()))
  /** Conditioning now, and not a viewer: the page's buttons are offered. */
  const canAct = computed(() => current.value && !readOnly.value)
  /** Kegs or bottles; the estimate's word when it has one. */
  const method = computed(() => estimate.value?.method ?? conditioningMethod(o.batch()))
  /** A regulator to read: everything but bottles. */
  const hasPressure = computed(() => method.value !== 'bottles')

  const startDay = computed(() => conditioningStartDay(o.batch()))
  const startMs = computed(() => phaseDateMs(startDay.value))
  /** Where the page's readings and notes start, for the readings request. */
  const since = computed(() =>
    startMs.value == null ? null : new Date(startMs.value).toISOString()
  )

  /** "Conditioning", then what is known: the day, and how it was packaged. */
  const titleDetails = computed(() => {
    const day = current.value ? conditioningDay(o.batch(), new Date(now.value)) : null
    return [day == null ? null : tx('day {0}', [day]), packagedIntoText(o.batch())].filter(
      (part): part is string => !!part
    )
  })

  const temperatureUnit = computed(() =>
    preferences.value?.temperatureUnit === 'fahrenheit' ? 'fahrenheit' : 'celsius'
  )
  /** How this page writes a date, a temperature and a pressure. */
  const format = computed<EstimateFormat>(() => ({
    date: (iso) => formatShortDate(iso, { empty: '' }),
    temperature: (celsius) => formatKegTemp(celsius, temperatureUnit.value),
    pressure: (psi) => formatPressure(psi, pressureFirst.value),
  }))

  const newestReading = (counts: (r: ConditioningReading) => boolean) => {
    let newest: ConditioningReading | null = null
    let newestAt = -Infinity
    for (const r of o.readings.value) {
      if (r.excluded || !counts(r)) continue
      const t = new Date(r.timestamp).getTime()
      if (Number.isFinite(t) && t > newestAt) {
        newest = r
        newestAt = t
      }
    }
    return newest
  }
  /** The newest reading on the chart. */
  const latest = computed(() => newestReading(() => true))

  /** The storage temperature read last; null when nobody read one. */
  const storageReading = computed(() => newestReading((r) => r.temperature != null)?.temperature ?? null)

  // --- the chart -------------------------------------------------------------

  const span = computed(() =>
    conditioningSpan({
      start: startMs.value,
      estimate: estimate.value,
      readings: o.readings.value
        .filter((r) => !r.excluded)
        .map((r) => new Date(r.timestamp).getTime())
        .filter((t) => Number.isFinite(t)),
      now: now.value,
      current: current.value,
    })
  )
  /** The targets, as the chart takes them: a plan with no steps. */
  const plan = computed(() => conditioningPlan(estimate.value, span.value, now.value))
  /** Nothing dates the chart: no start date, no reading, no estimate. */
  const nothingToChart = computed(() => span.value == null)

  /** The "now" and "ready" lines, drawn with the chart's marks. */
  const marks = (): PhaseMarks => ({
    plotBands: [],
    plotLines: span.value
      ? carbonationLines(estimate.value, {
          now: now.value,
          current: current.value,
          dark: o.isDark.value,
        })
      : [],
  })

  /** The carbonation curve, merged into the chart's options. */
  const decorate = (
    options: Record<string, unknown>,
    view: { dark: boolean; compact: boolean; hiddenMetrics: ChartToggleKey[] }
  ) =>
    withCarbonation(withMarkerLegend(options), estimate.value, {
      dark: view.dark,
      compact: view.compact,
      hidden: view.hiddenMetrics.includes('carbonation'),
    })

  /** Which carbonation curve is which, when the kegs are at several fill levels. */
  const curveKey = computed(() => carbonationCurveKey(estimate.value, o.isDark.value))

  /** The notes written since conditioning started (all of them without a date). */
  const notesSince = (notes: BatchAnnotation[]) => {
    const start = startMs.value
    if (start == null) return notes
    return notes.filter((note) => {
      const end = new Date(note.ends_at ?? note.starts_at).getTime()
      return Number.isFinite(end) && end >= start
    })
  }

  /** Which readings the Readings view lists, in a sentence. */
  const readingsNote = computed(() => {
    if (startDay.value == null) {
      return tx('Every reading typed in by hand for this batch. Add a conditioning start date to list only those since.')
    }
    const since = formatDate(startDay.value, { empty: '' })
    return since
      ? tx('Readings typed in since conditioning started on {0}. The fermentation\'s readings are on the Fermentation page.', [since])
      : tx('Readings typed in since conditioning started. The fermentation\'s readings are on the Fermentation page.')
  })

  // --- Finish ----------------------------------------------------------------

  /** Days to the recorded ready-to-drink date, while that is still ahead. */
  const daysUntilReady = computed(() => daysUntil(o.batch()?.ready_to_drink_date, new Date(now.value)))
  const readyOn = computed(() => {
    const day = o.batch()?.ready_to_drink_date
    return day ? formatDate(String(day).slice(0, 10), { empty: '' }) : ''
  })

  // --- loading ---------------------------------------------------------------

  /**
   * Ask for the estimate again. A batch without a target of its own is
   * estimated against what the carbonation guide suggests for its style.
   */
  const refreshEstimate = async () => {
    const batch = o.batch()
    now.value = Date.now()
    const target = suggestedTarget(batch)
    await fetchEstimate(target.source === 'batch' ? null : target.volumes)
  }

  return {
    estimate,
    now,
    current,
    hasRecord,
    canAct,
    method,
    hasPressure,
    startDay,
    since,
    titleDetails,
    format,
    pressureFirst,
    latest,
    storageReading,
    plan,
    nothingToChart,
    marks,
    decorate,
    curveKey,
    minSpan: CONDITIONING_MIN_SPAN,
    notesSince,
    readingsNote,
    daysUntilReady,
    readyOn,
    refreshEstimate,
    loadCurrentUser,
  }
}
