/**
 * Plain helpers behind the fermentation tracker (`FermentationTracker.vue`):
 * the devices' "last reported" line, the chart's light/dark theme, the metric
 * toggles and their swatches, the per-fermenter reading counts, and the
 * reading form's empty state, edit state and request body.
 *
 * Moved out of the component (#66) unchanged; no state lives here, so each
 * piece can be tested on its own.
 */
import { toLocalInput } from '@/composables/batchAnnotations'
import {
  MANUAL_SOURCE_NAME,
  METRIC_COLORS,
  METRIC_COLORS_DARK,
  TARGET_COLORS,
  TARGET_COLORS_DARK,
  type ChartToggleKey,
} from '@/composables/useFermentationSeries'
import type { Device } from '@/composables/useDevices'
import { chartAxisColours, CHART_BACKGROUND, chartSliderTheme, chartTooltipTheme } from '@/composables/chartSurface'
import type { FermentationReading } from '@/composables/useFermentationReadings'
import { formatDateTime } from '@/lib/dates'
import { tx } from '@/lib/translate'

// ---------------------------------------------------------------------------
// Devices feeding the batch
// ---------------------------------------------------------------------------

/** The parts of a device the "last reported" line reads. */
export type DeviceReportFields = Pick<
  Device,
  'last_seen_at' | 'configuration' | 'quiet_after_seconds'
>

// The iSpindel reports over Wi-Fi; a Tilt is Bluetooth. Every device used to
// get the Bluetooth glyph, which was wrong for the only type that can report.
export const deviceIcon = (device: Pick<Device, 'device_type'> | null | undefined) =>
  device?.device_type === 'tilt' ? 'mdi:bluetooth' : 'mdi:wifi'

/**
 * How long we wait before calling a device late.
 *
 * The API's `quiet_after_seconds` (#563): three of the intervals the device
 * itself reports, at least 10 minutes, an hour when it has not said -- the
 * rule behind the dashboard's "device quiet" and the ntfy alert, so the three
 * never disagree. This used to read `configuration.update_interval`, which
 * nothing ever wrote, so every device was late after a fixed 45 minutes.
 */
export const DEFAULT_LATE_AFTER_S = 3600
export const lateAfterMs = (
  device: Pick<Device, 'quiet_after_seconds' | 'configuration'> | null | undefined
) => {
  const seconds = Number(device?.quiet_after_seconds)
  return (seconds > 0 ? seconds : DEFAULT_LATE_AFTER_S) * 1000
}

export const deviceIsLate = (device: DeviceReportFields, now = Date.now()) => {
  if (!device.last_seen_at) return true
  const seen = new Date(device.last_seen_at).getTime()
  if (Number.isNaN(seen)) return true
  return now - seen > lateAfterMs(device)
}

export const deviceStatusLabel = (device: DeviceReportFields, now = Date.now()) => {
  if (!device.last_seen_at) return tx('has not reported yet')
  const seen = new Date(device.last_seen_at)
  if (Number.isNaN(seen.getTime())) return tx('has not reported yet')
  const minutes = Math.round((now - seen.getTime()) / 60000)
  const when =
    minutes < 1
      ? tx('just now')
      : minutes < 60
        ? tx('{0} min ago', [minutes])
        : formatDateTime(seen)
  return deviceIsLate(device, now)
    ? tx('last reported {0} -- longer ago than expected', [when])
    : tx('last reported {0}', [when])
}

// ---------------------------------------------------------------------------
// The chart
// ---------------------------------------------------------------------------

/** The chart's colours, light and dark, as ECharts option fragments. */
export const chartTheme = (isDark: boolean) => {
  const { text, grid, line, legend, off } = chartAxisColours(isDark)
  return {
    chart: {
      // The card shows through, in both modes (#695: the dark plot was a
      // different grey from its card).
      backgroundColor: CHART_BACKGROUND,
      // The app's own font (lib/echarts.ts reads it off the chart's box).
      textStyle: { fontFamily: 'inherit' },
    },
    xAxis: {
      axisLabel: { color: text },
      nameTextStyle: { color: text },
      axisLine: { lineStyle: { color: line } },
      axisTick: { lineStyle: { color: line } },
    },
    yAxis: {
      axisLabel: { color: text },
      nameTextStyle: { color: text },
      splitLine: { lineStyle: { color: grid } },
    },
    legend: {
      textStyle: { color: legend },
      inactiveColor: off,
      pageTextStyle: { color: text },
      pageIconColor: legend,
      pageIconInactiveColor: line,
    },
    tooltip: chartTooltipTheme(isDark),
    slider: chartSliderTheme(isDark),
  }
}

export const METRIC_TOGGLES: { key: ChartToggleKey; label: string }[] = [
  { key: 'gravity', label: tx('Gravity') },
  { key: 'temperature', label: tx('Temperature') },
  { key: 'ph', label: 'pH' },
  { key: 'pressure', label: tx('Pressure') },
  { key: 'target', label: tx('Target') },
  // Timeline notes (0076): markers, lines and windows on the chart.
  { key: 'notes', label: tx('Notes') },
]

/**
 * The conditioning page's switches: what a keg or a bottle has. No gravity
 * and no pH (the fermentation page's), and the carbonation estimate. Bottles
 * have no pressure to read.
 */
export const conditioningMetricToggles = (
  pressure: boolean
): { key: ChartToggleKey; label: string }[] => [
  { key: 'temperature', label: tx('Temperature') },
  ...(pressure ? [{ key: 'pressure' as const, label: tx('Pressure') }] : []),
  { key: 'carbonation', label: tx('Carbonation') },
  { key: 'target', label: tx('Target') },
  { key: 'notes', label: tx('Notes') },
]

/** A toggle's swatch: the metric's colour with one fermenter, else neutral. */
export const swatchColor = (key: ChartToggleKey, multiSource: boolean, isDark = false) => {
  const metric = isDark ? METRIC_COLORS_DARK : METRIC_COLORS
  if (key === 'target') return (isDark ? TARGET_COLORS_DARK : TARGET_COLORS).temperature
  if (key === 'notes') return 'currentColor'
  // The estimate's own colour (`carbonationColour`).
  if (key === 'carbonation') return metric.ph
  return multiSource ? 'currentColor' : metric[key]
}

/** Dashes as on the chart: temperature short, the plan's target long. */
export const swatchDash = (key: ChartToggleKey) =>
  key === 'temperature' ? '3 2' : key === 'target' ? '6 3' : undefined

export const toggleIn = <T>(list: T[], item: T) =>
  list.includes(item) ? list.filter((x) => x !== item) : [...list, item]

// ---------------------------------------------------------------------------
// Readings
// ---------------------------------------------------------------------------

export const fixedOrDash = (value: number | null | undefined, digits: number) =>
  value == null ? '—' : value.toFixed(digits)

export const formatReadingTime = (date: string | number) => formatDateTime(date)

export const sourceNameOf = (key: string, deviceNames: Record<string, string>) => {
  if (key === 'manual') return MANUAL_SOURCE_NAME
  const id = key.slice('device-'.length)
  return deviceNames[id] || tx('Device {0}', [id])
}

export interface ReadingSummaryRow {
  key: string
  name: string
  count: number
  last: string
}

/** Per fermenter: how many readings, and when the newest arrived. */
export const readingSummaryRows = (
  readings: Pick<FermentationReading, 'device_id' | 'timestamp'>[],
  deviceNames: Record<string, string>
): ReadingSummaryRow[] => {
  const rows = new Map<string, ReadingSummaryRow>()
  for (const r of readings) {
    const key = r.device_id == null ? 'manual' : `device-${r.device_id}`
    const row = rows.get(key) ?? { key, name: sourceNameOf(key, deviceNames), count: 0, last: r.timestamp }
    row.count++
    if (new Date(r.timestamp).getTime() > new Date(row.last).getTime()) row.last = r.timestamp
    rows.set(key, row)
  }
  return [...rows.values()].sort((a, b) => {
    if (a.key === 'manual') return 1
    if (b.key === 'manual') return -1
    return Number(a.key.slice(7)) - Number(b.key.slice(7))
  })
}

// ---------------------------------------------------------------------------
// The reading form
// ---------------------------------------------------------------------------

export interface ReadingForm {
  timestamp: string
  gravity: string
  temperature: string
  ph: string
  pressure_bar: string
  notes: string
  device_id: string
  excluded: boolean
}

// The time box is an `<input type="datetime-local">`: it shows and returns
// local wall-clock time. It used to be pre-filled with
// `toISOString().slice(0, 16)`, which is the UTC clock -- so in Central Europe
// "now" read an hour early (two in summer), and saving sent that wrong hour
// back as if it were local. `toLocalInput` is the same helper the note dialog
// uses.
export const emptyReadingForm = (): ReadingForm => ({
  timestamp: toLocalInput(Date.now()),
  gravity: '',
  temperature: '',
  ph: '',
  // Spunding gauge, bar (0074).
  pressure_bar: '',
  notes: '',
  // Select value; '' until a fermenter is chosen.
  device_id: '',
  // Hidden from the chart (0075); only offered when editing.
  excluded: false,
})

/** The fields of a reading the edit form is filled in from. */
export type ReadingFormSource = Pick<
  FermentationReading,
  'timestamp' | 'gravity' | 'temperature' | 'ph' | 'pressure_bar' | 'notes' | 'device_id' | 'excluded'
>

/** A reading the dialog can open: the form's fields plus the id to save to. */
export type EditableReading = ReadingFormSource & Pick<FermentationReading, 'id'>

/** The form filled in from a reading, to edit it. */
export const readingFormFrom = (reading: ReadingFormSource): ReadingForm => ({
  timestamp: toLocalInput(reading.timestamp),
  gravity: reading.gravity?.toString() || '',
  temperature: reading.temperature?.toString() || '',
  ph: reading.ph?.toString() || '',
  pressure_bar: reading.pressure_bar != null ? String(reading.pressure_bar) : '',
  notes: reading.notes || '',
  device_id: reading.device_id != null ? String(reading.device_id) : '',
  excluded: !!reading.excluded,
})

/** The body sent to add (`editing` null) or change a reading. */
export const readingPayload = (
  form: ReadingForm,
  editing: Pick<FermentationReading, 'timestamp'> | null
) => {
  // An edit that leaves the time box alone keeps the reading's own instant.
  // The box only holds minutes, so re-reading it would silently drop a
  // device reading's seconds on every edit of a note or a pH.
  const timestamp =
    editing && form.timestamp === toLocalInput(editing.timestamp)
      ? new Date(editing.timestamp).toISOString()
      : new Date(form.timestamp).toISOString()
  const data: Record<string, unknown> = {
    timestamp,
    gravity: form.gravity
      ? parseFloat(form.gravity)
      : null,
    temperature: form.temperature
      ? parseFloat(form.temperature)
      : null,
    ph: form.ph ? parseFloat(form.ph) : null,
    pressure_bar:
      form.pressure_bar !== ''
        ? parseFloat(form.pressure_bar)
        : null,
    notes: form.notes || null,
  }
  if (!editing && form.device_id) {
    data.device_id = Number(form.device_id)
  }
  if (editing) data.excluded = !!form.excluded
  return data
}
