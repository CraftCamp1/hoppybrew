/**
 * Reading a journal photo with the AI chat's provider (docs/tasting-journal.md).
 *
 * Only ever from a tap, and only after the person agreed that their photos may
 * go to that provider; the server holds both to it. What was read is kept while
 * the app is open, so looking twice does not cost twice. Nothing is saved here:
 * the page shows it next to the entry, and the person chooses.
 */
import { computed, effectScope, reactive, toRefs, watch } from 'vue'
import { readAiEvents } from '@/composables/aiStream'
import { useAiChat } from '@/composables/useAiChat'
import { ApiError, sendApiRequest } from '@/composables/useApi'
import { useJournal } from '@/composables/useJournal'
import { errorMessage } from '@/lib/errors'
import { readReading, type PhotoReading } from '@/lib/journal/reading'
import { tx } from '@/lib/translate'

type ReadEvent =
  | { type: 'start' }
  | { type: 'done'; reading: unknown }
  | { type: 'error'; code: string; message: string }

/** Why a photo was not read. `code` is the provider's trouble, or `consent`, `request` or `connection`. */
export class ReadingFailed extends Error {
  constructor(readonly code: string, message: string) {
    super(message)
  }

  /** It is about this photo: another one may work. */
  get onlyThisOne() {
    return ['bad_answer', 'refused', 'empty', 'cut_off', 'too_large'].includes(this.code)
  }
}

const LOST = tx('The connection was lost before the photo was read. Try again.')

const state = reactive({
  /** By photo. */
  readings: {} as Record<string, PhotoReading>,
  /** Which drinks of a reading became entries, by photo: nobody adds them twice by accident. */
  added: {} as Record<string, number[]>,
  /** The photo that is being read. */
  busy: null as string | null,
})
let abort: AbortController | null = null
let watching: ReturnType<typeof effectScope> | null = null

export function useJournalReading() {
  const { buildUrl } = useApiConfig()
  const { enabled, status, loadStatus } = useAiChat()
  const { owner, lastEnd } = useJournal()

  if (!watching) {
    watching = effectScope(true)
    watching.run(() => {
      watch(owner, () => {
        abort?.abort()
        state.readings = {}
        state.added = {}
      })
      // Opened without a connection, the app could not ask if there is an AI.
      watch(lastEnd, (end) => {
        if (end === 'done') loadStatus()
      })
    })
  }

  /** The person's yes, for the provider that `to` says. Throws the reason when it is refused. */
  async function agree() {
    try {
      await sendApiRequest(buildUrl('/ai/photo-consent'), {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ provider: status.value.provider }),
      })
    } finally {
      await loadStatus(true)
    }
  }

  async function withdraw() {
    await sendApiRequest(buildUrl('/ai/photo-consent'), { method: 'DELETE' })
    await loadStatus(true)
  }

  /**
   * Read one uploaded photo. Null when it was stopped; throws `ReadingFailed`.
   * One that was read before is not sent again.
   */
  async function read(photoId: string): Promise<PhotoReading | null> {
    const before = state.readings[photoId]
    if (before) return before
    if (state.busy) return null
    const control = new AbortController()
    abort = control
    state.busy = photoId
    const mine = owner.value
    try {
      const response = await sendApiRequest(
        buildUrl(`/journal/photos/${photoId}/read`) + (mine === null ? '' : `?for_user=${mine}`),
        { method: 'POST', signal: control.signal }
      )
      if (!response.body) throw new ReadingFailed('connection', LOST)
      for await (const event of readAiEvents<ReadEvent>(response.body)) {
        if (event.type === 'error') throw new ReadingFailed(event.code, event.message)
        if (event.type === 'done') {
          if (owner.value !== mine) return null
          return (state.readings[photoId] = readReading(event.reading))
        }
      }
      throw new ReadingFailed('connection', LOST)
    } catch (error) {
      if (control.signal.aborted) return null
      if (error instanceof ReadingFailed) throw error
      if (error instanceof ApiError) throw new ReadingFailed(error.status === 428 ? 'consent' : 'request', error.message)
      throw new ReadingFailed('connection', errorMessage(error, LOST))
    } finally {
      if (abort === control) {
        abort = null
        state.busy = null
      }
      // How many are left today, and who receives the next one.
      loadStatus(true)
    }
  }

  /** Hanging up stops it on the server too. */
  function stop() {
    abort?.abort()
  }

  return {
    ...toRefs(state),
    /** There is an AI to read with. */
    enabled,
    connected: computed(() => lastEnd.value === 'done'),
    agreed: computed(() => status.value.photos_agreed === true),
    /** Who receives the photos, in words. */
    to: computed(() => status.value.provider ?? 'the AI provider'),
    dailyLimit: computed(() => status.value.daily_limit ?? 0),
    left: computed(() => Math.max(0, (status.value.daily_limit ?? 0) - (status.value.used_today ?? 0))),
    agree,
    withdraw,
    read,
    stop,
  }
}
