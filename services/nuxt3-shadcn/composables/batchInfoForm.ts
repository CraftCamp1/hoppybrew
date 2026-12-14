/**
 * The "Batch Information" row on the planning phase: name, number, brewer.
 *
 * Kept apart from `BatchPlanningPhase.vue` so the two rules below can be
 * tested without mounting a 4,800-line component.
 */

import { ref, watch, type Ref } from 'vue'
import { calendarDay } from './calendarDay'

/**
 * A stored date or datetime -> `YYYY-MM-DD` on the brewer's own calendar.
 *
 * This used to be `new Date(value).toISOString().split('T')[0]`, which is the
 * UTC day. A brew date stored as local midnight (`2026-12-06T00:00:00`) is
 * 23:00 UTC the day before in Central Europe, so it read as 5 December -- and the
 * planning form then saved that back, moving the brew date one day earlier on
 * every save of the batch name, number or brewer.
 */
export function toLocalDateInput(value: string | null | undefined): string {
  // A bare date has no time zone to get wrong; `new Date('2026-12-06')` would
  // read it as UTC midnight and could shift it for a brewer west of Greenwich.
  // An instant is read on the brewer's calendar. The rules -- including the
  // one that keeps a day-only brew date stored as midnight UTC on its day --
  // are `calendarDay`'s (#318).
  return calendarDay(value) ?? ''
}

export interface BatchInfoForm {
  batch_name: string
  batch_number: number
  brewer: string
  brew_date?: string
}

/**
 * What the row sends when one of its inputs loses focus.
 *
 * Only what the row can edit. It has no brew-date input, so it must not send a
 * brew date: echoing back a value the brewer never touched is how a display
 * conversion became a write (see `toLocalDateInput`).
 */
export function batchInfoUpdates(form: BatchInfoForm): Record<string, unknown> {
  return {
    batch_name: form.batch_name,
    batch_number: form.batch_number,
    brewer: form.brewer,
  }
}

/** The fields of a batch the row reads. */
interface BatchInfoSource {
  id?: unknown
  batch_name?: unknown
  batch_number?: unknown
  brewer?: unknown
  brew_date?: unknown
}

/**
 * The row's form, kept in step with the saved batch (#628).
 *
 * Each field follows its own saved value: when the server's answer to a save
 * changes the name, the name box takes it; a box whose saved value did not
 * change is left with whatever is being typed in it. It used to re-fill every
 * box whenever the batch changed at all (its `updated_at` included), so the
 * answer to the name's save wiped the brewer half typed in the next box.
 * Another batch fills every box.
 */
export function useBatchInfoForm(batch: Ref<BatchInfoSource | null | undefined>): Ref<BatchInfoForm> {
  const read = (b: BatchInfoSource | null | undefined): BatchInfoForm => ({
    batch_name: String(b?.batch_name || ''),
    batch_number: Number(b?.batch_number) || 1,
    brewer: String(b?.brewer || ''),
    brew_date: toLocalDateInput(b?.brew_date as string | null | undefined),
  })
  const form = ref<BatchInfoForm>(read(batch.value))

  watch(() => batch.value?.id, () => { form.value = read(batch.value) })
  for (const key of ['batch_name', 'batch_number', 'brewer', 'brew_date'] as const) {
    watch(
      () => read(batch.value)[key],
      (value) => { (form.value as unknown as Record<string, unknown>)[key] = value }
    )
  }
  return form
}
