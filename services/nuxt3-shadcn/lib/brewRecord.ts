/**
 * The yearly record: what was brewed in one year, in litres, to print and keep.
 *
 * The litres are what is known best of a batch: what was packaged, else what
 * went into the fermenter, else the planned size, which the sheet marks. A
 * batch in planning was not brewed, so it is not in it; an archived one is.
 */
import { isDayOnly } from '@/lib/dates'
import { beverageTypeOf, type BeverageType } from '@/lib/beverageTypes'

export interface RecordBatch {
  id: number | string
  batch_name: string
  status: string
  brew_date?: string | null
  batch_size?: number | null
  fermenter_volume_l?: number | null
  packaged_volume_l?: number | null
  beverage_type?: unknown
}

export interface RecordRow {
  id: number | string
  name: string
  brewedOn: string
  type: BeverageType
  litres: number
  /** The planned size: nothing was measured. */
  planned: boolean
}

/** The year of the day the app shows for `value`. */
const yearOf = (value: string): number =>
  isDayOnly(value) ? Number(value.trim().slice(0, 4)) : new Date(value).getFullYear()

const known = (litres: number | null | undefined): litres is number =>
  typeof litres === 'number' && Number.isFinite(litres) && litres > 0

const brewed = (batch: RecordBatch, now: Date): batch is RecordBatch & { brew_date: string } =>
  batch.status !== 'planning' && !!batch.brew_date && new Date(batch.brew_date).getTime() <= now.getTime()

/** The years with something brewed, newest first; this year when there are none. */
export function recordYears(batches: readonly RecordBatch[], now = new Date()): number[] {
  const years = new Set(batches.filter((batch) => brewed(batch, now)).map((batch) => yearOf(batch.brew_date!)))
  return years.size ? [...years].sort((a, b) => b - a) : [now.getFullYear()]
}

/** The rows of one year, oldest first. */
export function recordRows(batches: readonly RecordBatch[], year: number, now = new Date()): RecordRow[] {
  return batches
    .filter((batch) => brewed(batch, now) && yearOf(batch.brew_date) === year)
    .map((batch) => {
      const measured = [batch.packaged_volume_l, batch.fermenter_volume_l].find(known)
      return {
        id: batch.id,
        name: batch.batch_name,
        brewedOn: batch.brew_date!,
        type: beverageTypeOf(batch.beverage_type),
        litres: measured ?? (known(batch.batch_size) ? batch.batch_size : 0),
        planned: measured === undefined,
      }
    })
    .sort((a, b) => new Date(a.brewedOn).getTime() - new Date(b.brewedOn).getTime() || Number(a.id) - Number(b.id))
}

/** Added in tenths, so 18.5 + 18.4 does not end in 0000001. */
export const recordTotal = (rows: readonly RecordRow[]): number =>
  Math.round(rows.reduce((sum, row) => sum + row.litres * 10, 0)) / 10
