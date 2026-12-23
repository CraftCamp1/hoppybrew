/**
 * Where the Tasting Journal lives on this phone: IndexedDB, which survives
 * closing the app, or this page's memory when a browser does not offer that.
 *
 * Every change of an entry is one transaction over all stores: read, change,
 * write. Two open windows, or a save during an upload, cannot undo each other,
 * and a page that closes in the middle leaves the state from before.
 *
 * Pictures are kept as `ArrayBuffer`s. Safari has lost `Blob`s in IndexedDB.
 */
import type { ServerEntry } from './entries'
import { isSettled, newDraft, type Draft, type EntryWork, type WaitingPhoto } from './queue'

export interface StoredJournal {
  drafts: Draft[]
  photos: WaitingPhoto[]
  /** What the server had when it was last asked. */
  copies: ServerEntry[]
}

export interface JournalStore {
  /** Does it survive closing the page? */
  readonly kept: boolean
  /** Everything of this account but the large pictures. */
  load: (owner: number) => Promise<StoredJournal>
  /** One entry's part of the queue, or null when it has none. */
  read: (id: string) => Promise<Pick<EntryWork, 'draft' | 'photos'> | null>
  /** The large picture of a waiting photo. */
  picture: (photoId: string) => Promise<ArrayBuffer | null>
  /** Change one entry's part; it is gone afterwards when nothing is left to send. */
  change: (owner: number, id: string, change: (work: EntryWork) => void) => Promise<void>
  /** Replace what the server had, also what it had for another account. */
  setCopies: (owner: number, entries: readonly ServerEntry[]) => Promise<void>
  /** Forget what the server had, for signing out. What waits stays. */
  forgetCopies: () => Promise<void>
}

/** What a change comes down to, the same for both kinds of store. */
function carryOut(
  owner: number, id: string, before: Draft | undefined, photos: WaitingPhoto[], change: (work: EntryWork) => void
) {
  const work: EntryWork = {
    draft: before ? { ...before, changes: { ...before.changes }, kinds: { ...before.kinds }, removed: [...before.removed] } : newDraft(owner, id),
    photos: photos.map((photo) => ({ ...photo })),
    pictures: new Map(),
  }
  change(work)
  return {
    work,
    settled: isSettled(work),
    gone: photos.filter((photo) => !work.photos.some((one) => one.id === photo.id)).map((photo) => photo.id),
  }
}

export function memoryStore(): JournalStore {
  const drafts = new Map<string, Draft>()
  const photos = new Map<string, WaitingPhoto>()
  const pictures = new Map<string, ArrayBuffer>()
  const copies = new Map<string, ServerEntry & { owner: number }>()
  const of = (id: string) => [...photos.values()].filter((photo) => photo.entry === id)
  return {
    kept: false,
    load: async (owner) => ({
      drafts: [...drafts.values()].filter((one) => one.owner === owner),
      photos: [...photos.values()].filter((one) => one.owner === owner),
      copies: [...copies.values()].filter((one) => one.owner === owner),
    }),
    read: async (id) => {
      const draft = drafts.get(id)
      return draft ? { draft, photos: of(id) } : null
    },
    picture: async (id) => pictures.get(id) ?? null,
    change: async (owner, id, change) => {
      const { work, settled, gone } = carryOut(owner, id, drafts.get(id), of(id), change)
      if (settled) drafts.delete(id)
      else drafts.set(id, work.draft)
      for (const photoId of gone) {
        photos.delete(photoId)
        pictures.delete(photoId)
      }
      for (const photo of work.photos) photos.set(photo.id, photo)
      for (const [photoId, data] of work.pictures) pictures.set(photoId, data)
      if (work.server) copies.set(id, { ...work.server, owner })
      if (work.server === null) copies.delete(id)
    },
    setCopies: async (owner, entries) => {
      copies.clear()
      for (const entry of entries) copies.set(entry.client_id, { ...entry, owner })
    },
    forgetCopies: async () => copies.clear(),
  }
}

const STORES = ['drafts', 'photos', 'pictures', 'copies'] as const

const answer = <T>(request: IDBRequest<T>): Promise<T> =>
  new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })

const done = (transaction: IDBTransaction): Promise<void> =>
  new Promise((resolve, reject) => {
    transaction.oncomplete = () => resolve()
    transaction.onabort = () => reject(transaction.error ?? new Error('The change was not stored'))
    transaction.onerror = () => reject(transaction.error)
  })

function openDatabase(name: string): Promise<IDBDatabase> {
  const request = indexedDB.open(name, 1)
  request.onupgradeneeded = () => {
    const db = request.result
    db.createObjectStore('drafts', { keyPath: 'id' }).createIndex('owner', 'owner')
    const photos = db.createObjectStore('photos', { keyPath: 'id' })
    photos.createIndex('owner', 'owner')
    photos.createIndex('entry', 'entry')
    db.createObjectStore('pictures')
    db.createObjectStore('copies', { keyPath: 'client_id' }).createIndex('owner', 'owner')
  }
  return answer(request)
}

/** For a browser whose database never answers, which some have had as a bug. */
const inTime = <T>(work: Promise<T>, ms: number): Promise<T> =>
  Promise.race([
    work,
    new Promise<never>((_resolve, reject) => setTimeout(() => reject(new Error('No answer')), ms)),
  ])

export function indexedDbStore(first: IDBDatabase, name: string): JournalStore {
  let open: IDBDatabase | null = first
  first.onclose = () => (open = null)

  /** A phone may close the database of an app in the background: open it again. */
  async function begin(mode: IDBTransactionMode): Promise<IDBTransaction> {
    // `strict`: say it is stored when it is on the disk, not on its way there.
    const start = (db: IDBDatabase) => db.transaction(STORES, mode, { durability: 'strict' })
    try {
      if (open) return start(open)
    } catch (error) {
      if ((error as Error).name !== 'InvalidStateError') throw error
    }
    const db = await openDatabase(name)
    db.onclose = () => (open = null)
    open = db
    return start(db)
  }

  const ofOwner = <T>(transaction: IDBTransaction, store: string, owner: number) =>
    answer(transaction.objectStore(store).index('owner').getAll(owner) as IDBRequest<T[]>)

  return {
    kept: true,
    load: async (owner) => {
      const transaction = await begin('readonly')
      const [drafts, photos, copies] = await Promise.all([
        ofOwner<Draft>(transaction, 'drafts', owner),
        ofOwner<WaitingPhoto>(transaction, 'photos', owner),
        ofOwner<ServerEntry>(transaction, 'copies', owner),
      ])
      return { drafts, photos, copies }
    },
    read: async (id) => {
      const transaction = await begin('readonly')
      const [draft, photos] = await Promise.all([
        answer(transaction.objectStore('drafts').get(id) as IDBRequest<Draft | undefined>),
        answer(transaction.objectStore('photos').index('entry').getAll(id) as IDBRequest<WaitingPhoto[]>),
      ])
      return draft ? { draft, photos } : null
    },
    picture: async (id) => {
      const transaction = await begin('readonly')
      return (await answer(transaction.objectStore('pictures').get(id) as IDBRequest<ArrayBuffer | undefined>)) ?? null
    },
    change: async (owner, id, change) => {
      const transaction = await begin('readwrite')
      const stored = done(transaction)
      const [drafts, photos, pictures, copies] = STORES.map((store) => transaction.objectStore(store))
      try {
        const [before, mine] = await Promise.all([
          answer(drafts.get(id) as IDBRequest<Draft | undefined>),
          answer(photos.index('entry').getAll(id) as IDBRequest<WaitingPhoto[]>),
        ])
        const { work, settled, gone } = carryOut(owner, id, before, mine, change)
        if (settled) drafts.delete(id)
        else drafts.put(work.draft)
        for (const photoId of gone) {
          photos.delete(photoId)
          pictures.delete(photoId)
        }
        for (const photo of work.photos) photos.put(photo)
        for (const [photoId, data] of work.pictures) pictures.put(data, photoId)
        if (work.server) copies.put({ ...work.server, owner })
        if (work.server === null) copies.delete(id)
      } catch (error) {
        // Not half of it. The reason is `error`, not that it was aborted.
        stored.catch(() => {})
        try {
          transaction.abort()
        } catch {
          // Aborted already.
        }
        throw error
      }
      await stored
    },
    setCopies: async (owner, entries) => {
      const transaction = await begin('readwrite')
      const stored = done(transaction)
      const copies = transaction.objectStore('copies')
      copies.clear()
      for (const entry of entries) copies.put({ ...entry, owner })
      await stored
    },
    forgetCopies: async () => {
      const transaction = await begin('readwrite')
      const stored = done(transaction)
      transaction.objectStore('copies').clear()
      await stored
    },
  }
}

const NAME = 'hoppybrew-journal'
let opened: Promise<JournalStore> | null = null

/** This phone's journal. In memory when the browser does not give a database. */
export function openJournalStore(): Promise<JournalStore> {
  opened ??= (async () => {
    try {
      return indexedDbStore(await inTime(openDatabase(NAME), 5000), NAME)
    } catch {
      return memoryStore()
    }
  })()
  return opened
}

/** Is this error "the phone is full"? */
export const isFull = (error: unknown): boolean =>
  /quota|full|space/i.test(`${(error as Error)?.name} ${(error as Error)?.message}`)
