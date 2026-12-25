/**
 * The Tasting Journal of the signed-in person, on this phone and on the server.
 *
 *     const { entries, load, create, save, addPhotos } = useJournal()
 *     onMounted(load)
 *
 * Everything is written on the phone first and sent from there
 * (`lib/journal/queue.ts`), so it is the same with and without a connection.
 * What is on screen is what the server had when it was last asked, with
 * everything that still waits on top. `plugins/journal.client.ts` sends what
 * waits when the app opens or the connection comes back, on any page.
 *
 * The state is shared: every caller sees the same list.
 */
import { ref, shallowRef } from 'vue'
import { useCurrentUser } from '@/composables/useCurrentUser'
import type { JournalEntry, JournalFields, PhotoKind } from '@/lib/journal/entries'
import { newId } from '@/lib/journal/id'
import { preparePhoto, type PreparedPhoto } from '@/lib/journal/photo'
import { mergeEntries, type EntryWork } from '@/lib/journal/queue'
import { isFull, openJournalStore } from '@/lib/journal/store'
import { syncJournal, type SyncEnd } from '@/lib/journal/sync'
import { forgetJournalOwner, journalOwner, rememberJournalOwner, rememberWaiting } from '@/lib/journal/waiting'
import { tx } from '@/lib/translate'

/** A photo this phone had no room for. It is lost when the page closes. */
export interface UnsavedPhoto {
  entry: string
  id: string
  kind: PhotoKind
  photo: PreparedPhoto
  /** What a new entry is made with; null for one that exists. */
  fields: Partial<JournalFields> | null
}

/** Less than this left for the app, and the next photos may not fit. */
const LITTLE_SPACE = 30 * 1024 * 1024
const SYNC_DELAY = 1200

const entries = shallowRef<JournalEntry[]>([])
const loaded = ref(false)
const owner = ref<number | null>(null)
const kept = ref(true)
const littleSpace = ref(false)
/** Entries of which something still waits here, deleted ones too. */
const waiting = ref(0)
const syncing = ref(false)
/** How the last run ended; null before the first. */
const lastEnd = ref<SyncEnd | null>(null)
const unsaved = shallowRef<UnsavedPhoto[]>([])

let running: Promise<void> | null = null
let again = false
let underWay: AbortController | null = null
let timer: ReturnType<typeof setTimeout> | undefined

async function show() {
  if (owner.value === null) return
  const { drafts, photos, copies } = await (await openJournalStore()).load(owner.value)
  entries.value = mergeEntries(copies, drafts, photos)
  waiting.value = drafts.length
  rememberWaiting(owner.value, drafts.length)
}

async function lookAtSpace() {
  try {
    const { quota, usage } = await navigator.storage.estimate()
    littleSpace.value = quota !== undefined && quota - (usage ?? 0) < LITTLE_SPACE
  } catch {
    littleSpace.value = false
  }
}

export function useJournal() {
  const { buildUrl } = useApiConfig()
  const { user, refresh } = useCurrentUser()

  /** Whose journal: the signed-in person's, or the last one's without a connection. */
  function findOwner() {
    if (user.value) rememberJournalOwner(user.value.id)
    const found = user.value?.id ?? journalOwner()
    if (found !== owner.value) {
      owner.value = found
      entries.value = []
      waiting.value = 0
      unsaved.value = []
      lastEnd.value = null
    }
  }

  /** Show what this phone has, then ask the server. */
  async function load() {
    findOwner()
    const store = await openJournalStore()
    kept.value = store.kept
    await show()
    loaded.value = true
    lookAtSpace()
    return await sync()
  }

  // -- sending ------------------------------------------------------------------

  async function run() {
    findOwner()
    if (owner.value === null) return
    const mine = owner.value
    const store = await openJournalStore()
    syncing.value = true
    underWay = new AbortController()
    try {
      lastEnd.value = await syncJournal({
        owner: mine, store, buildUrl, signal: underWay.signal, onProgress: show, fetch: window.fetch.bind(window),
      })
    } catch (error) {
      // The database gave up in the middle. What waits is still in it.
      console.error('Tasting Journal: sending stopped', error)
      lastEnd.value = 'offline'
    } finally {
      syncing.value = false
    }
    if (lastEnd.value === 'other-account') {
      await refresh()
      findOwner()
      again = owner.value !== mine
    }
    await show()
    lookAtSpace()
  }

  /**
   * Send what waits, and get the list. One run at a time, in all windows.
   *
   * `afresh` is for a new connection: a request that went out over the old one
   * would be waited for in vain, for minutes.
   */
  function sync({ afresh = false } = {}): Promise<void> {
    clearTimeout(timer)
    if (running) {
      again = true
      if (afresh) underWay?.abort()
      return running
    }
    running = (async () => {
      do {
        again = false
        // Not on a plain http address; then two windows may send the same, which is harmless.
        if (navigator.locks) await navigator.locks.request('hoppybrew-journal', run)
        else await run()
      } while (again)
    })().finally(() => (running = null))
    return running
  }

  /** After a change. Not at once: the next key or the next photo follows. */
  function syncSoon() {
    clearTimeout(timer)
    timer = setTimeout(() => sync(), SYNC_DELAY)
  }

  // -- changing -----------------------------------------------------------------

  async function change(id: string, how: (work: EntryWork) => void) {
    if (owner.value === null) throw new Error(tx('Sign in once with a connection first.'))
    await (await openJournalStore()).change(owner.value, id, how)
    await show()
    syncSoon()
  }

  /** Change fields of an entry. A refused one is sent again with them. */
  const save = (id: string, fields: Partial<JournalFields>) =>
    change(id, ({ draft }) => {
      Object.assign(draft.changes, fields)
      draft.problem = null
    })

  /** A new entry; its id. */
  async function create(fields: Partial<JournalFields>): Promise<string> {
    const id = newId()
    await change(id, ({ draft }) => {
      draft.isNew = true
      draft.changes = { tasted_at: new Date().toISOString(), ...fields }
    })
    return id
  }

  /**
   * Add prepared photos to an entry, or to a new one with `fields`; its id.
   *
   * One that does not fit on the phone is in `unsaved`, and still in memory.
   */
  async function addPhotos(
    id: string | null, photos: PreparedPhoto[], fields: Partial<JournalFields> | null = null, kind: PhotoKind = 'other'
  ): Promise<string> {
    const entry = id ?? newId()
    // Ask to keep it: without that, a full phone may clear the app's storage.
    navigator.storage?.persist?.().catch(() => {})
    for (const photo of photos) {
      const one: UnsavedPhoto = { entry, id: newId(), kind, photo, fields: id === null ? fields ?? {} : null }
      try {
        await store(one)
      } catch (error) {
        if (!isFull(error)) console.error('Tasting Journal: a photo was not stored', error)
        unsaved.value = [...unsaved.value, one]
        lookAtSpace()
      }
    }
    return entry
  }

  const store = ({ entry, id, kind, photo, fields }: UnsavedPhoto) =>
    change(entry, (work) => {
      // The first photo makes the entry, unless it is there by now.
      if (fields && !entries.value.some((one) => one.id === entry)) {
        work.draft.isNew = true
        work.draft.changes = { tasted_at: photo.takenAt ?? new Date().toISOString(), ...fields, ...work.draft.changes }
      }
      work.draft.problem = null
      work.photos.push({
        id, entry, kind, owner: work.draft.owner, thumb: photo.thumb, at: Date.now() + work.photos.length, problem: null,
      })
      work.pictures.set(id, photo.picture)
    })

  /** Try once more to keep a photo there was no room for. */
  async function keepUnsaved(one: UnsavedPhoto): Promise<boolean> {
    try {
      await store(one)
    } catch {
      return false
    }
    unsaved.value = unsaved.value.filter((other) => other !== one)
    return true
  }

  const setPhotoKind = (id: string, photoId: string, kind: PhotoKind) =>
    change(id, ({ draft, photos }) => {
      const photo = photos.find((one) => one.id === photoId)
      if (photo) photo.kind = kind
      else draft.kinds[photoId] = kind
    })

  const removePhoto = (id: string, photoId: string) =>
    change(id, (work) => {
      const photo = work.photos.find((one) => one.id === photoId)
      work.photos = work.photos.filter((one) => one !== photo)
      // One whose upload was cut off may have arrived: delete it there too.
      if (!photo || work.draft.tried || !work.draft.isNew) work.draft.removed.push(photoId)
      delete work.draft.kinds[photoId]
      work.draft.problem = null
    })

  /** Delete an entry, here and on the server. */
  const remove = (id: string) =>
    change(id, (work) => {
      const onlyHere = work.draft.isNew && !work.draft.tried
      Object.assign(work.draft, {
        deleted: !onlyHere, isNew: false, changes: {}, kinds: {}, removed: [], problem: null,
      })
      work.photos = []
    })

  /** Send a refused entry once more as it is. */
  const retry = (id: string) =>
    change(id, (work) => {
      work.draft.problem = null
      for (const photo of work.photos) photo.problem = null
    })

  /** The large picture of a photo that is still only on this phone. */
  const waitingPicture = async (photoId: string) => (await openJournalStore()).picture(photoId)

  /** Who signs out leaves no list behind; what still waits stays, for them only. */
  async function forget() {
    forgetJournalOwner()
    // A list that is just arriving would be written after it was forgotten.
    clearTimeout(timer)
    again = false
    underWay?.abort()
    if (syncing.value) await running
    owner.value = null
    entries.value = []
    loaded.value = false
    lastEnd.value = null
    await (await openJournalStore()).forgetCopies()
  }

  return {
    entries,
    loaded,
    /** Null: nobody has signed in on this phone yet. */
    owner,
    /** False: this browser forgets everything when the page closes. */
    kept,
    littleSpace,
    syncing,
    lastEnd,
    unsaved,
    waiting,
    load,
    sync,
    create,
    save,
    prepare: preparePhoto,
    addPhotos,
    keepUnsaved,
    setPhotoKind,
    removePhoto,
    remove,
    retry,
    waitingPicture,
    forget,
  }
}
