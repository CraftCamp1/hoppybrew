/** The list of a batch's tastings: what is open, who may edit, what is said when there is none. */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import BatchTastings from '@/components/batch/BatchTastings.vue'
import { specGlobals } from '../utils/specGlobals'

const LATEST = { id: 3, tasted_at: '2026-12-15T18:00:00Z', rating: 86, notes: 'Crisp now.', flavours: [{ key: 'orange', strength: 2 }, { key: 'soapy', strength: null }] }
const EARLIER = { id: 2, tasted_at: '2026-12-01T00:00:00Z', rating: 61, notes: 'Too young.', flavours: [{ key: 'green-apple', strength: 3 }] }
const UNDATED = { id: 1, tasted_at: null, rating: null, notes: 'Long ago.', flavours: [] }

async function show(tastings: unknown[], props = {}) {
  specGlobals.fetch = vi.fn(async () => ({ ok: true, status: 200, statusText: '', json: async () => tastings }))
  const wrapper = mount(BatchTastings, {
    props: { batchId: 7, canEdit: true, ...props },
    slots: { empty: '<p data-testid="empty">None yet</p>' },
    global: {
      stubs: {
        Icon: true,
        BatchTasteSheet: { props: ['open', 'tasting', 'batchId'], template: '<div data-testid="sheet" />' },
        FlavourCardDialog: true,
      },
    },
  })
  const before = wrapper.find('[data-testid="empty"]').exists()
  await flushPromises()
  const item = (id: number) => wrapper.get(`[data-testid="tasting-${id}"]`)
  const sheet = () => wrapper.findComponent('[data-testid="sheet"]') as any
  return { wrapper, before, item, sheet }
}

beforeEach(() => specGlobals.clearNuxtState?.())

describe('BatchTastings', () => {
  it('opens the latest and keeps the others to a line', async () => {
    const { item } = await show([LATEST, EARLIER, UNDATED])
    const latest = item(3).text()
    for (const part of ['15 Dec 2026', '86 / 100', 'Orange', 'clear', 'Crisp now.']) expect(latest).toContain(part)
    // The fault says so in words, not only with an icon.
    expect(item(3).get('[data-testid="flavour-chip-soapy"]').text()).toContain('A fault')
    expect(item(2).text()).toContain('Green apple (strong)')
    expect(item(2).text()).not.toContain('Too young.')
    // No flavours: the note is the line. No rating: none, never 0.
    expect(item(1).text()).toBe('Date unknownLong ago.')
  })

  it('opens and closes one with a tap', async () => {
    const { item } = await show([LATEST, EARLIER])
    const button = item(2).get('[data-testid="tasting-toggle"]')
    expect(button.attributes('aria-expanded')).toBe('false')
    await button.trigger('click')
    expect(item(2).text()).toContain('Too young.')
    expect(item(3).text()).toContain('Crisp now.')
    await button.trigger('click')
    expect(button.attributes('aria-expanded')).toBe('false')
  })

  it('shows a few, and the rest when asked', async () => {
    const many = Array.from({ length: 6 }, (_, i) => ({ ...EARLIER, id: 20 - i }))
    const { wrapper } = await show(many)
    expect(wrapper.findAll('li[data-testid^="tasting-"]')).toHaveLength(4)
    const more = wrapper.get('[data-testid="all-tastings"]')
    expect(more.text()).toBe('Show all 6')
    await more.trigger('click')
    expect(wrapper.findAll('li[data-testid^="tasting-"]')).toHaveLength(6)
    expect(wrapper.find('[data-testid="all-tastings"]').exists()).toBe(false)
  })

  it('says there is none only once that is known', async () => {
    const { wrapper, before } = await show([])
    expect(before).toBe(false)
    expect(wrapper.find('[data-testid="empty"]').exists()).toBe(true)
  })

  it('opens the sheet empty to add one, and with the tasting to edit it', async () => {
    const { wrapper, item, sheet } = await show([LATEST, EARLIER])
    await wrapper.get('[data-testid="add-tasting"]').trigger('click')
    expect(sheet().props()).toMatchObject({ open: true, tasting: null, batchId: 7 })
    await item(3).get('[data-testid="edit-tasting"]').trigger('click')
    expect(sheet().props('tasting').id).toBe(3)
    sheet().vm.$emit('saved')
    expect(wrapper.emitted('changed')).toHaveLength(1)
  })

  it('gives a viewer the list and no buttons', async () => {
    const { wrapper } = await show([LATEST], { canEdit: false })
    expect(wrapper.text()).toContain('Crisp now.')
    expect(wrapper.find('[data-testid="add-tasting"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="edit-tasting"]').exists()).toBe(false)
  })
})
