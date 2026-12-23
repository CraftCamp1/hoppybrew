/**
 * The Tasting Journal on a phone: written here first, sent when it can be,
 * and shown the same with and without a connection.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { ref } from 'vue'
import { noFields } from '@/lib/journal/entries'

const user = ref<{ id: number } | null>(null)
const refresh = vi.fn()
vi.mock('@/composables/useCurrentUser', () => ({ useCurrentUser: () => ({ user, refresh, session: ref('unknown') }), markSignedOut: vi.fn() }))

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
const PHOTO = { picture: new ArrayBuffer(8), thumb: new ArrayBuffer(2), takenAt: '2026-10-12T16:30:00.000Z' }

let network: (method: string, path: string, init: RequestInit) => Promise<Response>
const offline = async () => { throw new TypeError('Failed to fetch') }
let seen: string[] = []

/** A fresh page load; `keep` hands the phone's store on from the one before. */
async function open(keep?: any) {
  vi.resetModules()
  const storeModule = await import('@/lib/journal/store')
  const store = keep ?? storeModule.memoryStore()
  vi.spyOn(storeModule, 'openJournalStore').mockResolvedValue(store)
  const { useJournal } = await import('@/composables/useJournal')
  return { ...useJournal(), store }
}
const entry = (id: string, fields = {}) => ({ ...noFields(), client_id: id, photos: [], ...fields })
const names = (journal: any) => journal.entries.value.map((one: any) => one.drink_name)

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  localStorage.clear()
  user.value = { id: 7 }
  seen = []
  network = async () => json([])
  vi.stubGlobal('fetch', vi.fn((url: string, init: RequestInit) => {
    const { pathname } = new URL(url)
    seen.push(`${init.method} ${pathname}`)
    return network(init.method!, pathname, init)
  }))
  refresh.mockReset()
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('useJournal', () => {
  it('shows what the phone has, then what the server has', async () => {
    network = async () => json([entry('a', { drink_name: 'Pils' })])
    const first = await open()
    await first.load()
    expect(names(first)).toEqual(['Pils'])
    expect(first.lastEnd.value).toBe('done')

    // Without a connection, and without anybody to ask who this is.
    user.value = null
    network = offline
    const second = await open(first.store)
    await second.load()
    expect(second.owner.value).toBe(7)
    expect(names(second)).toEqual(['Pils'])
    expect(second.lastEnd.value).toBe('offline')
  })

  it('knows nobody on a phone where nobody has signed in', async () => {
    user.value = null
    const journal = await open()
    await journal.load()
    expect(journal.owner.value).toBeNull()
    expect(seen).toEqual([])
    await expect(journal.create({ notes: 'x' })).rejects.toThrow('Sign in once')
  })

  it('keeps a drink and sends it a moment later, once', async () => {
    network = offline
    const journal = await open()
    await journal.load()
    const id = await journal.create({ drink_name: 'Pi' })
    await journal.save(id, { drink_name: 'Pils', trip: 'T' })
    expect(names(journal)).toEqual(['Pils'])
    expect(journal.entries.value[0]).toMatchObject({ waiting: true, trip: 'T' })
    expect(journal.entries.value[0].tasted_at).toBeTruthy()
    expect(localStorage.getItem('hoppybrew-journal-waiting-7')).toBe('1')

    seen = []
    network = async (method, _path, init) => (method === 'GET' ? json([entry(id, { drink_name: 'Pils' })]) : json(entry(id, JSON.parse(init.body as string))))
    await vi.advanceTimersByTimeAsync(1300)
    await flushPromises()
    expect(seen).toEqual([`PUT /journal/entries/${id}`, 'GET /journal/entries'])
    expect(journal.entries.value[0].waiting).toBe(false)
    expect(journal.waiting.value).toBe(0)
    expect(localStorage.getItem('hoppybrew-journal-waiting-7')).toBeNull()
  })

  it('makes one drink of several photos, dated by the first', async () => {
    network = offline
    const journal = await open()
    await journal.load()
    const id = await journal.addPhotos(null, [PHOTO, { ...PHOTO, takenAt: '2026-10-13T00:00:00.000Z' }], { place: 'Bar' })
    const [one] = journal.entries.value
    expect(one).toMatchObject({ id, tasted_at: PHOTO.takenAt, place: 'Bar' })
    expect(one.photos).toHaveLength(2)
    expect(await journal.waitingPicture(one.photos[0].id)).toBe(PHOTO.picture)
    await journal.setPhotoKind(id, one.photos[0].id, 'label')
    expect(journal.entries.value[0].photos[0].kind).toBe('label')
    await journal.removePhoto(id, one.photos[1].id)
    expect(journal.entries.value[0].photos).toHaveLength(1)
  })

  it('holds a photo there is no room for, and keeps it when there is', async () => {
    network = offline
    const journal = await open()
    await journal.load()
    const change = vi.spyOn(journal.store, 'change').mockRejectedValue(new DOMException('full', 'QuotaExceededError'))
    await journal.addPhotos(null, [PHOTO], { trip: 'T' })
    expect(journal.entries.value).toEqual([])
    const [one] = journal.unsaved.value
    expect(one.photo.picture).toBe(PHOTO.picture)
    expect(await journal.keepUnsaved(one)).toBe(false)
    change.mockRestore()
    expect(await journal.keepUnsaved(one)).toBe(true)
    expect(journal.unsaved.value).toEqual([])
    expect(journal.entries.value[0]).toMatchObject({ trip: 'T', tasted_at: PHOTO.takenAt })
  })

  it.each([[10, true], [100, false]])('with %s MB left, says it is almost full: %s', async (megabytes, says) => {
    vi.stubGlobal('navigator', { storage: { estimate: async () => ({ quota: 500 * 1024 ** 2, usage: (500 - megabytes) * 1024 ** 2 }) } })
    const journal = await open()
    await journal.load()
    await flushPromises()
    expect(journal.littleSpace.value).toBe(says)
  })

  it('deletes at once what never left the phone, and the rest on the server too', async () => {
    const journal = await open()
    network = async () => json([entry('a', { drink_name: 'There' })])
    await journal.load()
    const id = await journal.create({ drink_name: 'Here' })
    await journal.remove(id)
    expect(journal.waiting.value).toBe(0)
    await journal.remove('a')
    expect(names(journal)).toEqual([])
    seen = []
    network = async (method) => (method === 'DELETE' ? new Response(null, { status: 204 }) : json([]))
    await journal.sync()
    expect(seen).toEqual(['DELETE /journal/entries/a', 'GET /journal/entries'])
    expect(journal.waiting.value).toBe(0)
  })

  it('deletes on the server what may have arrived without an answer', async () => {
    const journal = await open()
    await journal.load()
    const id = await journal.create({ drink_name: 'Sent?' })
    network = offline
    await journal.sync()
    await journal.remove(id)
    expect(journal.waiting.value).toBe(1)
  })

  it('sends a refused one again when it is changed or asked to', async () => {
    const journal = await open()
    network = async (method) => (method === 'GET' ? json([]) : json({ detail: 'No.' }, 422))
    await journal.load()
    const id = await journal.create({ drink_name: 'Pils' })
    await journal.sync()
    expect(journal.entries.value[0].problem).toBe('No.')
    await journal.retry(id)
    expect(journal.entries.value[0].problem).toBeNull()
  })

  it('sends for one account only, and shows the other nothing', async () => {
    network = offline
    const journal = await open()
    await journal.load()
    await journal.create({ drink_name: 'Mine' })
    // Somebody else has signed in in another window; the cookie is theirs.
    network = async (_method, _path) => (user.value!.id === 7 ? json({ detail: 'Another account' }, 412) : json([entry('b', { drink_name: 'Theirs' })]))
    refresh.mockImplementation(async () => { user.value = { id: 8 } })
    await journal.sync()
    expect(journal.owner.value).toBe(8)
    expect(names(journal)).toEqual(['Theirs'])
    expect(journal.waiting.value).toBe(0)
    // And back: what waited is still there.
    user.value = { id: 7 }
    network = offline
    await journal.load()
    expect(names(journal)).toEqual(['Mine'])
  })

  it('leaves no list behind on signing out, not even one that is just arriving', async () => {
    const journal = await open()
    network = async () => json([entry('a', { drink_name: 'Pils' })])
    await journal.load()
    await journal.create({ drink_name: 'Waits' })
    network = (method) => (method === 'GET' ? new Promise(() => {}) : offline())
    const setCopies = vi.spyOn(journal.store, 'setCopies')
    const run = journal.sync()
    await flushPromises()
    await journal.forget()
    await run
    expect(setCopies).not.toHaveBeenCalled()
    expect(journal.entries.value).toEqual([])
    expect(localStorage.getItem('hoppybrew-journal-owner')).toBeNull()
    const { copies, drafts } = await journal.store.load(7)
    expect([copies.length, drafts.length]).toEqual([0, 1])
  })

  it('starts again over a new connection instead of waiting for the old one', async () => {
    const journal = await open()
    let hang = true
    network = (_method, _path, init) =>
      hang ? new Promise((_resolve, reject) => init.signal!.addEventListener('abort', () => reject(new Error('aborted')))) : Promise.resolve(json([entry('a')]))
    const run = journal.load()
    await flushPromises()
    hang = false
    await journal.sync({ afresh: true })
    await run
    expect(journal.lastEnd.value).toBe('done')
    expect(journal.entries.value).toHaveLength(1)
  })

  it('survives a database that gives up while sending', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const journal = await open()
    await journal.load()
    vi.spyOn(journal.store, 'setCopies').mockRejectedValue(new Error('closed'))
    await journal.sync()
    expect(journal.lastEnd.value).toBe('offline')
    expect(journal.syncing.value).toBe(false)
  })
})

describe('useJournalStyles', () => {
  it('offers the journal\'s styles and the catalogue\'s, also without a connection', async () => {
    vi.resetModules()
    vi.doMock('@/composables/useBeerStyles', () => ({ useBeerStyles: () => ({ fetchAllStyles: async () => [{ name: 'Kölsch' }, { name: 'Helles' }] }) }))
    const { useJournalStyles } = await import('@/composables/useJournalStyles')
    const entries = ref([{ ...noFields(), style: 'House ale' }, noFields()])
    const { styles, loadStyles } = useJournalStyles(entries)
    expect(styles.value).toEqual(['House ale'])
    await loadStyles()
    expect(styles.value).toEqual(['Helles', 'House ale', 'Kölsch'])
    expect(useJournalStyles(ref([])).styles.value).toEqual(['Helles', 'Kölsch'])
    localStorage.setItem('hoppybrew-journal-styles', '{broken')
    expect(useJournalStyles(ref([])).styles.value).toEqual([])
    vi.doUnmock('@/composables/useBeerStyles')
  })
})
