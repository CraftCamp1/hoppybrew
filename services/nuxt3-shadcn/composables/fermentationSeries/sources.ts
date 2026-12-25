/**
 * Fermentation readings, split by where they came from (part of
 * `composables/useFermentationSeries`, which re-exports the public names).
 *
 * The chart-data endpoint answers with parallel arrays; these turn them into
 * one time-sorted list per fermenter (`device-<id>`) plus "Manual" for
 * readings typed in by hand, and pick each source's latest values for the
 * stat cards.
 */
import { num } from './shared'
import { tx } from '@/lib/translate'

export interface ChartData {
  timestamps: string[]
  gravity: (number | null)[]
  temperature: (number | null)[]
  ph: (number | null)[]
  /** Null where the gravity is (no OG, or a reading sent lying flat). */
  abv: (number | null)[]
  attenuation: (number | null)[]
  device_id?: (number | null)[]
  reading_id?: number[]
  /** Readings sent lying flat: temperature charted, gravity left out. */
  flat_reading_id?: number[]
  /** Hand-read spunding gauge pressure, bar (0074). */
  pressure_bar?: (number | null)[]
  devices?: Record<string, string>
  /** Readings the brewer hid (0075); not in the arrays above. */
  excluded_reading_id?: number[]
}

export interface SeriesPoint {
  time: number
  gravity: number | null
  temperature: number | null
  ph: number | null
  pressure: number | null
  abv: number | null
  attenuation: number | null
  readingId: number | null
}

export interface ReadingSource {
  /** `device-<id>` or `manual`. */
  key: string
  deviceId: number | null
  name: string
  points: SeriesPoint[]
}

export interface SourceLatest {
  key: string
  name: string
  gravity: number | null
  temperature: number | null
  ph: number | null
  abv: number | null
  attenuation: number | null
  /** When the latest gravity or temperature was taken (ms), for the card. */
  time: number | null
}

export const MANUAL_SOURCE_NAME = tx('Manual')

/**
 * Split the parallel chart-data arrays into one time-sorted list per source.
 * Devices come in order of id; "Manual" goes last.
 */
export function groupBySource(data: ChartData | null | undefined): ReadingSource[] {
  if (!data || !Array.isArray(data.timestamps)) return []
  const bySource = new Map<string, ReadingSource>()
  data.timestamps.forEach((stamp, i) => {
    const time = new Date(stamp).getTime()
    if (Number.isNaN(time)) return
    const deviceId = num(data.device_id?.[i] ?? null)
    const key = deviceId == null ? 'manual' : `device-${deviceId}`
    let source = bySource.get(key)
    if (!source) {
      source = {
        key,
        deviceId,
        name:
          deviceId == null
            ? MANUAL_SOURCE_NAME
            : data.devices?.[String(deviceId)] || tx('Device {0}', [deviceId]),
        points: [],
      }
      bySource.set(key, source)
    }
    source.points.push({
      time,
      gravity: num(data.gravity?.[i]),
      temperature: num(data.temperature?.[i]),
      ph: num(data.ph?.[i]),
      pressure: num(data.pressure_bar?.[i]),
      abv: num(data.abv?.[i]),
      attenuation: num(data.attenuation?.[i]),
      readingId: num(data.reading_id?.[i] ?? null),
    })
  })
  const sources = [...bySource.values()]
  for (const source of sources) source.points.sort((a, b) => a.time - b.time)
  return sources.sort((a, b) => {
    if (a.deviceId == null) return 1
    if (b.deviceId == null) return -1
    return a.deviceId - b.deviceId
  })
}

/** The most recent non-empty value of `metric` in a time-sorted list. */
function lastValue(points: SeriesPoint[], metric: keyof SeriesPoint) {
  for (let i = points.length - 1; i >= 0; i--) {
    const value = points[i][metric]
    if (value != null) return { value: value as number, time: points[i].time }
  }
  return { value: null, time: null }
}

/**
 * Latest value of each metric per source. Per metric, because pH is a
 * hand-taken spot check: the newest iSpindel row has no pH, and that must not
 * blank out the pH measured yesterday.
 */
export function latestPerSource(sources: ReadingSource[]): SourceLatest[] {
  return sources.map((source) => {
    const gravity = lastValue(source.points, 'gravity')
    const temperature = lastValue(source.points, 'temperature')
    const times = [gravity.time, temperature.time].filter((t): t is number => t != null)
    return {
      key: source.key,
      name: source.name,
      gravity: gravity.value,
      temperature: temperature.value,
      ph: lastValue(source.points, 'ph').value,
      abv: lastValue(source.points, 'abv').value,
      attenuation: lastValue(source.points, 'attenuation').value,
      time: times.length ? Math.max(...times) : null,
    }
  })
}

/**
 * The batch's apparent attenuation so far, across its fermenters: the plain
 * mean of each fermenter's latest attenuation (owner, 12 Dec 2026: "one for
 * each fermenter as small number and then the sum"). The fermenters of one
 * batch hold the same wort in about the same volume, so a mean is the batch's
 * figure. Hand-taken ("Manual") readings count only when no device has one,
 * so a spot check doesn't count as a third fermenter.
 */
export function combinedAttenuation(sources: SourceLatest[]): number | null {
  const values = (list: SourceLatest[]) =>
    list.map((s) => s.attenuation).filter((v): v is number => v != null && Number.isFinite(v))
  const devices = values(sources.filter((s) => s.key !== 'manual'))
  const used = devices.length ? devices : values(sources.filter((s) => s.key === 'manual'))
  if (!used.length) return null
  return used.reduce((sum, v) => sum + v, 0) / used.length
}
