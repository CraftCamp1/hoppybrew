/**
 * Timeline notes (0076) in the fermentation tracker: the batch's notes, the
 * note dialog (add, edit, and "hide with a note"), deleting one, and the
 * "Add note here" box a click on the chart's background offers.
 *
 * Extracted from `FermentationTracker.vue` (#66) unchanged. The tracker passes
 * in how to redraw the chart and how to reload everything, since a note drawn
 * on the chart and readings hidden with a note both change what is drawn.
 */
import { computed, nextTick, ref, type ComputedRef, type Ref } from 'vue'
import {
  useBatchAnnotationsApi,
  type AnnotationDraft,
  type AnnotationPayload,
  type BatchAnnotation,
  type ChartClick,
} from '@/composables/batchAnnotations'
import type { ReadingSource } from '@/composables/useFermentationSeries'
import type { Device } from '@/composables/useDevices'
import { errorMessage } from '@/lib/errors'
import { tx, uiLocale } from '@/lib/translate'

export interface NoteDialogState {
  open: boolean
  note: BatchAnnotation | null
  draft: AnnotationDraft | null
  mode: 'note' | 'hide'
  /** For `hide`: the exclude request the note goes with. */
  selection: Record<string, unknown> | null
  busy: boolean
  error: string | null
}

export interface OpenNoteOptions {
  note?: BatchAnnotation
  draft?: AnnotationDraft
  mode?: 'note' | 'hide'
  selection?: Record<string, unknown>
}

/** Where "Add note here" was offered: the click, and the box's position. */
export type ChartClickBox = ChartClick & { left: number; top: number }

export interface FermentationNotesOptions {
  batchId: () => number | string
  feedingDevices: Ref<Pick<Device, 'id' | 'name'>[]>
  chartSources: ComputedRef<ReadingSource[]>
  chartEl: Ref<HTMLElement | null>
  /** The chart data is in (a fresh list of notes redraws the chart). */
  hasChartData: () => boolean
  renderCharts: () => void
  refreshData: () => Promise<void>
}

/** The "Add note here" box, kept inside the chart's width. */
export const chartClickBox = (click: ChartClick, chartWidth: number): ChartClickBox => ({
  ...click,
  // Keep the box inside the chart.
  left: Math.max(0, Math.min(click.chartX, Math.max(0, chartWidth - 280))),
  top: Math.max(0, click.chartY - 48),
})

export function useFermentationNotes(o: FermentationNotesOptions) {
  const notesApi = useBatchAnnotationsApi(o.batchId)
  const annotations = ref<BatchAnnotation[]>([])

  const fetchAnnotations = async ({ render = true } = {}) => {
    try {
      annotations.value = await notesApi.list()
    } catch (err) {
      // Notes explain the readings; without them the readings still show.
      console.error('Error fetching notes:', err)
      annotations.value = []
    }
    if (render && o.hasChartData()) {
      await nextTick()
      o.renderCharts()
    }
  }

  /** The fermenters a note can name: the devices feeding the batch, and any on the chart. */
  const noteDevices = computed(() => {
    const byId = new Map<number, string>()
    for (const d of o.feedingDevices.value) byId.set(Number(d.id), d.name)
    for (const s of o.chartSources.value) if (s.deviceId != null) byId.set(s.deviceId, s.name)
    return [...byId.entries()].sort(([a], [b]) => a - b).map(([id, name]) => ({ id, name }))
  })

  const noteDialog = ref<NoteDialogState>({
    open: false,
    note: null,
    draft: null,
    mode: 'note',
    selection: null,
    busy: false,
    error: null,
  })

  // A click on the chart's background offers "Add note here" at that time, for
  // the fermenter whose line was under the pointer (if any).
  const chartClick = ref<ChartClickBox | null>(null)

  const openNoteDialog = (options: OpenNoteOptions) => {
    chartClick.value = null
    noteDialog.value = {
      open: true,
      note: options.note ?? null,
      draft: options.draft ?? null,
      mode: options.mode ?? 'note',
      selection: options.selection ?? null,
      busy: false,
      error: null,
    }
  }

  const saveNote = async (payload: AnnotationPayload) => {
    const state = noteDialog.value
    state.busy = true
    state.error = null
    try {
      if (state.mode === 'hide' && state.selection) {
        await notesApi.hideWithNote(state.selection, {
          title: payload.title ?? '',
          body: payload.body,
          kind: payload.kind,
        })
        // Hidden readings change the chart and the table, not just the notes.
        state.open = false
        await o.refreshData()
        return
      }
      if (state.note) await notesApi.update(state.note.id, payload)
      else await notesApi.create(payload)
      state.open = false
      await fetchAnnotations()
    } catch (err) {
      state.error = errorMessage(err, tx('The note was not saved'))
    } finally {
      state.busy = false
    }
  }

  const deleteNote = async (note: BatchAnnotation) => {
    if (!confirm(tx('Delete the note "{0}"?', [note.title]))) return
    try {
      await notesApi.remove(note.id)
      if (noteDialog.value.note?.id === note.id) noteDialog.value.open = false
      await fetchAnnotations()
    } catch (err) {
      alert(tx('Error deleting note: {0}', [errorMessage(err, String(err))]))
    }
  }

  const onChartClick = (click: ChartClick) => {
    chartClick.value = chartClickBox(click, o.chartEl.value?.clientWidth ?? 0)
  }

  const chartClickLabel = computed(() => {
    const click = chartClick.value
    if (!click) return ''
    const when = new Date(click.time).toLocaleString(uiLocale(), {
      day: 'numeric',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
    })
    const device = noteDevices.value.find((d) => d.id === click.deviceId)
    return device ? `${when} · ${device.name}` : when
  })

  const addNoteFromChart = () => {
    const click = chartClick.value
    if (!click) return
    openNoteDialog({ draft: { startsAt: click.time, deviceId: click.deviceId } })
  }

  const openNoteById = (id: number) => {
    const note = annotations.value.find((n) => n.id === id)
    if (note) openNoteDialog({ note })
  }

  return {
    annotations,
    fetchAnnotations,
    noteDevices,
    noteDialog,
    openNoteDialog,
    saveNote,
    deleteNote,
    chartClick,
    onChartClick,
    chartClickLabel,
    addNoteFromChart,
    openNoteById,
  }
}
