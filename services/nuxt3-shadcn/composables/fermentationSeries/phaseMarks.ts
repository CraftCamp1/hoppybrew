/**
 * Marks a page adds to the trend chart beside the plan's and the notes': the
 * conditioning page's "now" and "ready" lines
 * (`fermentationSeries/conditioning`).
 *
 * Scenery only, like the plan's bands (`lib/chartParts`): merged onto the
 * chart's marks series beside the notes' bands and lines, and drawn whether
 * or not the notes are switched on, because they are facts about the batch
 * and not notes. A band never stretches the time axis.
 */
import type { ChartBand, ChartLine } from '@/lib/chartParts'

export interface PhaseMarks {
  plotBands: ChartBand[]
  plotLines: ChartLine[]
}

export const NO_PHASE_MARKS: PhaseMarks = { plotBands: [], plotLines: [] }

/**
 * A date column (`2026-12-14`) as local midnight in ms, or a timestamp as
 * given; null for nothing or something unreadable.
 */
export function phaseDateMs(value: string | null | undefined): number | null {
  if (!value) return null
  const text = String(value)
  const t = /^\d{4}-\d{2}-\d{2}$/.test(text)
    ? new Date(`${text}T00:00:00`).getTime()
    : new Date(text).getTime()
  return Number.isFinite(t) ? t : null
}
