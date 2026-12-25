import { describe, expect, it } from 'vitest'
import { recordRows, recordTotal, recordYears, type RecordBatch } from '@/lib/brewRecord'

const now = new Date('2026-12-25T12:00:00Z')
const batch = (id: number, over: Partial<RecordBatch> = {}): RecordBatch => ({
  id, batch_name: `Batch ${id}`, status: 'complete', brew_date: '2026-03-01T00:00:00Z', batch_size: 20, beverage_type: 'beer', ...over,
})

describe('the yearly record', () => {
  it('takes the packaged litres, then the fermenter, then the planned size, and says so', () => {
    const rows = recordRows([
      batch(1, { packaged_volume_l: 18.5, fermenter_volume_l: 20.5 }),
      batch(2, { fermenter_volume_l: 19.4 }),
      batch(3),
      batch(4, { packaged_volume_l: 0 }),
    ], 2026, now)
    expect(rows.map((row) => [row.litres, row.planned])).toEqual([[18.5, false], [19.4, false], [20, true], [20, true]])
    expect(recordTotal(rows)).toBe(77.9)
  })

  it('leaves out what was not brewed: in planning, or on a day to come', () => {
    const rows = recordRows([
      batch(1, { status: 'planning' }),
      batch(2, { brew_date: '2026-12-31T00:00:00Z' }),
      batch(3, { brew_date: null }),
      batch(4, { status: 'archived' }),
    ], 2026, now)
    expect(rows.map((row) => row.id)).toEqual([4])
  })

  it('puts a batch in the year of the day the app shows, oldest first', () => {
    const batches = [
      batch(1, { brew_date: '2026-01-01T00:00:00Z' }),
      batch(2, { brew_date: '2025-12-31T00:00:00Z' }),
      batch(3, { brew_date: '2025-02-10' }),
    ]
    expect(recordYears(batches, now)).toEqual([2026, 2025])
    expect(recordRows(batches, 2025, now).map((row) => row.id)).toEqual([3, 2])
    expect(recordRows(batches, 2026, now).map((row) => row.id)).toEqual([1])
  })

  it('offers this year when nothing was brewed yet', () => {
    expect(recordYears([], now)).toEqual([2026])
    expect(recordTotal([])).toBe(0)
  })
})
