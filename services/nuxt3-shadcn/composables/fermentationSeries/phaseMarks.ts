/**
 * Where the beer left the fermenter, drawn on the trend chart: a shaded band
 * from the day conditioning started, labelled, so the fermentation part of
 * the curve and the keg part read apart on one chart. With a packaging date,
 * a line where it was packaged as well.
 *
 * Scenery only, like the plan's bands (`lib/chartParts`): merged onto the
 * chart's marks series beside the notes' bands and lines, and drawn whether
 * or not the notes are switched on, because it is a fact about the batch and
 * not a note. A band never stretches the time axis.
 */
import type { ChartBand, ChartLine } from '@/lib/chartParts'
import { tint } from '@/composables/batchAnnotations'

export interface PhaseMarks {
  plotBands: ChartBand[]
  plotLines: ChartLine[]
}

export const NO_PHASE_MARKS: PhaseMarks = { plotBands: [], plotLines: [] }

/** The colour of the conditioning band and its label (sky blue: cold). */
const CONDITIONING_COLOUR = '#0ea5e9'
const LABEL_COLOUR = { light: '#0369a1', dark: '#7dd3fc' }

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

export interface PhaseMarkInput {
  /** `batches.conditioning_start_date`. */
  conditioningStart?: string | null
  /** `batches.packaging_date`. */
  packagedOn?: string | null
}

/**
 * The band from conditioning's start to now, and the packaging line. Nothing
 * for a batch with no conditioning date, or one still in the future (a
 * correction in progress, not a phase that has begun).
 */
export function conditioningMarks(
  input: PhaseMarkInput,
  options: { dark?: boolean; now?: number } = {}
): PhaseMarks {
  const now = options.now ?? Date.now()
  const dark = !!options.dark
  const start = phaseDateMs(input.conditioningStart)
  if (start == null || start > now) return { plotBands: [], plotLines: [] }
  const labelColour = dark ? LABEL_COLOUR.dark : LABEL_COLOUR.light
  const marks: PhaseMarks = {
    plotBands: [
      {
        id: 'phase-conditioning',
        from: start,
        to: now,
        color: tint(CONDITIONING_COLOUR, dark ? 0.14 : 0.08),
        borderColor: tint(CONDITIONING_COLOUR, 0.45),
        label: { text: 'Conditioning', color: labelColour, fontSize: 11 },
      },
    ],
    plotLines: [],
  }
  const packaged = phaseDateMs(input.packagedOn)
  if (packaged != null && packaged >= start && packaged <= now) {
    marks.plotLines.push({
      id: 'phase-packaged',
      value: packaged,
      color: labelColour,
      width: 1,
      dash: 'dash',
      label: { text: 'Packaged', color: labelColour, fontSize: 11 },
    })
  }
  return marks
}
