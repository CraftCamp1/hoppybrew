/**
 * The Notes view (0076): every note on the timeline, compact, filterable by
 * fermenter and kind, each with edit and delete.
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'

import BatchAnnotationsList from '@/components/batch/BatchAnnotationsList.vue'
import type { BatchAnnotation } from '@/composables/batchAnnotations'

const note = (over: Partial<BatchAnnotation>): BatchAnnotation => ({
  id: 1,
  batch_id: 34,
  starts_at: '2026-12-07T17:45:00Z',
  ends_at: null,
  device_id: null,
  device_name: null,
  kind: 'observation',
  title: 'Note',
  body: null,
  source: 'user',
  system_key: null,
  ...over,
})

const NOTES = [
  note({ id: 1, title: 'Pitched', kind: 'auto', source: 'system', system_key: 'pitch' }),
  note({ id: 2, title: 'Heat belt on', kind: 'setup', device_id: 1, device_name: 'iSpindel 1 · FermZilla A', starts_at: '2026-12-07T18:45:00Z', body: 'A at 17.4 °C' }),
  note({ id: 3, title: 'Temperature jump', kind: 'problem', device_id: 2, starts_at: '2026-12-07T17:16:00Z', ends_at: '2026-12-07T17:40:00Z' }),
]

const mountList = (notes = NOTES) =>
  mount(BatchAnnotationsList, {
    props: {
      notes,
      colors: { 'device-1': '#f47230', 'device-2': '#257de0' },
      deviceNames: { '1': 'iSpindel 1 · FermZilla A', '2': 'iSpindel 2 · FermZilla B' },
    },
    global: { stubs: { Icon: true } },
  })

const titles = (wrapper: ReturnType<typeof mountList>) =>
  wrapper.findAll('[data-testid="note-row-title"]').map((el) => el.text())

describe('BatchAnnotationsList', () => {
  it('lists every note with its kind, fermenter, text and colour', () => {
    const wrapper = mountList()
    expect(titles(wrapper)).toEqual(['Pitched', 'Heat belt on', 'Temperature jump'])
    const belt = wrapper.get('[data-testid="note-row-2"]')
    expect(belt.text()).toContain('Setup')
    expect(belt.text()).toContain('iSpindel 1 · FermZilla A')
    expect(belt.text()).toContain('A at 17.4 °C')
    expect(belt.find('span[aria-hidden="true"]').attributes('style')).toContain('background-color')
    // A whole-batch note says so; a fermenter without a device_name falls back to the names map.
    expect(wrapper.get('[data-testid="note-row-1"]').text()).toContain('Whole batch')
    expect(wrapper.get('[data-testid="note-row-3"]').text()).toContain('iSpindel 2 · FermZilla B')
  })

  it('filters by fermenter and by kind', async () => {
    const wrapper = mountList()
    await wrapper.get('[data-testid="notes-fermenter-filter"]').setValue('device-2')
    expect(titles(wrapper)).toEqual(['Temperature jump'])
    await wrapper.get('[data-testid="notes-fermenter-filter"]').setValue('batch')
    expect(titles(wrapper)).toEqual(['Pitched'])
    await wrapper.get('[data-testid="notes-fermenter-filter"]').setValue('all')
    await wrapper.get('[data-testid="notes-kind-filter"]').setValue('setup')
    expect(titles(wrapper)).toEqual(['Heat belt on'])
  })

  it('edits, deletes and adds through events', async () => {
    const wrapper = mountList()
    await wrapper.get('[data-testid="note-row-2"] [data-testid="note-edit"]').trigger('click')
    await wrapper.get('[data-testid="note-row-3"] [data-testid="note-remove"]').trigger('click')
    await wrapper.get('[data-testid="notes-add"]').trigger('click')
    expect(wrapper.emitted('edit')![0][0]).toMatchObject({ id: 2 })
    expect(wrapper.emitted('delete')![0][0]).toMatchObject({ id: 3 })
    expect(wrapper.emitted('add')).toHaveLength(1)
  })

  it('says how to add the first note', () => {
    const wrapper = mountList([])
    expect(wrapper.get('[data-testid="notes-empty"]').text()).toContain('Click the chart')
  })
})
