/**
 * Sends what waits on this phone to the server, one request after the other.
 *
 * Nothing is forgotten here before the server has said that it has it, and an
 * answer counts only when it names the entry: a login page, a hotel's Wi-Fi
 * page and a proxy's error page do not. Everything may be sent twice, because
 * the ids are made on the phone (`api/endpoints/journal.py`).
 */
import { ApiFailureError } from '@/lib/authFetch'
import { fieldsOf, readEntry, saysSomething, type ServerEntry } from './entries'
import { nextStep, settle, type EntryWork, type Step } from './queue'
import type { JournalStore } from './store'
import { tx } from '@/lib/translate'

/**
 * How it ended.
 *
 * - `done`: everything is there that can be;
 * - `offline`: no connection, or the server is busy; try again later;
 * - `signed-out`: the session has expired;
 * - `access-expired`: the sign-in in front of the server has;
 * - `other-account`: somebody else is signed in now.
 */
export type SyncEnd = 'done' | 'offline' | 'signed-out' | 'access-expired' | 'other-account'

export interface SyncOptions {
  owner: number
  store: JournalStore
  /** The app's `fetch`, and a path of the API as a URL. */
  fetch: typeof fetch
  buildUrl: (path: string) => string
  /** Give up on the request that is under way; the run ends with `offline`. */
  signal?: AbortSignal
  /** After each entry, and each photo of one. */
  onProgress?: () => unknown
}

/** Stops the run: the next request would fare the same. */
class Stop extends Error {
  constructor(readonly end: SyncEnd) {
    super(end)
  }
}
/** The server read it and says no. */
class Refused extends Error {
  constructor(message: string, readonly gone: boolean) {
    super(message)
  }
}
/** Something went wrong with this one on the server. The others go on. */
class Later extends Error {}

const PHOTO_TIMEOUT = 180_000
const TIMEOUT = 30_000

/**
 * Why the server said no, or null when it was not our server: a proxy says
 * "404" too while the app behind it restarts, and that is about no entry.
 */
async function refusalOf(response: Response): Promise<string | null> {
  try {
    const { detail } = await response.json()
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail) && detail[0]?.msg) {
      const where = detail[0].loc?.at(-1)
      return `${where ? `${String(where).replace(/_/g, ' ')}: ` : ''}${detail[0].msg}`
    }
  } catch {
    // Not our server's words.
  }
  // The one a proxy means as well: it will not let this photo through later either.
  return response.status === 413 ? tx('It is too large for the server.') : null
}

export async function syncJournal({ owner, store, fetch, buildUrl, signal, onProgress }: SyncOptions): Promise<SyncEnd> {
  async function send(method: string, path: string, body?: FormData | object): Promise<unknown> {
    const form = body instanceof FormData
    if (signal?.aborted) throw new Stop('offline')
    const abort = new AbortController()
    const giveUp = () => abort.abort()
    const timer = setTimeout(giveUp, form ? PHOTO_TIMEOUT : TIMEOUT)
    signal?.addEventListener('abort', giveUp)
    try {
      const response = await fetch(buildUrl(`/journal${path}?for_user=${owner}`), {
        method,
        signal: abort.signal,
        headers: body && !form ? { 'Content-Type': 'application/json' } : undefined,
        body: form ? body : body && JSON.stringify(body),
      })
      const { status } = response
      if (status === 401) throw new Stop('signed-out')
      if (status === 412) throw new Stop('other-account')
      if (status === 429 || status === 408) throw new Stop('offline')
      if (status >= 500) throw new Later()
      if (!response.ok) {
        const why = await refusalOf(response)
        if (why === null) throw new Stop('offline')
        throw new Refused(why, status === 404)
      }
      if (status === 204) return null
      return await response.json()
    } catch (error) {
      if (error instanceof Stop || error instanceof Refused || error instanceof Later) throw error
      if (error instanceof ApiFailureError && error.verdict === 'access-expired') throw new Stop('access-expired')
      // No answer, half an answer, too slow an answer, or not our server's.
      throw new Stop('offline')
    } finally {
      clearTimeout(timer)
      signal?.removeEventListener('abort', giveUp)
    }
  }

  /** The entry in the answer; anything else is not our server's answer. */
  async function sendEntry(id: string, method: string, path: string, body: FormData | object): Promise<ServerEntry> {
    const entry = readEntry(await send(method, path, body))
    if (entry?.client_id !== id) throw new Stop('offline')
    return entry
  }

  async function sendDelete(path: string) {
    // Said to be done with a 204, and nothing else is.
    if ((await send('DELETE', path)) !== null) throw new Stop('offline')
  }

  const copyOf = async (id: string) =>
    (await store.load(owner)).copies.find((one) => one.client_id === id)

  const change = (id: string, how: (work: EntryWork) => void) => store.change(owner, id, how)

  async function carryOut(id: string, step: Step) {
    switch (step.do) {
      case 'delete':
        await sendDelete(`/entries/${id}`)
        return await change(id, (work) => {
          work.draft.deleted = false
          work.draft.isNew = false
          work.draft.changes = {}
          work.draft.kinds = {}
          work.draft.removed = []
          work.photos = []
          work.server = null
        })
      case 'photo': {
        const data = await store.picture(step.photo.id)
        if (!data) throw new Refused(tx('The photo is no longer on this phone.'), false)
        const form = new FormData()
        form.append('kind', step.photo.kind)
        if (step.fields) form.append('entry', JSON.stringify(step.fields))
        form.append('file', new Blob([data], { type: 'image/jpeg' }), 'photo.jpg')
        const entry = await sendEntry(id, 'PUT', `/entries/${id}/photos/${step.photo.id}`, form)
        return await change(id, (work) => {
          const photo = work.photos.find((one) => one.id === step.photo.id)
          // Said to show something else while it was on its way, or removed.
          if (photo && photo.kind !== step.photo.kind) work.draft.kinds[photo.id] = photo.kind
          if (!photo) work.draft.removed.push(step.photo.id)
          work.photos = work.photos.filter((one) => one !== photo)
          work.draft.isNew = false
          settle(work.draft, step.fields ?? {})
          work.server = entry
        })
      }
      case 'create':
      case 'change': {
        const entry = await sendEntry(id, step.do === 'create' ? 'PUT' : 'PATCH', `/entries/${id}`, step.fields)
        return await change(id, (work) => {
          work.draft.isNew = false
          settle(work.draft, step.fields)
          work.server = entry
        })
      }
      case 'kind': {
        const entry = await sendEntry(id, 'PATCH', `/photos/${step.id}`, { kind: step.kind }).catch((error) => {
          // Deleted on another device: there is nothing to say about it.
          if (error instanceof Refused && error.gone) return undefined
          throw error
        })
        return await change(id, (work) => {
          if (work.draft.kinds[step.id] === step.kind) delete work.draft.kinds[step.id]
          work.server = entry
        })
      }
      case 'remove-photo':
        await sendDelete(`/photos/${step.id}`)
        {
          const copy = await copyOf(id)
          return await change(id, (work) => {
            work.draft.removed = work.draft.removed.filter((one) => one !== step.id)
            if (copy) work.server = { ...copy, photos: copy.photos.filter((one) => one.client_id !== step.id) }
          })
        }
    }
  }

  /** The server says no: note it where it belongs, and go on with the rest. */
  async function noteRefusal(id: string, step: Step, refused: Refused) {
    // It was deleted on another device, and changed on this one after that or
    // before: nobody can say. What was written is not thrown away for it, so
    // it becomes an entry again.
    const known = step.do === 'change' || (step.do === 'photo' && !step.fields)
    if (refused.gone && known) {
      const copy = await copyOf(id)
      return await change(id, (work) => {
        work.draft.isNew = true
        work.draft.changes = { ...(copy && fieldsOf(copy)), ...work.draft.changes }
        work.draft.kinds = {}
        work.draft.removed = []
        work.server = null
        if (!saysSomething(work.draft.changes, work.photos.length)) {
          work.draft.problem = tx('This drink was deleted on another device.')
        }
      })
    }
    await change(id, (work) => {
      const photo = step.do === 'photo' && work.photos.find((one) => one.id === step.photo.id)
      if (photo) photo.problem = refused.message
      else work.draft.problem = refused.message
    })
  }

  /** Every step of one entry. Each reads the queue anew: it may have changed. */
  async function sendAll(id: string) {
    for (;;) {
      const work = await store.read(id)
      const step = work && nextStep(work)
      if (!step) return
      if (work.draft.isNew && !work.draft.tried) await change(id, ({ draft }) => (draft.tried = true))
      try {
        await carryOut(id, step)
      } catch (error) {
        if (!(error instanceof Refused)) throw error
        await noteRefusal(id, step, error)
      }
      await onProgress?.()
    }
  }

  try {
    let later = false
    const { drafts } = await store.load(owner)
    for (const { id } of drafts.sort((a, b) => a.at - b.at)) {
      try {
        await sendAll(id)
      } catch (error) {
        if (!(error instanceof Later)) throw error
        later = true
      }
    }
    const list = await send('GET', '/entries')
    if (!Array.isArray(list)) throw new Stop('offline')
    await store.setCopies(owner, list.map(readEntry).filter((entry) => entry !== null))
    return later ? 'offline' : 'done'
  } catch (error) {
    if (error instanceof Stop) return error.end
    // Refused: the list, by a server that does not know the journal.
    if (error instanceof Later || error instanceof Refused) return 'offline'
    throw error
  }
}
