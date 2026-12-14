import { describe, expect, it } from 'vitest'
import { nextTick, ref } from 'vue'

import { batchInfoUpdates, toLocalDateInput, useBatchInfoForm } from '@/composables/batchInfoForm'

// The suite runs with TZ=UTC unless told otherwise, where the old UTC-day
// conversion and the local-day one agree. These build their inputs from local
// date parts so they hold in any zone, and one pins the Central European case by
// offset arithmetic rather than by process time zone.
describe('toLocalDateInput', () => {
  it('reads a naive local datetime as that calendar day', () => {
    expect(toLocalDateInput('2026-12-06T00:00:00')).toBe('2026-12-06')
    expect(toLocalDateInput('2026-12-06T23:59:00')).toBe('2026-12-06')
  })

  it('returns a bare date untouched', () => {
    expect(toLocalDateInput('2026-12-06')).toBe('2026-12-06')
  })

  it('gives the local day of an instant, not the UTC day', () => {
    // Local midnight on 6 Dec, expressed as an instant.
    const localMidnight = new Date(2026, 11, 6, 0, 0, 0)
    expect(toLocalDateInput(localMidnight.toISOString())).toBe('2026-12-06')
  })

  it('is empty for nothing and for rubbish', () => {
    expect(toLocalDateInput(null)).toBe('')
    expect(toLocalDateInput(undefined)).toBe('')
    expect(toLocalDateInput('')).toBe('')
    expect(toLocalDateInput('not a date')).toBe('')
  })
})

describe('batchInfoUpdates', () => {
  it('sends only the fields the row can edit', () => {
    const updates = batchInfoUpdates({
      batch_name: 'Harvest Amber',
      batch_number: 34,
      brewer: 'alice',
      brew_date: '2026-12-06',
    })
    expect(updates).toEqual({
      batch_name: 'Harvest Amber',
      batch_number: 34,
      brewer: 'alice',
    })
  })

  it('never sends a brew date, which the row has no input for', () => {
    expect('brew_date' in batchInfoUpdates({
      batch_name: 'x', batch_number: 1, brewer: '', brew_date: '2026-12-05',
    })).toBe(false)
  })
})

describe('useBatchInfoForm: a save elsewhere keeps what is being typed (#628)', () => {
  const saved = (over: Record<string, unknown> = {}) => ({
    id: 7,
    batch_name: 'Citrus IPA',
    batch_number: 3,
    brewer: 'Sam',
    brew_date: '2026-12-06T00:00:00',
    updated_at: '2026-12-12T10:00:00',
    ...over,
  })

  it('leaves a half-typed field alone when the answer to another save arrives', async () => {
    const batch = ref<Record<string, unknown> | null>(saved())
    const form = useBatchInfoForm(batch)

    // The name was saved on leaving its box; the brewer box is being typed in.
    form.value.batch_name = 'Citrus IPA v2'
    form.value.brewer = 'Ale'
    batch.value = saved({ batch_name: 'Citrus IPA v2', updated_at: '2026-12-12T10:01:00' })
    await nextTick()

    expect(form.value.batch_name).toBe('Citrus IPA v2')
    expect(form.value.brewer).toBe('Ale')
  })

  it('takes a field the server changed, and everything for another batch', async () => {
    const batch = ref<Record<string, unknown> | null>(saved())
    const form = useBatchInfoForm(batch)

    batch.value = saved({ brewer: 'Alex' })
    await nextTick()
    expect(form.value.brewer).toBe('Alex')

    form.value.batch_name = 'typed'
    batch.value = saved({ id: 8, batch_name: 'Porter', batch_number: 4, brewer: 'Kim' })
    await nextTick()
    expect(form.value).toMatchObject({ batch_name: 'Porter', batch_number: 4, brewer: 'Kim' })
  })
})
