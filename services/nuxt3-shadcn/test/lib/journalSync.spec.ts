/**
 * Sending the Tasting Journal: whatever the network does, nothing is forgotten
 * on the phone before the server has said that it has it.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiFailureError } from '@/lib/authFetch'
import { noFields } from '@/lib/journal/entries'
import type { EntryWork } from '@/lib/journal/queue'
import { memoryStore, type JournalStore } from '@/lib/journal/store'
import { syncJournal } from '@/lib/journal/sync'

const OWNER = 7
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const page = (status = 200) => new Response('<html>Welcome to the hotel</html>', { status })

/** A server that keeps entries as ours does; `trouble` answers instead of it. */
function server() {
  const entries = new Map<string, any>()
  const log: string[] = []
  const state = { trouble: null as null | ((line: string) => Response | Error | null), lose: false }
  const fetch = vi.fn(async (url: string, init: RequestInit = {}) => {
    const { pathname, searchParams } = new URL(url)
    expect(searchParams.get('for_user')).toBe(String(OWNER))
    const line = `${init.method} ${pathname.replace('/journal/', '')}`
    log.push(line)
    const trouble = state.trouble?.(line)
    if (trouble instanceof Error) throw trouble
    if (trouble) return trouble
    const [, , kind, id, sub, photoId] = pathname.split('/')
    const answer = () => {
      const entry = entries.get(id)
      if (init.method === 'GET') return json([...entries.values()])
      if (kind === 'photos') {
        const owner = [...entries.values()].find((one) => one.photos.some((photo: any) => photo.client_id === id))
        if (init.method === 'DELETE') {
          if (owner) owner.photos = owner.photos.filter((photo: any) => photo.client_id !== id)
          return new Response(null, { status: 204 })
        }
        if (!owner) return json({ detail: 'Photo not found' }, 404)
        Object.assign(owner.photos.find((photo: any) => photo.client_id === id), JSON.parse(init.body as string))
        return json(owner)
      }
      if (init.method === 'DELETE') {
        entries.delete(id)
        return new Response(null, { status: 204 })
      }
      if (sub) {
        const form = init.body as FormData
        const fields = form.get('entry')
        if (!entry && !fields) return json({ detail: 'Entry not found' }, 404)
        const now = entry ?? { ...noFields(), ...JSON.parse(fields as string), client_id: id, photos: [] }
        if (!now.photos.some((photo: any) => photo.client_id === photoId)) now.photos.push({ client_id: photoId, kind: form.get('kind') })
        entries.set(id, now)
        return json(now)
      }
      if (!entry && init.method === 'PATCH') return json({ detail: 'Entry not found' }, 404)
      entries.set(id, { ...(entry ?? { ...noFields(), client_id: id, photos: [] }), ...JSON.parse(init.body as string) })
      return json(entries.get(id))
    }
    const response = answer()
    if (state.lose && init.method !== 'GET') throw new TypeError('Failed to fetch')
    return response
  })
  return { entries, log, state, fetch }
}

let store: JournalStore
let there: ReturnType<typeof server>
const sync = (more = {}) =>
  syncJournal({ owner: OWNER, store, fetch: there.fetch as unknown as typeof fetch, buildUrl: (path) => `http://x${path}`, ...more })
const change = (id: string, how: (work: EntryWork) => void) => store.change(OWNER, id, how)
const left = async () => {
  const { drafts, photos } = await store.load(OWNER)
  return { drafts: drafts.length, photos: photos.length }
}
const NOTHING = { drafts: 0, photos: 0 }

const write = (id: string, fields: object) =>
  change(id, ({ draft }) => {
    draft.isNew = true
    Object.assign(draft.changes, fields)
  })
const addPhoto = (id: string, photo: string, kind: 'other' | 'label' = 'other') =>
  change(id, (work) => {
    work.photos.push({ id: photo, entry: id, owner: OWNER, kind, thumb: new ArrayBuffer(1), at: work.photos.length, problem: null })
    work.pictures.set(photo, new ArrayBuffer(3))
  })

beforeEach(() => {
  store = memoryStore()
  there = server()
})

describe('sending the journal', () => {
  it('sends a photo with its entry, then the rest, and forgets the pictures', async () => {
    await write('a', { trip: 'T' })
    await addPhoto('a', 'p1', 'label')
    await addPhoto('a', 'p2')
    const progress = vi.fn()
    expect(await sync({ onProgress: progress })).toBe('done')
    expect(there.log).toEqual(['PUT entries/a/photos/p1', 'PUT entries/a/photos/p2', 'GET entries'])
    expect(there.entries.get('a')).toMatchObject({ trip: 'T', photos: [{ client_id: 'p1', kind: 'label' }, { client_id: 'p2', kind: 'other' }] })
    expect(await left()).toEqual(NOTHING)
    expect(await store.picture('p1')).toBeNull()
    expect((await store.load(OWNER)).copies).toHaveLength(1)
    expect(progress).toHaveBeenCalledTimes(2)
  })

  it('changes, says what a photo shows, takes one away and deletes', async () => {
    await write('a', { drink_name: 'Pils' })
    await addPhoto('a', 'p1')
    await addPhoto('a', 'p2')
    await write('b', { notes: 'gone soon' })
    await sync()
    await change('a', ({ draft }) => {
      draft.changes = { rating: 80 }
      draft.kinds = { p1: 'label' }
      draft.removed = ['p2']
    })
    await change('b', ({ draft }) => (draft.deleted = true))
    expect(await sync()).toBe('done')
    expect([...there.entries.values()]).toEqual([
      expect.objectContaining({ drink_name: 'Pils', rating: 80, photos: [{ client_id: 'p1', kind: 'label' }] }),
    ])
    expect(await left()).toEqual(NOTHING)
  })

  it('stores everything once when the answers were lost', async () => {
    await write('a', { drink_name: 'Pils' })
    await addPhoto('a', 'p1')
    await write('b', { drink_name: 'Porter' })
    there.state.lose = true
    expect(await sync()).toBe('offline')
    expect(await left()).toEqual({ drafts: 2, photos: 1 })
    there.state.lose = false
    expect(await sync()).toBe('done')
    expect([...there.entries.values()].map(({ photos }) => photos.length)).toEqual([1, 0])
    expect(await left()).toEqual(NOTHING)
  })

  const troubles: [string, () => Response | Error, string][] = [
    ['no connection', () => new TypeError('Failed to fetch'), 'offline'],
    ['a hotel page that says 200', () => page(), 'offline'],
    ['a proxy that says 404 while the app restarts', () => page(404), 'offline'],
    ['a proxy that says 403', () => page(403), 'offline'],
    ['an answer about nothing', () => json({ ok: true }), 'offline'],
    ['half an answer', () => new Response('{"client_id": "a', { status: 200 }), 'offline'],
    ['a server that is starting', () => page(502), 'offline'],
    ['too many requests', () => json({ detail: 'slow down' }, 429), 'offline'],
    ['an expired session', () => json({ detail: 'Not authenticated' }, 401), 'signed-out'],
    ['an expired Access session', () => new ApiFailureError('sign in', 'access-expired', null), 'access-expired'],
    ['somebody else signed in', () => json({ detail: 'Another account' }, 412), 'other-account'],
  ]
  it.each(troubles)('keeps everything with %s', async (_name, trouble, end) => {
    await write('a', { drink_name: 'Pils' })
    await addPhoto('a', 'p1')
    await write('b', { drink_name: 'Porter' })
    there.state.trouble = trouble
    expect(await sync()).toBe(end)
    expect(await left()).toEqual({ drafts: 2, photos: 1 })
    expect((await store.load(OWNER)).drafts.every(({ problem }) => problem === null)).toBe(true)
    there.state.trouble = null
    expect(await sync()).toBe('done')
    expect(there.entries.size).toBe(2)
    expect(await left()).toEqual(NOTHING)
  })

  it.each([['a hotel page', page], ['a proxy\'s 404', () => page(404)]])('believes no delete, and no list, from %s', async (_name, trouble) => {
    await write('a', { drink_name: 'Pils' })
    await sync()
    await change('a', ({ draft }) => (draft.deleted = true))
    there.state.trouble = () => trouble()
    expect(await sync()).toBe('offline')
    expect(await left()).toEqual({ drafts: 1, photos: 0 })
    expect((await store.load(OWNER)).copies).toHaveLength(1)
  })

  it('goes on with the others when one fails on the server', async () => {
    await write('a', { drink_name: 'Pils' })
    await write('b', { drink_name: 'Porter' })
    there.state.trouble = (line) => (line.includes('entries/a') ? page(500) : null)
    expect(await sync()).toBe('offline')
    expect([...there.entries.keys()]).toEqual(['b'])
    expect(await left()).toEqual({ drafts: 1, photos: 0 })
  })

  it('notes why one was refused, and does not send it again by itself', async () => {
    await write('a', { drink_name: 'Pils' })
    await write('b', { drink_name: 'Porter' })
    await addPhoto('b', 'p1')
    there.state.trouble = (line) =>
      line.includes('p1') ? json({ detail: 'This is not a photo.' }, 415)
      : line === 'PUT entries/a' ? json({ detail: [{ loc: ['body', 'drink_name'], msg: 'too long' }] }, 422) : null
    expect(await sync()).toBe('done')
    const { drafts, photos } = await store.load(OWNER)
    expect(drafts.find(({ id }) => id === 'a')?.problem).toBe('drink name: too long')
    expect(photos[0].problem).toBe('This is not a photo.')
    // Its name is there all the same.
    expect(there.entries.get('b')).toMatchObject({ drink_name: 'Porter', photos: [] })
    there.log.length = 0
    await sync()
    expect(there.log).toEqual(['GET entries'])
  })

  it('says so when a photo is too large for the way there', async () => {
    await write('a', {})
    await addPhoto('a', 'p1')
    there.state.trouble = (line) => (line.includes('p1') ? page(413) : null)
    expect(await sync()).toBe('done')
    expect((await store.load(OWNER)).photos[0].problem).toBe('It is too large for the server.')
  })

  it('brings back a drink that was deleted elsewhere and written in here', async () => {
    await write('a', { drink_name: 'Pils', trip: 'T' })
    await sync()
    there.entries.clear()
    await change('a', ({ draft }) => (draft.changes = { notes: 'Better warm' }))
    await addPhoto('a', 'p9')
    expect(await sync()).toBe('done')
    expect(there.entries.get('a')).toMatchObject({ drink_name: 'Pils', trip: 'T', notes: 'Better warm', photos: [{ client_id: 'p9' }] })
    expect(await left()).toEqual(NOTHING)
  })

  it('does not go round in circles with a server that knows no journal', async () => {
    await write('a', { drink_name: 'Pils' })
    await sync()
    await change('a', ({ draft }) => (draft.changes = { notes: 'x' }))
    there.log.length = 0
    there.state.trouble = () => json({ detail: 'Not Found' }, 404)
    // The change, then the whole entry; the third is the list, refused too.
    expect(await sync()).toBe('offline')
    expect(there.log).toEqual(['PATCH entries/a', 'PUT entries/a', 'GET entries'])
    expect(await left()).toEqual({ drafts: 1, photos: 0 })
  })

  it('has nothing to say about a photo that is gone', async () => {
    await write('a', { drink_name: 'Pils' })
    await addPhoto('a', 'p1')
    await sync()
    there.entries.get('a').photos = []
    await change('a', ({ draft }) => (draft.kinds = { p1: 'label' }))
    expect(await sync()).toBe('done')
    expect(await left()).toEqual(NOTHING)
  })

  it('keeps what is written, and said, while it is on its way', async () => {
    await write('a', { drink_name: 'Pi' })
    await addPhoto('a', 'p1')
    await addPhoto('a', 'p2')
    let once = true
    const slow = vi.fn(async (url: string, init: RequestInit) => {
      const response = await there.fetch(url, init)
      if (once) {
        once = false
        await change('a', (work) => {
          work.draft.changes.drink_name = 'Pils'
          work.photos[0].kind = 'label'
        })
      } else if (url.includes('p2')) {
        await change('a', (work) => (work.photos = []))
      }
      return response
    })
    expect(await sync({ fetch: slow })).toBe('done')
    expect(there.entries.get('a')).toMatchObject({ drink_name: 'Pils', photos: [{ client_id: 'p1', kind: 'label' }] })
    expect(await left()).toEqual(NOTHING)
  })

  it('stops when it is told to', async () => {
    await write('a', { drink_name: 'Pils' })
    const stop = new AbortController()
    const hanging = (_url: string, init: RequestInit) =>
      new Promise((_resolve, reject) => init.signal!.addEventListener('abort', () => reject(new DOMException('x', 'AbortError'))))
    const run = sync({ fetch: hanging, signal: stop.signal })
    await Promise.resolve()
    stop.abort()
    expect(await run).toBe('offline')
    expect(await left()).toEqual({ drafts: 1, photos: 0 })
  })

  it('sends nothing of another account', async () => {
    await store.change(99, 'x', ({ draft }) => Object.assign(draft, { isNew: true, changes: { notes: 'mine' } }))
    await sync()
    expect(there.log).toEqual(['GET entries'])
    expect((await store.load(99)).drafts).toHaveLength(1)
  })
})
