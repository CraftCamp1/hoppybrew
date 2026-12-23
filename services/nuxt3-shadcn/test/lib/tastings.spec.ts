/** The day of a tasting, and reading what the server sent. */
import { describe, expect, it } from 'vitest'
import { readTastings, tastedAt, tastingDate } from '@/lib/tastings'

const NOW = new Date('2026-12-23T18:05:00Z')

describe('the day of a tasting', () => {
  it('is this moment for today, and only a day for another one', () => {
    expect(tastedAt('2026-12-23', null, NOW)).toBe('2026-12-23T18:05:00.000Z')
    expect(tastedAt('2026-12-01', null, NOW)).toBe('2026-12-01T00:00:00Z')
  })

  it('keeps the time when the day is not changed', () => {
    const before = '2026-12-10T19:30:00Z'
    expect(tastedAt('2026-12-10', before, NOW)).toBe(before)
    expect(tastedAt('2026-12-11', before, NOW)).toBe('2026-12-11T00:00:00Z')
  })

  it('stays unknown when it is left empty', () => {
    expect(tastedAt('', '2026-12-10T19:30:00Z', NOW)).toBeNull()
    expect(tastingDate({ tasted_at: null })).toBe('Date unknown')
    expect(tastingDate({ tasted_at: '2026-12-01T00:00:00Z' })).toBe('1 Dec 2026')
  })
})

describe('readTastings', () => {
  it('fills in what is missing and keeps the order', () => {
    expect(readTastings([{ id: 2 }, { id: 1, rating: 60, notes: 'x', flavours: [{ key: 'soapy' }], tasted_at: '2026-12-01' }])).toEqual([
      { id: 2, tasted_at: null, rating: null, notes: null, flavours: [] },
      { id: 1, tasted_at: '2026-12-01', rating: 60, notes: 'x', flavours: [{ key: 'soapy', strength: null }] },
    ])
    expect(readTastings({ detail: 'no list' })).toEqual([])
  })
})
