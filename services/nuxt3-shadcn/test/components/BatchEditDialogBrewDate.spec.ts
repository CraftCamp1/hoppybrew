/**
 * The brew date in the "Edit Batch" dialog is the brewer's own clock.
 *
 * The box is an `<input type="datetime-local">`, which shows and returns local
 * wall-clock time. It was filled from `toISOString()`, the UTC clock: in
 * Central Europe a 09:00 brew read 08:00, and Save sent that hour back as if it
 * were local -- so every save of the dialog, even one that only renamed the
 * batch, moved the brew date an hour earlier (two in summer).
 *
 * The API returns `brew_date` without an offset ("2026-12-06T09:00:00"), and
 * every page reads it as local time; the box now agrees with them.
 *
 * The whole file runs in Europe/Berlin. In UTC the two clocks agree and
 * every assertion here would pass against the broken code, so the first test
 * checks that the zone really took effect.
 */
import { describe, expect, it, vi } from 'vitest'
import { asBatch } from '../utils/batchFixture'
import { mount } from '@vue/test-utils'

import BatchEditDialog from '@/components/batch/BatchEditDialog.vue'

const ORIGINAL_TZ = process.env.TZ
process.env.TZ = 'Europe/Berlin'

// The dialog renders in place (no portal), so the form can be read and filled.
vi.mock('@/components/ui/dialog', () => {
  const pass = { template: '<div><slot /></div>' }
  return {
    Dialog: pass,
    DialogContent: pass,
    DialogDescription: pass,
    DialogFooter: pass,
    DialogHeader: pass,
    DialogTitle: pass,
  }
})

const BATCH = {
  id: 34,
  batch_name: 'Winter Porter',
  brewer: 'Alice',
  batch_size: 23,
  // What the API sends: the stored wall-clock time, seconds and all, no offset.
  brew_date: '2026-12-06T09:00:42',
}

const mountDialog = (batch: Record<string, unknown> = BATCH) =>
  mount(BatchEditDialog, { props: { open: true, batch: asBatch(batch) } })

const dateBox = (wrapper: ReturnType<typeof mountDialog>) =>
  wrapper.get('input[type="datetime-local"]')
const save = async (wrapper: ReturnType<typeof mountDialog>) => {
  const button = wrapper.findAll('button').find((b) => b.text() === 'Save')!
  await button.trigger('click')
  return wrapper.emitted('save')!.at(-1)![0] as Record<string, unknown>
}

describe('the edit batch dialog keeps the brew date in local time', () => {
  it('runs in a zone where local time and UTC differ', () => {
    expect(new Date('2026-12-06T09:00:42').toISOString()).toBe(
      '2026-12-06T08:00:42.000Z'
    )
  })

  it('shows the brew date at its local time, not an hour early', () => {
    const wrapper = mountDialog()
    expect((dateBox(wrapper).element as HTMLInputElement).value).toBe(
      '2026-12-06T09:00'
    )
  })

  it('shows a summer brew date at its local time too (UTC+2)', () => {
    const wrapper = mountDialog({ ...BATCH, brew_date: '2026-07-04T10:30:00' })
    expect((dateBox(wrapper).element as HTMLInputElement).value).toBe(
      '2026-07-04T10:30'
    )
  })

  it('shows an instant that carries an offset at the local time it means', () => {
    // 08:15 UTC is 09:15 in Berlin in December.
    const wrapper = mountDialog({ ...BATCH, brew_date: '2026-12-06T08:15:00Z' })
    expect((dateBox(wrapper).element as HTMLInputElement).value).toBe(
      '2026-12-06T09:15'
    )
  })

  it('does not send the brew date when only the name was changed', async () => {
    const wrapper = mountDialog()
    await wrapper.findAll('input')[0].setValue('Winter Porter II')

    const sent = await save(wrapper)
    expect(sent).toEqual({
      batch_name: 'Winter Porter II',
      brewer: 'Alice',
      batch_size: 23,
    })
    // The stored 09:00:42 is neither moved nor rounded to the minute.
    expect(sent).not.toHaveProperty('brew_date')
  })

  it('sends a changed brew date as the local time that was typed', async () => {
    const wrapper = mountDialog()
    await dateBox(wrapper).setValue('2026-12-07T14:30')

    const sent = await save(wrapper)
    expect(sent.brew_date).toBe('2026-12-07T14:30')
  })

  it('does not send an emptied brew date (the column is NOT NULL)', async () => {
    const wrapper = mountDialog()
    await dateBox(wrapper).setValue('')

    expect(await save(wrapper)).not.toHaveProperty('brew_date')
  })

  it('follows the batch when it is reloaded after a save', async () => {
    const wrapper = mountDialog()
    await wrapper.setProps({
      batch: asBatch({ ...BATCH, brew_date: '2026-12-07T14:30:00' }),
    })
    expect((dateBox(wrapper).element as HTMLInputElement).value).toBe(
      '2026-12-07T14:30'
    )
    expect(await save(wrapper)).not.toHaveProperty('brew_date')
  })

  it('leaves the process zone as it found it', () => {
    if (ORIGINAL_TZ === undefined) delete process.env.TZ
    else process.env.TZ = ORIGINAL_TZ
    expect(process.env.TZ).toBe(ORIGINAL_TZ)
  })
})
