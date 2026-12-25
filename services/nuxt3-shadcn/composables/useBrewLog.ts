/**
 * The Brew Log on the brewing phase (#548): the batch's own timeline notes.
 *
 * The card used to seed itself with three made-up rows ("Mash started at
 * 65°C", "pH reading: 5.36", "Temperature holding steady") on every batch,
 * kept whatever was typed in memory only, and opened two dialogs that did not
 * exist. The batch already has a notes store with an API: the timeline notes
 * (`/batches/{id}/annotations`, 0076), the same ones the fermentation
 * tracker's Notes view and chart show -- the brewer's own, and the ones
 * HoppyBrew writes itself (each status change, the pitch, plan steps). So the
 * log is those notes, an entry is one of those notes, and nothing is shown
 * that the server did not return.
 */
import { ref, watch } from 'vue'
import { errorMessage } from '@/lib/errors'
import {
  useBatchAnnotationsApi,
  type AnnotationPayload,
  type BatchAnnotation,
} from '@/composables/batchAnnotations'
import { tx } from '@/lib/translate'

/** The API's limit on a note's title. */
export const NOTE_TITLE_MAX = 120

/**
 * A quick note as a timeline note, at `now`: its first line is the title (cut
 * to the API's 120 characters), and the whole text is the body whenever the
 * title is not all of it. Null for blank text.
 */
export function quickNotePayload(text: string, now: number = Date.now()): AnnotationPayload | null {
  const typed = text.trim()
  if (!typed) return null
  const firstLine = typed.split(/\r?\n/, 1)[0].trim()
  const title =
    firstLine.length > NOTE_TITLE_MAX ? `${firstLine.slice(0, NOTE_TITLE_MAX - 1).trimEnd()}…` : firstLine
  return {
    title,
    body: title === typed ? null : typed,
    kind: 'observation',
    starts_at: new Date(now).toISOString(),
    ends_at: null,
    device_id: null,
  }
}

export interface BrewLogDialogState {
  open: boolean
  note: BatchAnnotation | null
  busy: boolean
  error: string | null
}

export function useBrewLog(batchId: () => number | string | null | undefined) {
  const api = useBatchAnnotationsApi(() => batchId() ?? '')

  const notes = ref<BatchAnnotation[]>([])
  const loading = ref(false)
  const loadError = ref<string | null>(null)

  const dialog = ref<BrewLogDialogState>({ open: false, note: null, busy: false, error: null })

  const quickNote = ref('')
  const quickNoteBusy = ref(false)
  const quickNoteError = ref<string | null>(null)

  // A reply for a batch the page has since left is dropped.
  let requested: unknown = null
  const load = async () => {
    const id = batchId()
    if (id == null || id === '') return
    requested = id
    loading.value = true
    loadError.value = null
    try {
      const list = await api.list()
      if (requested !== id) return
      notes.value = list
    } catch (err) {
      if (requested !== id) return
      notes.value = []
      loadError.value = errorMessage(err, tx('Failed to fetch notes'))
    } finally {
      if (requested === id) loading.value = false
    }
  }

  watch(batchId, (id, previous) => {
    if (id === previous) return
    notes.value = []
    quickNote.value = ''
    dialog.value.open = false
    load()
  })

  const openAdd = () => {
    dialog.value = { open: true, note: null, busy: false, error: null }
  }

  const openEdit = (note: BatchAnnotation) => {
    dialog.value = { open: true, note, busy: false, error: null }
  }

  const save = async (payload: AnnotationPayload) => {
    const state = dialog.value
    state.busy = true
    state.error = null
    try {
      if (state.note) await api.update(state.note.id, payload)
      else await api.create(payload)
      state.open = false
      await load()
    } catch (err) {
      state.error = errorMessage(err, tx('The note was not saved'))
    } finally {
      state.busy = false
    }
  }

  /** Delete a note, after the browser's confirm (as the Notes view does). */
  const remove = async (note: BatchAnnotation) => {
    if (!confirm(tx('Delete the note "{0}"?', [note.title]))) return
    try {
      await api.remove(note.id)
      if (dialog.value.note?.id === note.id) dialog.value.open = false
      await load()
    } catch (err) {
      const message = errorMessage(err, tx('The note was not deleted'))
      if (dialog.value.open) dialog.value.error = message
      else loadError.value = message
    }
  }

  /** Save the quick-note box as a note, now. The text stays if it fails. */
  const saveQuickNote = async () => {
    const payload = quickNotePayload(quickNote.value)
    if (!payload || quickNoteBusy.value) return
    quickNoteBusy.value = true
    quickNoteError.value = null
    try {
      await api.create(payload)
      quickNote.value = ''
      await load()
    } catch (err) {
      quickNoteError.value = errorMessage(err, tx('The note was not saved'))
    } finally {
      quickNoteBusy.value = false
    }
  }

  return {
    notes,
    loading,
    loadError,
    load,
    dialog,
    openAdd,
    openEdit,
    save,
    remove,
    quickNote,
    quickNoteBusy,
    quickNoteError,
    saveQuickNote,
  }
}
