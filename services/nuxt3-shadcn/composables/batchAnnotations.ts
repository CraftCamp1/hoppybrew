/**
 * Notes on the fermentation timeline (`/batches/{id}/annotations`, 0076).
 *
 * Batch 34 (7 Dec 2026): pitched at 18:45, a heat belt on FermZilla A at
 * 19:45, A's temperature jumping around 18:16 -- the chart showed the curves
 * and nothing that explained them. A note is a moment or a window, about one
 * fermenter or the whole batch, written by the brewer or by HoppyBrew itself
 * (pitch, plan steps, hidden readings, status changes).
 *
 * On the chart (`annotationOverlay` + `withAnnotations`):
 *
 * - **a marker on the time axis** per note, in its fermenter's colour (the same
 *   `sourceColors` slot as its curves) or neutral slate for a whole-batch note;
 *   hovering shows the title and text, clicking opens it;
 * - **a dotted vertical line** through the curves at a moment, so "A jumped
 *   here" lines up with the jump;
 * - **a light band** in the fermenter's colour for a window.
 *
 * Kept apart from `buildFermentationChartOptions` on purpose: it only adds to
 * the options that function returns (mark lines and areas, one hidden axis,
 * one series, the tooltip and the click and hover handlers), so either can
 * change without the other. Pure functions, tested without mounting the
 * tracker.
 */
import { sourceColors, type ReadingSource } from '@/composables/useFermentationSeries'
import { DARK_SURFACE } from '@/composables/chartSurface'
import { bandsToMarkArea, linesToMarkLine, type ChartBand, type ChartLine } from '@/lib/chartParts'
import type { ChartApi, ChartClickEvent, ChartItem } from '@/lib/echarts'
import { refusedAs, requestApiJson, sendApiRequest } from '@/composables/useApi'

export type AnnotationKind = 'setup' | 'action' | 'observation' | 'problem' | 'auto'
export type UserAnnotationKind = Exclude<AnnotationKind, 'auto'>

export interface BatchAnnotation {
  id: number
  batch_id: number
  starts_at: string
  ends_at: string | null
  device_id: number | null
  device_name?: string | null
  kind: AnnotationKind
  title: string
  body: string | null
  source: 'user' | 'system'
  system_key: string | null
  created_at?: string
  updated_at?: string
}

export const ANNOTATION_KINDS: { key: AnnotationKind; label: string }[] = [
  { key: 'setup', label: 'Setup' },
  { key: 'action', label: 'Action' },
  { key: 'observation', label: 'Observation' },
  { key: 'problem', label: 'Problem' },
  { key: 'auto', label: 'HoppyBrew' },
]

export const USER_ANNOTATION_KINDS = ANNOTATION_KINDS.filter(
  (k) => k.key !== 'auto'
) as { key: UserAnnotationKind; label: string }[]

export const kindLabel = (kind: AnnotationKind) =>
  ANNOTATION_KINDS.find((k) => k.key === kind)?.label ?? kind

/** Whole-batch notes: slate, readable on both surfaces, never a fermenter's hue. */
export const NEUTRAL_NOTE_COLOR = { light: '#475569', dark: '#cbd5e1' } as const

const ms = (iso: string | null | undefined): number | null => {
  if (!iso) return null
  const t = new Date(iso).getTime()
  return Number.isNaN(t) ? null : t
}

/**
 * A note's colour: its fermenter's, over the same source list the chart's
 * colours come from, so A's notes are A's orange. Neutral for a whole-batch
 * note and for a fermenter with no readings on the chart (no colour to match).
 */
export function annotationColor(
  note: Pick<BatchAnnotation, 'device_id'>,
  sources: ReadingSource[],
  dark = false
): string {
  const neutral = dark ? NEUTRAL_NOTE_COLOR.dark : NEUTRAL_NOTE_COLOR.light
  if (note.device_id == null) return neutral
  return sourceColors(sources, dark).get(`device-${note.device_id}`) ?? neutral
}

/** `#rrggbb` to `rgba(r, g, b, alpha)`, for a window's light band. */
export function tint(hex: string, alpha: number): string {
  const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex)
  if (!m) return `rgba(100, 116, 139, ${alpha})`
  return `rgba(${parseInt(m[1], 16)}, ${parseInt(m[2], 16)}, ${parseInt(m[3], 16)}, ${alpha})`
}

const escapeHtml = (text: string) =>
  text.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!)

export interface AnnotationOverlayOptions {
  dark?: boolean
  /** Source keys switched off on the chart: their fermenter's notes go too. */
  hiddenSources?: string[]
}

export interface AnnotationOverlay {
  plotLines: ChartLine[]
  plotBands: ChartBand[]
  /** One point per note, for the marker series (an ECharts data item). */
  markers: Record<string, any>[]
  /** Every drawn note, for "notes here" in the shared tooltip. */
  spans: { start: number; end: number | null; title: string; color: string }[]
}

/** A moment note this close to the hovered time is named in the shared tooltip. */
export const NOTE_NEAR_MS = 30 * 60 * 1000

/** The notes at `x`: a window that holds it, or a moment within `NOTE_NEAR_MS`. */
export function notesAt(overlay: Pick<AnnotationOverlay, 'spans'>, x: number) {
  return overlay.spans.filter((n) =>
    n.end != null ? x >= n.start && x <= n.end : Math.abs(x - n.start) <= NOTE_NEAR_MS
  )
}

/** What the notes add to the chart. Pure; see `withAnnotations` for the merge. */
export function annotationOverlay(
  notes: BatchAnnotation[],
  sources: ReadingSource[],
  options: AnnotationOverlayOptions = {}
): AnnotationOverlay {
  const dark = !!options.dark
  const hidden = new Set(options.hiddenSources ?? [])
  const overlay: AnnotationOverlay = { plotLines: [], plotBands: [], markers: [], spans: [] }
  for (const note of notes) {
    if (note.device_id != null && hidden.has(`device-${note.device_id}`)) continue
    const start = ms(note.starts_at)
    if (start == null) continue
    const end = ms(note.ends_at)
    const color = annotationColor(note, sources, dark)
    overlay.spans.push({ start, end: end != null && end > start ? end : null, title: note.title, color })
    if (end != null && end > start) {
      overlay.plotBands.push({
        id: `note-${note.id}`,
        from: start,
        to: end,
        color: tint(color, dark ? 0.16 : 0.1),
        borderColor: tint(color, 0.45),
      })
    } else {
      // Under the readings (the marks series is drawn first), so the line
      // never takes the pointer from the note's own marker at its foot.
      overlay.plotLines.push({
        id: `note-${note.id}`,
        value: start,
        color,
        width: 1,
        dash: 'dot',
      })
    }
    overlay.markers.push({
      value: [start, 0],
      x: start,
      y: 0,
      noteId: note.id,
      color,
      // The ring around a marker is the card's colour (#695).
      itemStyle: { color, borderColor: dark ? DARK_SURFACE.popover : '#ffffff', borderWidth: 1 },
      title: note.title,
      body: note.body ?? '',
      kind: note.kind,
      device: note.device_name ?? null,
      ends: end,
    })
  }
  return overlay
}

/** The id of the notes' marker series. */
export const NOTES_SERIES_ID = 'notes'

/** The hidden axis the markers sit on: a strip along the bottom of the plot. */
const NOTES_AXIS = {
  type: 'value',
  id: 'notes-axis',
  show: false,
  min: 0,
  max: 1,
}

export interface ChartClick {
  /** The clicked time (ms). */
  time: number
  /** The fermenter of the series under the pointer, if it is a device's. */
  deviceId: number | null
  /** Where in the chart's box the click was (px), to place "Add note here". */
  chartX: number
  chartY: number
}

/** `gravity:device-2` -> 2; a manual, target or notes series -> null. */
export function deviceIdOfSeries(seriesId: unknown): number | null {
  const m = /:device-(\d+)$/.exec(String(seriesId ?? ''))
  return m ? Number(m[1]) : null
}

/** A note's own tooltip, from its marker (the series' data item). */
export function noteTooltipHtml(marker: Record<string, any>): string {
  const o = marker ?? {}
  const x = Number(Array.isArray(o.value) ? o.value[0] : o.x)
  const when = (t: number) =>
    new Date(t).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
  const time = o.ends ? `${when(x)} – ${when(o.ends)}` : when(x)
  const meta = [kindLabel(o.kind), o.device].filter(Boolean).join(' · ')
  const body = o.body ? `<br/>${escapeHtml(String(o.body)).replace(/\n/g, '<br/>')}` : ''
  return (
    `<span style="font-size:10px">${escapeHtml(time)} · ${escapeHtml(meta)}</span><br/>` +
    `<b>${escapeHtml(String(o.title ?? ''))}</b>${body}`
  )
}

/** A mark (area or line) fragment with its data appended. */
const withMarks = (mark: Record<string, any> | undefined, extra: Record<string, any>) =>
  extra.data.length ? { ...extra, ...(mark ?? {}), data: [...(mark?.data ?? []), ...extra.data] } : mark

/**
 * The chart options with the notes merged in. `onChartClick` gets a click on
 * the plot's background (a click on a reading still opens the reading);
 * `onNoteClick` a click on a note's marker.
 */
export function withAnnotations(
  options: Record<string, any>,
  overlay: AnnotationOverlay,
  handlers: {
    onChartClick?: (click: ChartClick) => void
    onNoteClick?: (noteId: number) => void
  } = {}
): Record<string, any> {
  const yAxis = Array.isArray(options.yAxis) ? [...options.yAxis] : [options.yAxis ?? {}]
  const series: Record<string, any>[] = [...(options.series ?? [])]

  // The notes' lines and windows join the plan's on the marks series.
  const marksIndex = series.findIndex((s) => s?.id === 'marks')
  const marks = marksIndex >= 0 ? series[marksIndex] : null
  if (marks) {
    series[marksIndex] = {
      ...marks,
      markLine: withMarks(marks.markLine, linesToMarkLine(overlay.plotLines)),
      markArea: withMarks(marks.markArea, bandsToMarkArea(overlay.plotBands)),
    }
  }

  // A marker is a point, and a point outside the chart's data stretches the
  // time axis to it; lines and bands never do, so only markers are left out.
  const extent = seriesExtent(series)
  const markers = extent
    ? overlay.markers.filter((m) => m.x >= extent.min && m.x <= extent.max)
    : overlay.markers
  if (markers.length) {
    yAxis.push({ ...NOTES_AXIS })
    const notes = {
      type: 'scatter',
      id: NOTES_SERIES_ID,
      name: 'Notes',
      // By id, not index: an axis is only there with data.
      yAxisId: NOTES_AXIS.id,
      data: markers,
      symbol: 'triangle',
      symbolSize: 12,
      // On the plot's bottom edge, half of each marker below it.
      clip: false,
      z: 6,
      cursor: handlers.onNoteClick ? 'pointer' : 'default',
    }
    // Before the marks series, after the readings.
    if (marksIndex >= 0) series.splice(marksIndex, 0, notes)
    else series.push(notes)
  }

  // Which note marker the pointer is on: its own tooltip, not the readings'.
  let hoveredNote: Record<string, any> | null = null
  const base = (options.handlers ?? {}) as Record<string, any>
  const onChartClick = handlers.onChartClick
  const onNoteClick = handlers.onNoteClick
  const merged = {
    ...base,
    click(event: ChartClickEvent, chart: ChartApi) {
      const item = event?.item
      if (item?.seriesId === NOTES_SERIES_ID) {
        const id = (item.data as { noteId?: unknown } | null)?.noteId
        if (typeof id === 'number') onNoteClick?.(id)
        return true
      }
      if (base.click?.(event, chart)) return true
      if (!onChartClick || !Number.isFinite(event?.time)) return false
      onChartClick({
        time: Math.round(event.time),
        deviceId: deviceIdOfSeries(event.nearestSeriesId),
        chartX: Number(event.chartX) || 0,
        chartY: Number(event.chartY) || 0,
      })
      return true
    },
    hover(item: (ChartItem & { x: number; y: number }) | null, chart: ChartApi) {
      const next = item?.seriesId === NOTES_SERIES_ID ? (item.data as Record<string, any>) : null
      if (next !== hoveredNote) {
        hoveredNote = next
        // The tooltip only redraws when the hovered time changes: hide it
        // and show it again where the pointer is, with the note's own text.
        chart.dispatchAction({ type: 'hideTip' })
        if (item) chart.dispatchAction({ type: 'showTip', x: item.x, y: item.y })
      }
      base.hover?.(item, chart)
    },
  }

  // The chart's tooltip, with the notes: a note's own when its marker is
  // hovered, and the titles of notes at the hovered time under the readings
  // otherwise.
  const baseTooltip = options.tooltip ?? {}
  const baseFormatter = baseTooltip.formatter
  const tooltip = overlay.spans.length
    ? {
        ...baseTooltip,
        formatter(params: any) {
          if (hoveredNote) return noteTooltipHtml(hoveredNote)
          const baseHtml = baseFormatter ? baseFormatter(params) : ''
          if (!baseHtml) return baseHtml
          const first = Array.isArray(params) ? params[0] : params
          const here = notesAt(overlay, Number(first?.axisValue))
          if (!here.length) return baseHtml
          const lines = here.map(
            (n) =>
              `<span style="color:${escapeHtml(n.color)}">▲</span> <b>${escapeHtml(n.title)}</b>`
          )
          return `${baseHtml}<br/>${lines.join('<br/>')}`
        },
      }
    : options.tooltip

  return {
    ...options,
    tooltip,
    yAxis,
    series,
    handlers: merged,
  }
}

/**
 * How far a marker may sit before the first point on the chart and still be
 * drawn: the pitch note lands minutes before the first iSpindel reading, and
 * a few hours of axis for it is worth having; brew day's notes are not.
 */
export const MARKER_LEAD_MS = 6 * 3600 * 1000

/**
 * The time span the chart's own series cover (readings, and the plan's target
 * when it is shown), up to now at least: a note typed in a minute after the
 * last reading is still drawn. Null with no data, and then nothing is left out.
 */
export function seriesExtent(series: Record<string, any>[], now = Date.now()): { min: number; max: number } | null {
  let min = Infinity
  let max = -Infinity
  for (const s of series) {
    for (const point of Array.isArray(s?.data) ? s.data : []) {
      const x = Array.isArray(point)
        ? Number(point[0])
        : Array.isArray(point?.value)
          ? Number(point.value[0])
          : Number(point?.x)
      if (!Number.isFinite(x)) continue
      if (x < min) min = x
      if (x > max) max = x
    }
  }
  return Number.isFinite(min) ? { min: min - MARKER_LEAD_MS, max: Math.max(max, now) } : null
}

// ---------------------------------------------------------------------------
// The notes list: filters
// ---------------------------------------------------------------------------

export interface AnnotationFilter {
  /** 'all', 'batch' (whole-batch notes) or `device-<id>`. */
  fermenter: string
  /** 'all' or a kind. */
  kind: 'all' | AnnotationKind
}

export function filterAnnotations(notes: BatchAnnotation[], filter: AnnotationFilter): BatchAnnotation[] {
  return notes.filter((note) => {
    if (filter.kind !== 'all' && note.kind !== filter.kind) return false
    if (filter.fermenter === 'all') return true
    if (filter.fermenter === 'batch') return note.device_id == null
    return `device-${note.device_id}` === filter.fermenter
  })
}

// ---------------------------------------------------------------------------
// datetime-local <-> ISO, in the browser's own time zone
// ---------------------------------------------------------------------------

const pad = (n: number) => String(n).padStart(2, '0')

/** ms -> `YYYY-MM-DDTHH:mm` in local time, for an `<input type="datetime-local">`. */
export function toLocalInput(time: number | string | null | undefined): string {
  if (time == null || time === '') return ''
  const d = new Date(time)
  if (Number.isNaN(d.getTime())) return ''
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/** A datetime-local value (local time) -> ISO 8601 UTC, or null when empty. */
export function fromLocalInput(value: string): string | null {
  if (!value) return null
  const d = new Date(value)
  return Number.isNaN(d.getTime()) ? null : d.toISOString()
}

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

/** What a new note starts from: the clicked time and fermenter, or a hidden window's. */
export interface AnnotationDraft {
  startsAt: number | string
  endsAt?: number | string | null
  deviceId?: number | null
}

export interface AnnotationPayload {
  starts_at?: string
  ends_at?: string | null
  device_id?: number | null
  kind?: UserAnnotationKind
  title?: string
  body?: string | null
}

/**
 * CRUD for one batch's notes, through `sendApiRequest` (#550): a refused
 * request is an `ApiError` carrying the server's sentence (a 422's field
 * errors included), as every other domain composable's is. It used raw
 * `fetch` and read `detail` itself.
 */
export function useBatchAnnotationsApi(batchId: () => number | string) {
  const { buildUrl } = useApiConfig()
  const base = () => `/batches/${batchId()}/annotations`
  const send = async (path: string, method: string, body?: unknown) => {
    const response = await sendApiRequest(buildUrl(path), {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
    return response.status === 204 ? null : response.json()
  }
  return {
    list: async (): Promise<BatchAnnotation[]> => {
      const body = await requestApiJson(buildUrl(base())).catch(refusedAs('Failed to fetch notes'))
      return Array.isArray(body) ? body : []
    },
    create: (payload: AnnotationPayload): Promise<BatchAnnotation> => send(base(), 'POST', payload),
    update: (id: number, payload: AnnotationPayload): Promise<BatchAnnotation> =>
      send(`${base()}/${id}`, 'PUT', payload),
    remove: (id: number) => send(`${base()}/${id}`, 'DELETE'),
    /** Hide readings and leave the brewer's note on them, in one request. */
    hideWithNote: (selection: Record<string, unknown>, note: { title: string; body?: string | null; kind?: UserAnnotationKind }) =>
      send(`/batches/${batchId()}/fermentation/readings/exclude`, 'POST', {
        ...selection,
        excluded: true,
        note_title: note.title,
        note_body: note.body ?? null,
        note_kind: note.kind,
      }),
  }
}
