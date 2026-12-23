/**
 * What this phone still has to send to the Tasting Journal, and in what order.
 * No storage and no network: `store.ts` keeps it, `sync.ts` sends it.
 *
 * Everything the person does goes in here first and is sent from here, with or
 * without a connection. So there is one way to save, and it is the safe one.
 */
import {
  FIELD_NAMES,
  latestFirst,
  noFields,
  saysSomething,
  type JournalEntry,
  type JournalFields,
  type PhotoKind,
  type ServerEntry,
} from './entries'

/** What is not on the server yet of one entry. */
export interface Draft {
  /** The entry's id, made on this phone. */
  id: string
  /** The account it belongs to. It is never sent for another one. */
  owner: number
  /** The server never said it has this entry. `changes` is then all of it. */
  isNew: boolean
  /** Sending it was tried, so the server may have it although `isNew`. */
  tried: boolean
  changes: Partial<JournalFields>
  /** What an uploaded photo shows, changed. */
  kinds: Record<string, PhotoKind>
  /** Uploaded photos to delete. */
  removed: string[]
  deleted: boolean
  /** Why the server refused it. It waits for the person, not for a connection. */
  problem: string | null
  /** When it was first changed: the oldest is sent first. */
  at: number
}

/** A photo that is not on the server yet. The large picture is stored apart. */
export interface WaitingPhoto {
  id: string
  entry: string
  owner: number
  kind: PhotoKind
  thumb: ArrayBuffer
  /** Its place among the photos that were added with it. */
  at: number
  problem: string | null
}

/** One entry's part of the queue, open for changing. */
export interface EntryWork {
  draft: Draft
  photos: WaitingPhoto[]
  /** Large pictures to store with the photos that were added. */
  pictures: Map<string, ArrayBuffer>
  /** The entry as the server just said it is; null when it is gone there. */
  server?: ServerEntry | null
}

export const newDraft = (owner: number, id: string, at = Date.now()): Draft => ({
  id, owner, isNew: false, tried: false, changes: {}, kinds: {}, removed: [], deleted: false, problem: null, at,
})

/** Nothing left to send, so there is nothing to keep. */
export const isSettled = ({ draft, photos }: Pick<EntryWork, 'draft' | 'photos'>): boolean =>
  !draft.isNew &&
  !draft.deleted &&
  !photos.length &&
  !draft.removed.length &&
  !Object.keys(draft.changes).length &&
  !Object.keys(draft.kinds).length

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)

/**
 * Forget what the server has now. What the person changed again while it was
 * being sent is not what was sent, and stays.
 */
export function settle(draft: Draft, sent: Partial<JournalFields>): void {
  for (const name of Object.keys(sent) as (keyof JournalFields)[]) {
    if (same(draft.changes[name], sent[name])) delete draft.changes[name]
  }
}

// -- what to send next --------------------------------------------------------

export type Step =
  | { do: 'delete' }
  /** With `fields` the entry is made in the same request. */
  | { do: 'photo'; photo: WaitingPhoto; fields: Partial<JournalFields> | null }
  | { do: 'create'; fields: Partial<JournalFields> }
  | { do: 'change'; fields: Partial<JournalFields> }
  | { do: 'kind'; id: string; kind: PhotoKind }
  | { do: 'remove-photo'; id: string }

export function nextStep({ draft, photos }: Pick<EntryWork, 'draft' | 'photos'>): Step | null {
  if (draft.problem) return null
  if (draft.deleted) return { do: 'delete' }
  // New photos before anything is taken away: an entry is never left empty.
  const photo = [...photos].sort((a, b) => a.at - b.at).find((one) => !one.problem)
  if (photo) return { do: 'photo', photo, fields: draft.isNew ? { ...draft.changes } : null }
  if (draft.isNew) {
    return saysSomething(draft.changes, 0) ? { do: 'create', fields: { ...draft.changes } } : null
  }
  if (Object.keys(draft.changes).length) return { do: 'change', fields: { ...draft.changes } }
  const [kind] = Object.entries(draft.kinds)
  if (kind) return { do: 'kind', id: kind[0], kind: kind[1] }
  if (draft.removed.length) return { do: 'remove-photo', id: draft.removed[0] }
  return null
}

// -- what to show -------------------------------------------------------------

/** What the server had when it was last asked, with everything from the queue. */
export function mergeEntries(
  copies: readonly ServerEntry[],
  drafts: readonly Draft[],
  photos: readonly WaitingPhoto[]
): JournalEntry[] {
  const byId = new Map(drafts.map((draft) => [draft.id, draft]))
  const waiting = new Map<string, WaitingPhoto[]>()
  for (const photo of [...photos].sort((a, b) => a.at - b.at)) {
    waiting.set(photo.entry, [...(waiting.get(photo.entry) ?? []), photo])
  }
  const show = (id: string, copy: ServerEntry | null, draft?: Draft): JournalEntry => {
    const fields = { ...(copy ?? noFields()), ...draft?.changes }
    const mine = waiting.get(id) ?? []
    return {
      ...(Object.fromEntries(FIELD_NAMES.map((name) => [name, fields[name]])) as unknown as JournalFields),
      id,
      photos: [
        ...(copy?.photos ?? [])
          // One that arrived, but whose answer did not, is in both lists.
          .filter((photo) => !draft?.removed.includes(photo.client_id) && !mine.some((one) => one.id === photo.client_id))
          .map(({ client_id, kind }) => ({ id: client_id, kind: draft?.kinds[client_id] ?? kind, thumb: null, problem: null })),
        ...mine.map(({ id: photoId, kind, thumb, problem }) => ({ id: photoId, kind, thumb, problem })),
      ],
      waiting: !!draft,
      problem: draft?.problem ?? mine.find((one) => one.problem)?.problem ?? null,
    }
  }
  const known = new Set(copies.map((copy) => copy.client_id))
  return latestFirst([
    ...drafts.filter((draft) => !known.has(draft.id) && !draft.deleted).map((draft) => show(draft.id, null, draft)),
    ...copies.filter((copy) => !byId.get(copy.client_id)?.deleted).map((copy) => show(copy.client_id, copy, byId.get(copy.client_id))),
  ])
}
