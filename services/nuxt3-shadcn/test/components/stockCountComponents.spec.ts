/**
 * The stock count's pieces (#66), split out of pages/inventory/count.vue:
 * what each shows from its props and which events it sends up to the page.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import { buildStockCountRow, stockCountProgress, type StockCountRow } from '@/composables/stockCount'
import type { StockItem } from '@/composables/useInventoryLedger'
import StockCountDone from '@/components/inventory/count/StockCountDone.vue'
import StockCountEmpty from '@/components/inventory/count/StockCountEmpty.vue'
import StockCountFilterBar from '@/components/inventory/count/StockCountFilterBar.vue'
import StockCountNotices from '@/components/inventory/count/StockCountNotices.vue'
import StockCountResumeCard from '@/components/inventory/count/StockCountResumeCard.vue'
import StockCountReview from '@/components/inventory/count/StockCountReview.vue'
import StockCountRowView from '@/components/inventory/count/StockCountRow.vue'
import StockCountSaveBar from '@/components/inventory/count/StockCountSaveBar.vue'

const global = { stubs: { Icon: true, NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } }

const stock = (id: number, name: string, current_stock: number, unit = 'kg'): StockItem =>
  ({ id, name, category: 'fermentable', default_unit: unit, current_stock, is_active: true, created_at: '', updated_at: '' }) as StockItem

const row = (raw?: string, onHand = 25): StockCountRow => buildStockCountRow(stock(1, 'Pilsner Malt', onHand), raw)

describe('StockCountRow', () => {
  it('shows what the app says and how the count changes it', () => {
    const wrapper = mount(StockCountRowView, { props: { row: row('24') }, global })
    expect(wrapper.find('[data-testid="count-on-hand"]').text()).toBe('25 kg')
    expect(wrapper.find('[data-testid="count-status"]').text()).toMatch(/1 kg$/)
    expect(wrapper.attributes('data-status')).toBe('down')
    expect(wrapper.classes()).toContain('border-orange-600/60')
    expect(wrapper.find('[data-testid="count-clear"]').exists()).toBe(true)
  })

  it('sends what is typed, Enter, and the buttons up', async () => {
    const wrapper = mount(StockCountRowView, { props: { row: row() }, global })
    expect(wrapper.find('[data-testid="count-clear"]').exists()).toBe(false)
    const input = wrapper.find('input')
    await input.setValue('3')
    await input.trigger('keydown', { key: 'Enter' })
    await input.trigger('focus')
    await wrapper.find('[data-testid="count-none-left"]').trigger('click')
    await wrapper.find('[data-testid="count-same"]').trigger('click')
    expect(wrapper.emitted('set')).toEqual([['3']])
    expect(wrapper.emitted('next')).toHaveLength(1)
    expect(wrapper.emitted('focusBox')).toHaveLength(1)
    expect(wrapper.emitted('noneLeft')).toHaveLength(1)
    expect(wrapper.emitted('same')).toHaveLength(1)
  })

  it('says why a count is refused, and when the app is below zero', () => {
    const invalid = mount(StockCountRowView, { props: { row: row('abc') }, global })
    expect(invalid.find('[data-testid="count-row-error"]').exists()).toBe(true)
    expect(invalid.find('input').attributes('aria-invalid')).toBe('true')
    const negative = mount(StockCountRowView, { props: { row: row(undefined, -2) }, global })
    expect(negative.text()).toContain('The app is below zero here')
    expect(negative.find('[data-testid="count-same"]').attributes('disabled')).toBeDefined()
  })
})

describe('StockCountFilterBar and StockCountSaveBar', () => {
  const progress = stockCountProgress([row('24'), row('abc'), row()])

  it('shows the progress and passes the filters up', async () => {
    const wrapper = mount(StockCountFilterBar, {
      props: { progress, progressLabel: '2 of 3 counted', progressPercent: 67, categoryOptions: [{ value: 'hop', label: 'Hops', total: 2 }], search: '', category: 'all', onlyUncounted: false } as any,
      global,
    })
    expect(wrapper.find('[data-testid="count-progress"]').text()).toBe('2 of 3 counted')
    expect(wrapper.find('[role="progressbar"] div').attributes('style')).toContain('width: 67%')
    expect(wrapper.findAll('option').map((o) => o.text())).toEqual(['All (3)', 'Hops (2)'])
    await wrapper.find('[data-testid="count-only-uncounted"]').trigger('click')
    await wrapper.find('[data-testid="count-search"]').setValue('cas')
    expect(wrapper.emitted('update:onlyUncounted')).toEqual([[true]])
    expect(wrapper.emitted('update:search')).toEqual([['cas']])
  })

  it('points at the counts that are not numbers and holds back the review', async () => {
    const wrapper = mount(StockCountSaveBar, { props: { progress, hasInvalid: true }, global })
    expect(wrapper.find('[data-testid="count-fix-invalid"]').text()).toContain('One count is not a number.')
    expect(wrapper.find('[data-testid="count-review"]').attributes('disabled')).toBeDefined()
    await wrapper.find('[data-testid="count-fix-invalid"]').trigger('click')
    expect(wrapper.emitted('fix')).toHaveLength(1)
    const empty = mount(StockCountSaveBar, { props: { progress: stockCountProgress([row()]), hasInvalid: false }, global })
    expect(empty.find('[data-testid="count-summary"]').text()).toBe('Nothing counted yet')
  })
})

describe('StockCountEmpty, StockCountNotices and StockCountResumeCard', () => {
  it('tells no items, all counted and no match apart', async () => {
    expect(mount(StockCountEmpty, { props: { noItems: true, allCounted: false, search: '' }, global }).text()).toContain('There are no stock items yet.')
    expect(mount(StockCountEmpty, { props: { noItems: false, allCounted: true, search: '' }, global }).text()).toContain('Everything is counted.')
    const wrapper = mount(StockCountEmpty, { props: { noItems: false, allCounted: false, search: ' Citra ' }, global })
    expect(wrapper.text()).toContain('Add “Citra”')
    await wrapper.find('button').trigger('click')
    expect(wrapper.emitted('add')).toEqual([[' Citra ']])
  })

  it('shows only the notes that apply', () => {
    expect(mount(StockCountNotices, { props: { readOnly: false, dropped: 0, draftStored: true }, global }).text()).toBe('')
    const wrapper = mount(StockCountNotices, { props: { readOnly: true, dropped: 2, draftStored: false }, global })
    expect(wrapper.text()).toContain('a viewer cannot save a stock count')
    expect(wrapper.text()).toContain('2 counted items are no longer in the inventory and were left out')
    expect(wrapper.text()).toContain('This browser will not keep the count')
  })

  it('offers to continue or discard an unfinished count', async () => {
    const wrapper = mount(StockCountResumeCard, { props: { count: 1, when: '10 Dec 2026, 18:00' }, global })
    expect(wrapper.text()).toContain('1 item counted, last changed 10 Dec 2026, 18:00.')
    await wrapper.find('[data-testid="count-resume-continue"]').trigger('click')
    await wrapper.find('[data-testid="count-resume-discard"]').trigger('click')
    expect(wrapper.emitted('continue')).toHaveLength(1)
    expect(wrapper.emitted('discard')).toHaveLength(1)
  })
})

describe('StockCountReview and StockCountDone', () => {
  it('lists what changes, and saves unless a viewer', async () => {
    const changed = [row('24')]
    const props = { changedRows: changed, progress: stockCountProgress([...changed, row()]), readOnly: false, saving: false, saveError: null as string | null, countDate: '2026-12-10', note: '' }
    const wrapper = mount(StockCountReview, { props: props as any, global })
    expect(wrapper.find('[data-testid="count-review-summary"]').text()).toContain('1 item changes.')
    expect(wrapper.find('[data-testid="review-row-1"]').text()).toContain('25 → 24 kg')
    expect(wrapper.find('[data-testid="count-save"]').text()).toBe('Save count')
    await wrapper.find('[data-testid="count-note"]').setValue('winter')
    await wrapper.find('[data-testid="count-save"]').trigger('click')
    await wrapper.find('[data-testid="count-back-to-count"]').trigger('click')
    expect(wrapper.emitted('update:note')).toEqual([['winter']])
    expect(wrapper.emitted('save')).toHaveLength(1)
    expect(wrapper.emitted('back')).toHaveLength(1)

    const viewer = mount(StockCountReview, { props: { ...props, changedRows: [], readOnly: true, saveError: 'Refused' } as any, global })
    expect(viewer.find('[data-testid="count-save"]').attributes('disabled')).toBeDefined()
    expect(viewer.find('[data-testid="count-save"]').text()).toBe('Finish count')
    expect(viewer.find('[data-testid="count-save-error"]').text()).toContain('Refused')
  })

  it('shows what the ledger adjusted', async () => {
    const line = { stock_item_id: 1, name: 'Pilsner Malt', previous_quantity: 25, counted_quantity: 24, difference: -1, unit: 'kg', transaction_id: 9 }
    const wrapper = mount(StockCountDone, { props: { result: { adjusted: 1, unchanged: 2, items: [line] } as any, notCounted: 3, adjustedLines: [line] as any }, global })
    expect(wrapper.find('[data-testid="count-done-summary"]').text()).toBe('1 adjusted · 2 already right · 3 not counted')
    expect(wrapper.find('[data-testid="done-row-1"]').text()).toContain('25 → 24 kg')
    await wrapper.find('[data-testid="count-again"]').trigger('click')
    expect(wrapper.emitted('again')).toHaveLength(1)
    expect(mount(StockCountDone, { props: { result: null, notCounted: 0, adjustedLines: [] }, global }).text()).toContain('Nothing needed adjusting.')
  })
})
