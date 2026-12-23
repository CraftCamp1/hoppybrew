/** What was read on a photo, next to an entry. */
import { describe, expect, it } from 'vitest'
import { noFields, type JournalEntry, type JournalPhoto } from '@/lib/journal/entries'
import { formOf } from '@/lib/journal/form'
import { fillsIn, readingLine, readReading, suggestionsFor, toRead, uploadedPhotos } from '@/lib/journal/reading'

const photo = (id: string, more: Partial<JournalPhoto> = {}): JournalPhoto => ({ id, kind: 'label', thumb: null, problem: null, ...more })
const drink = (id: string, more: Partial<JournalEntry> = {}): JournalEntry => ({ ...noFields(), id, photos: [], waiting: false, problem: null, ...more })

describe('readReading', () => {
  it.each([[null], [[]], ['x'], [{ drinks: 'x' }]])('is nothing when the answer is %j', (sent) => {
    expect(readReading(sent)).toEqual({ drinks: [], more: false })
  })

  it('takes the fields of a label and nothing else', () => {
    const sent = { drinks: [{ fields: { drink_name: 'Pils', abv: 4.9, rating: 90, comment: 'Good', hops: null }, label_says: ['citrus', 3] }, null], more: true }
    expect(readReading(sent)).toEqual({
      drinks: [{ fields: { drink_name: 'Pils', abv: 4.9 }, label_says: ['citrus'] }, { fields: {}, label_says: [] }], more: true,
    })
  })
})

it('puts what was read next to what is there', () => {
  const form = formOf({ ...noFields(), drink_name: 'pils ', brewery: 'Harbour', abv: 5 })
  const rows = suggestionsFor({ drink_name: 'Pils', brewery: 'Station', abv: 5, ibu: 30 }, form)
  expect(rows.map(({ name, value, now, same }) => [name, value, now, same])).toEqual([
    ['drink_name', 'Pils', 'pils', true],
    ['brewery', 'Station', 'Harbour', false],
    ['abv', '5', '5', true],
    ['ibu', '30', '', false],
  ])
})

it('fills in only what is empty', () => {
  expect(fillsIn({ drink_name: 'Pils', brewery: 'Station', abv: 0 }, { ...noFields(), brewery: 'Harbour' })).toEqual({ drink_name: 'Pils', abv: 0 })
})

it('says a drink in a line', () => {
  expect(readingLine({ drink_name: 'Pils', brewery: 'Harbour', abv: 4.9 })).toBe('Harbour · 4.9 %')
  expect(readingLine({ drink_name: 'Pils' })).toBe('')
})

it('reads the label first, and only what is on the server', () => {
  const photos = [photo('list', { kind: 'tap_list' }), photo('new', { thumb: new ArrayBuffer(1) }), photo('bottle', { kind: 'bottle' }), photo('label')]
  expect(uploadedPhotos(photos).map(({ id }) => id)).toEqual(['label', 'bottle', 'list'])
})

it('finds the drinks with a photo and no name', () => {
  const entries = [
    drink('a', { photos: [photo('a1')] }), drink('named', { drink_name: 'Pils', photos: [photo('n1')] }), drink('bare'),
    drink('list', { photos: [photo('l1', { kind: 'tap_list' })] }), drink('waits', { photos: [photo('w1', { thumb: new ArrayBuffer(1) })] }),
  ]
  expect(toRead(entries).map(({ entry, photo: { id } }) => [entry.id, id])).toEqual([['a', 'a1']])
})
