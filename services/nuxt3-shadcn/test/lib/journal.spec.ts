/** The Tasting Journal's lists, sums, form, queue and photo reading: no network, no storage. */
import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  filterEntries, groupEntries, lastUsed, latestFirst, noFields, readEntry, saysSomething, summarise, verdictOf,
  type JournalFields,
} from '@/lib/journal/entries'
import { changedFields, formOf, readForm, readNumber } from '@/lib/journal/form'
import { newId } from '@/lib/journal/id'
import { PhotoRefused, photoDate, photoFormat, preparePhoto } from '@/lib/journal/photo'
import { isSettled, mergeEntries, newDraft, nextStep, settle, type WaitingPhoto } from '@/lib/journal/queue'
import { isFull } from '@/lib/journal/store'

const drink = (fields: Partial<JournalFields> = {}): JournalFields => ({ ...noFields(), ...fields })
const names = (entries: readonly JournalFields[]) => entries.map((entry) => entry.drink_name)
const flavours = (...keys: string[]) => keys.map((key) => ({ key, strength: null }))
const bytes = (...parts: (string | number[])[]) =>
  new Uint8Array(parts.flatMap((part) => (typeof part === 'string' ? [...part].map((c) => c.charCodeAt(0)) : part)))

describe('entries', () => {
  it('reads an answer, and says when it is not one', () => {
    expect(readEntry('<html>')).toBeNull()
    expect(readEntry({ detail: 'no' })).toBeNull()
    expect(readEntry({ client_id: 'a', drink_name: 'Pils', photos: [{ client_id: 'p', kind: 'label', extra: 1 }], id: 7 })).toEqual({
      ...drink({ drink_name: 'Pils' }), client_id: 'a', photos: [{ client_id: 'p', kind: 'label' }],
    })
    expect(readEntry({ client_id: 'a' })?.photos).toEqual([])
  })

  it('needs a photo, a name or a comment', () => {
    expect(saysSomething(drink({ place: 'Bar', drink_name: ' ' }), 0)).toBe(false)
    expect(saysSomething(drink(), 1)).toBe(true)
    expect(saysSomething(drink({ drink_name: 'Pils' }), 0)).toBe(true)
    expect(saysSomething(drink({ notes: 'Nice' }), 0)).toBe(true)
  })

  it('sorts the latest first and the undated last', () => {
    const list = [drink({ drink_name: 'none' }), drink({ drink_name: 'old', tasted_at: '2026-10-01T00:00:00Z' }), drink({ drink_name: 'new', tasted_at: '2026-10-02T00:00:00Z' })]
    expect(names(latestFirst(list))).toEqual(['new', 'old', 'none'])
  })

  it('finds by every word, whatever the accents, and by answer and flavour', () => {
    const list = [
      drink({ drink_name: 'Kölsch', place: 'Harbour bar', drink_again: 'yes', flavours: flavours('orange') }),
      drink({ drink_name: 'Porter', trip: 'Autumn', drink_again: 'no' }),
      drink({ drink_name: 'Pils' }),
    ]
    const find = (filter: object) => names(filterEntries(list, { search: '', again: 'all', flavour: 'all', ...filter }))
    expect(find({ search: 'bar KOLSCH' })).toEqual(['Kölsch'])
    expect(find({ search: 'orange' })).toEqual(['Kölsch'])
    expect(find({ search: 'kolsch autumn' })).toEqual([])
    expect(find({ again: 'no' })).toEqual(['Porter'])
    expect(find({ again: 'unsaid' })).toEqual(['Pils'])
    expect(find({ flavour: 'orange' })).toEqual(['Kölsch'])
    expect(find({})).toHaveLength(3)
  })

  it('offers the last names used, each once', () => {
    const list = ['A', 'B', 'A', null, 'C', 'D'].map((trip, i) => drink({ trip, tasted_at: `2026-10-0${9 - i}T10:00:00Z` }))
    expect(lastUsed(list, 'trip')).toEqual(['A', 'B', 'C'])
    expect(lastUsed(list, 'place')).toEqual([])
  })

  it('groups by trip where its latest drink is, then by day', () => {
    const list = [
      drink({ drink_name: '1', tasted_at: '2026-10-05T12:00:00Z' }),
      drink({ drink_name: '2', tasted_at: '2026-10-04T12:00:00Z', trip: 'T' }),
      drink({ drink_name: '3', tasted_at: '2026-10-03T12:00:00Z' }),
      drink({ drink_name: '4', tasted_at: '2026-10-02T12:00:00Z', trip: 'T' }),
      drink({ drink_name: '5' }),
    ]
    const groups = groupEntries(list).map(({ trip, count, days }) => [trip, count, days.map(({ day, entries }) => [day, names(entries).join()])])
    expect(groups).toEqual([
      [null, 1, [['2026-10-05', '1']]],
      ['T', 2, [['2026-10-04', '2'], ['2026-10-02', '4']]],
      [null, 2, [['2026-10-03', '3'], [null, '5']]],
    ])
  })

  it('takes their word before the rating', () => {
    expect(verdictOf(drink({ drink_again: 'no', rating: 95 }))).toBe('disliked')
    expect(verdictOf(drink({ drink_again: 'maybe', rating: 95 }))).toBeNull()
    expect(verdictOf(drink({ rating: 70 }))).toBe('liked')
    expect(verdictOf(drink({ rating: 41 }))).toBeNull()
    expect(verdictOf(drink({ rating: 40 }))).toBe('disliked')
    expect(verdictOf(drink())).toBeNull()
  })

  it('sums a trip up', () => {
    const list = [
      drink({ drink_name: 'a', rating: 80, brewery: 'Örn', flavours: flavours('orange', 'soapy'), tasted_at: '2026-10-02T12:00:00Z' }),
      drink({ drink_name: 'b', rating: 90, brewery: 'orn', flavours: flavours('orange'), tasted_at: '2026-10-04T12:00:00Z' }),
      drink({ drink_name: 'c', drink_again: 'no', flavours: flavours('soapy') }),
    ]
    const sum = summarise(list)
    expect(sum).toMatchObject({ drinks: 3, breweries: 1, days: 2, from: '2026-10-02', to: '2026-10-04', liked: 2, disliked: 1 })
    expect(names(sum.favourites)).toEqual(['b', 'a'])
    expect(sum.likedFlavours).toEqual([{ key: 'orange', count: 2 }, { key: 'soapy', count: 1 }])
    expect(sum.dislikedFlavours).toEqual([{ key: 'soapy', count: 1 }])
    expect(summarise([])).toMatchObject({ drinks: 0, from: null, to: null, favourites: [] })
  })
})

describe('the form', () => {
  it('gives back what it was given', () => {
    const entry = drink({ tasted_at: '2026-10-05T19:30:00.000Z', abv: 4.9, rating: 81, drink_name: 'Pils', drink_again: 'maybe', flavours: flavours('orange') })
    const { fields, problems } = readForm(formOf(entry), entry.tasted_at)
    expect(fields).toEqual(entry)
    expect(problems).toEqual({})
    expect(changedFields(fields, entry)).toEqual({})
  })

  it.each([
    ['abv', '4,9 %', 4.9], ['abv', ' ', null], ['abv', '101', undefined], ['abv', '-1', undefined],
    ['ibu', '35', 35], ['rating', '81', 81], ['rating', '81.5', undefined], ['rating', '0', undefined], ['rating', 'good', undefined],
  ] as const)('reads %s "%s" as %s', (box, typed, value) => expect(readNumber(box, typed)).toBe(value))

  it('leaves a number that cannot be right out, and says why', () => {
    const { fields, problems } = readForm({ ...formOf(drink()), rating: '200', drink_name: ' Pils ' }, null)
    expect(problems).toEqual({ rating: 'A whole number from 1 to 100.' })
    expect('rating' in fields).toBe(false)
    expect(changedFields(fields, drink())).toEqual({ drink_name: 'Pils' })
  })
})

describe('the queue', () => {
  const photo = (id: string, fields: Partial<WaitingPhoto> = {}): WaitingPhoto =>
    ({ id, entry: 'e', owner: 1, kind: 'other', thumb: new ArrayBuffer(1), at: 1, problem: null, ...fields })
  const draft = (fields: object = {}) => ({ ...newDraft(1, 'e', 5), ...fields })

  it('makes a new entry with its first photo, in one request', () => {
    const step = nextStep({ draft: draft({ isNew: true, changes: { trip: 'T' } }), photos: [photo('late', { at: 2 }), photo('first')] })
    expect(step).toMatchObject({ do: 'photo', photo: { id: 'first' }, fields: { trip: 'T' } })
  })

  it('goes from adding to taking away', () => {
    const work = { draft: draft({ changes: { notes: 'x' }, kinds: { p: 'label' }, removed: ['q'] }), photos: [photo('n')] }
    expect(nextStep(work)).toMatchObject({ do: 'photo', fields: null })
    work.photos = [photo('n', { problem: 'no' })]
    expect(nextStep(work)).toEqual({ do: 'change', fields: { notes: 'x' } })
    work.draft.changes = {}
    expect(nextStep(work)).toEqual({ do: 'kind', id: 'p', kind: 'label' })
    work.draft.kinds = {}
    expect(nextStep(work)).toEqual({ do: 'remove-photo', id: 'q' })
    work.draft.removed = []
    expect(nextStep(work)).toBeNull()
  })

  it('sends no empty entry, nothing refused, and only the delete of a deleted one', () => {
    expect(nextStep({ draft: draft({ isNew: true, changes: { trip: 'T' } }), photos: [] })).toBeNull()
    expect(nextStep({ draft: draft({ isNew: true, changes: { notes: 'x' } }), photos: [] })).toMatchObject({ do: 'create' })
    expect(nextStep({ draft: draft({ problem: 'no', changes: { notes: 'x' } }), photos: [] })).toBeNull()
    expect(nextStep({ draft: draft({ deleted: true, changes: { notes: 'x' } }), photos: [] })).toEqual({ do: 'delete' })
  })

  it('keeps what was typed while it was being sent', () => {
    const one = draft({ changes: { notes: 'longer', trip: 'T' } })
    settle(one, { notes: 'long', trip: 'T' })
    expect(one.changes).toEqual({ notes: 'longer' })
    expect(isSettled({ draft: one, photos: [] })).toBe(false)
    expect(isSettled({ draft: draft(), photos: [] })).toBe(true)
  })

  it('shows the server\'s list with everything that waits on top', () => {
    const copy = (id: string, fields = {}) => ({ ...drink(fields), client_id: id, photos: [{ client_id: 'p1', kind: 'other' as const }, { client_id: 'p2', kind: 'other' as const }] })
    const shown = mergeEntries(
      [copy('e', { drink_name: 'Old' }), copy('gone'), copy('same', { drink_name: 'Same' })],
      [
        draft({ changes: { drink_name: 'New name' }, kinds: { p1: 'label' }, removed: ['p2'] }),
        { ...newDraft(1, 'gone'), deleted: true },
        { ...newDraft(1, 'new'), isNew: true, changes: { drink_name: 'Fresh', tasted_at: '2026-10-05T12:00:00Z' } },
      ],
      [photo('w', { problem: 'too large' })]
    )
    expect(shown.map(({ id, drink_name, waiting, problem }) => [id, drink_name, waiting, problem])).toEqual([
      ['new', 'Fresh', true, null], ['e', 'New name', true, 'too large'], ['same', 'Same', false, null],
    ])
    expect(shown[1].photos.map(({ id, kind }) => [id, kind])).toEqual([['p1', 'label'], ['w', 'other']])
  })

  it('shows a photo once whose upload arrived without an answer', () => {
    const [entry] = mergeEntries([{ ...drink(), client_id: 'e', photos: [{ client_id: 'w', kind: 'other' }] }], [draft()], [photo('w')])
    expect(entry.photos).toHaveLength(1)
    expect(entry.photos[0].thumb).not.toBeNull()
  })
})

describe('a photo', () => {
  /** A TIFF block with the date it was taken, and the time zone when given. */
  function exif(date: string, zone?: string, little = true) {
    const view = new DataView(new ArrayBuffer(160))
    const order = little ? 0x4949 : 0x4d4d
    view.setUint16(0, order)
    view.setUint16(2, 42, little)
    view.setUint32(4, 8, little)
    const field = (at: number, tag: number, type: number, count: number, value: number) => {
      view.setUint16(at, tag, little)
      view.setUint16(at + 2, type, little)
      view.setUint32(at + 4, count, little)
      view.setUint32(at + 8, value, little)
    }
    const text = (at: number, value: string) => [...value].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)))
    view.setUint16(8, 1, little)
    field(10, 0x8769, 4, 1, 30)
    view.setUint16(30, zone ? 2 : 1, little)
    field(32, 0x9003, 2, 20, 80)
    text(80, date)
    if (zone) {
      field(44, 0x9011, 2, 7, 110)
      text(110, zone)
    }
    return bytes([0xff, 0xd8, 0xff, 0xe1, 0, 0], 'Exif', [0, 0], [...new Uint8Array(view.buffer)])
  }
  const NOW = Date.parse('2026-12-01T00:00:00Z')

  it('says when it was taken, with or without a time zone, in either byte order', () => {
    expect(photoDate(exif('2026:10:12 18:30:00', '+02:00'), NOW)).toBe('2026-10-12T16:30:00.000Z')
    expect(photoDate(exif('2026:10:12 18:30:00', '+02:00', false), NOW)).toBe('2026-10-12T16:30:00.000Z')
    expect(photoDate(exif('2026:10:12 18:30:00'), NOW)).toBe(new Date('2026-10-12T18:30:00').toISOString())
  })

  it('believes no clock that was never set, no future, and no broken block', () => {
    expect(photoDate(exif('1970:01:01 00:00:00'), NOW)).toBeNull()
    expect(photoDate(exif('2027:10:12 18:30:00'), NOW)).toBeNull()
    expect(photoDate(exif('0000:00:00 00:00:00'), NOW)).toBeNull()
    expect(photoDate(exif('2026:10:12 18:30:00').subarray(0, 40), NOW)).toBeNull()
    expect(photoDate(bytes('No Exif here, Exif', [0, 0], 'neither'), NOW)).toBeNull()
  })

  it('goes by the first bytes, not by the name', () => {
    expect(photoFormat(bytes([0xff, 0xd8, 0xff]))).toBe('jpeg')
    expect(photoFormat(bytes([0x89], 'PNG'))).toBe('png')
    expect(photoFormat(bytes('RIFF1234WEBP'))).toBe('webp')
    expect(photoFormat(bytes([0, 0, 0, 24], 'ftypheic'))).toBe('heic')
    expect(photoFormat(bytes('<html>'))).toBeNull()
  })

  afterEach(() => vi.unstubAllGlobals())

  it('is refused in plain words', async () => {
    const file = (content: BlobPart) => ({ arrayBuffer: async () => content, lastModified: 0 }) as unknown as File
    URL.createObjectURL ??= () => 'blob:x'
    URL.revokeObjectURL ??= () => {}
    vi.stubGlobal('createImageBitmap', async () => { throw new Error('cannot') })
    vi.stubGlobal('Image', class { decode = async () => { throw new Error('cannot') } })
    await expect(preparePhoto(file(bytes('hello').buffer))).rejects.toThrow('This file is not a photo.')
    await expect(preparePhoto(file(bytes([0, 0, 0, 24], 'ftypheic').buffer))).rejects.toThrow('HEIC format')
    await expect(preparePhoto(file(bytes([0xff, 0xd8, 0xff]).buffer))).rejects.toThrow('damaged or incomplete')
    const lost = { arrayBuffer: async () => { throw new Error('gone') } } as unknown as File
    await expect(preparePhoto(lost)).rejects.toBeInstanceOf(PhotoRefused)
  })

  it('is refused when there is no memory to draw it, and let go of', async () => {
    const close = vi.fn()
    vi.stubGlobal('createImageBitmap', async () => ({ width: 4000, height: 3000, close }))
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
    const file = { arrayBuffer: async () => bytes([0xff, 0xd8, 0xff]).buffer, lastModified: 0 } as unknown as File
    await expect(preparePhoto(file)).rejects.toThrow('too little memory')
    expect(close).toHaveBeenCalled()
  })
})

describe('small things', () => {
  it('makes a UUID on a plain http address too', () => {
    vi.stubGlobal('crypto', { getRandomValues: (array: Uint8Array) => array.fill(255) })
    expect(newId()).toBe('ffffffff-ffff-4fff-bfff-ffffffffffff')
    vi.unstubAllGlobals()
  })

  it('knows a full phone when it sees one', () => {
    expect(isFull(new DOMException('x', 'QuotaExceededError'))).toBe(true)
    expect(isFull(new Error('nothing'))).toBe(false)
  })
})
