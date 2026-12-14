/**
 * A viewer's planning card shows the plan, with nothing to change (#628, item 5).
 *
 * The amount boxes were already disabled for a viewer (#604), but every other
 * control was still offered -- the style and equipment pickers, the profiles,
 * the shopping-list buttons, the supplier links, the misc form, the Brew
 * Schedule -- and each answered 403. Each card takes `readOnly` and leaves
 * its write controls out (or disabled, where the value is what is shown).
 */
import { describe, expect, it } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import FermentablesCard from '@/components/batch/planning/FermentablesCard.vue'
import HopsCard from '@/components/batch/planning/HopsCard.vue'
import MiscCard from '@/components/batch/planning/MiscCard.vue'
import WaterAdditionsCard from '@/components/batch/WaterAdditionsCard.vue'
import StyleComparisonCard from '@/components/batch/StyleComparisonCard.vue'
import EquipmentProfileCard from '@/components/batch/EquipmentProfileCard.vue'
import BatchBrewScheduleCard from '@/components/batch/schedule/BatchBrewScheduleCard.vue'
import type { BatchTask } from '@/composables/useBatches'
import type { FermentablePlanningRow, HopPlanningRow, MiscPlanningRow } from '@/composables/useBatchIngredientRows'

const stubs = { Icon: true, NuxtLink: true }

const malt = (over: Partial<FermentablePlanningRow> = {}): FermentablePlanningRow => ({
  batch_item_id: 31, name: 'Pale Ale Malt', amount: 4.5, originalAmount: 4.5, savedAmount: 4.5,
  percentage: 100, stockAmount: 1, stockUnit: 'kg', onOrder: false, orderAmount: 0, ...over,
})
const hop = (over: Partial<HopPlanningRow> = {}): HopPlanningRow => ({
  batch_item_id: 41, name: 'Magnum', amount: 20, originalAmount: 20, savedAmount: 20, alpha: 12,
  use: 'Boil', time: 60, stockAmount: 0, stockUnit: 'g', onOrder: false, orderAmount: 0, ...over,
})
const misc = (over: Partial<MiscPlanningRow> = {}): MiscPlanningRow & { _idx: number } => ({
  _idx: 0, batch_item_id: 51, name: 'Irish Moss', amount: 4, originalAmount: 4, unit: 'g', use: 'Boil',
  time: 15, stockAmount: 0, stockUnit: 'g', onOrder: false, orderAmount: 0, ...over,
})

const cartButtons = (wrapper: VueWrapper) =>
  wrapper.findAll('button').filter((b) => /shopping list/.test(b.attributes('title') ?? ''))

describe('the malt card for a viewer', () => {
  const mountMalts = (readOnly: boolean, rows = [malt(), malt({ batch_item_id: 32, name: 'Crystal', onOrder: true, orderAmount: 2 })]) =>
    mount(FermentablesCard, {
      props: { rows, weight: '6.5', needShoppingCount: 1, onOrderCount: 1, readOnly },
      global: { stubs },
    })

  it('has no shopping-list buttons, and the supplier links are disabled', () => {
    expect(cartButtons(mountMalts(false))).toHaveLength(2)
    const wrapper = mountMalts(true)
    expect(cartButtons(wrapper)).toHaveLength(0)
    const links = wrapper.findAll('button').filter((b) => /supplier product|Linked to/.test(b.attributes('title') ?? ''))
    expect(links.length).toBeGreaterThan(0)
    for (const link of links) expect(link.attributes('disabled')).toBeDefined()
  })

  it('does not mark or unmark from the status badge, and the on-order box is disabled', async () => {
    const wrapper = mountMalts(true)
    for (const badge of wrapper.findAll('[title^="Missing"], [title^="On order"]')) await badge.trigger('click')
    expect(wrapper.emitted('quick-mark')).toBeUndefined()
    expect(wrapper.emitted('quick-unmark')).toBeUndefined()
    expect(wrapper.get('[data-testid="fermentable-order-amount"]').attributes('disabled')).toBeDefined()
  })

  it('tells the page when the on-order box is left with a new amount', async () => {
    const wrapper = mountMalts(false)
    const box = wrapper.get('[data-testid="fermentable-order-amount"]')
    await box.setValue('3')
    expect(wrapper.emitted('order-amount-commit')?.[0]?.[0]).toBe(1)
  })
})

describe('the hop, misc and water-addition cards for a viewer', () => {
  it('hops: no shopping-list buttons, links disabled', () => {
    const wrapper = mount(HopsCard, {
      props: { rows: [hop()], weight: 20, ibu: 30, onOrderCount: 0, readOnly: true },
      global: { stubs },
    })
    expect(cartButtons(wrapper)).toHaveLength(0)
    expect(wrapper.get('button[title*="supplier product"]').attributes('disabled')).toBeDefined()
  })

  it('miscs: no Add form and no shopping-list buttons', () => {
    const own = mount(MiscCard, { props: { batchId: 7, miscs: [misc()] }, global: { stubs } })
    expect(own.findAll('button').some((b) => b.text().includes('Add'))).toBe(true)
    const wrapper = mount(MiscCard, { props: { batchId: 7, miscs: [misc()], readOnly: true }, global: { stubs } })
    expect(wrapper.findAll('button').some((b) => b.text().includes('Add'))).toBe(false)
    expect(cartButtons(wrapper)).toHaveLength(0)
  })

  it('water additions: no shopping-list buttons', () => {
    const wrapper = mount(WaterAdditionsCard, {
      props: { waterMiscs: [misc({ name: 'Gypsum' })], readOnly: true },
      global: { stubs },
    })
    expect(cartButtons(wrapper)).toHaveLength(0)
  })
})

describe('the style and equipment cards for a viewer', () => {
  const stats = { abv: 5, ibu: 30, og: 1.05, fg: 1.01, color: 10 }
  const guide = { abv: { min: 4, max: 6 }, ibu: { min: 20, max: 40 }, og: { min: 1.04, max: 1.06 } }

  it('style: the name is shown, the picker is not offered', () => {
    const wrapper = mount(StyleComparisonCard, {
      props: { recipeStats: stats, styleGuide: guide, styleName: 'Pale Ale', readOnly: true },
      global: { stubs },
    })
    expect(wrapper.text()).toContain('Pale Ale')
    expect(wrapper.findAll('button')).toHaveLength(0)
  })

  it('equipment: no change or select button', () => {
    const wrapper = mount(EquipmentProfileCard, { props: { equipment: null, readOnly: true }, global: { stubs } })
    expect(wrapper.findAll('button').filter((b) => /Select Equipment|Change Equipment/.test(b.text()))).toHaveLength(0)
  })
})

describe('the Brew Schedule for a viewer', () => {
  const TASKS = [
    { id: 1, batch_id: 7, parent_id: null, title: 'Brew Day', is_milestone: false, milestone_type: null,
      scheduled_date: null, duration_days: null, completed_at: null, notes: null, sort_order: 0 },
  ] as unknown as BatchTask[]
  const mountCard = (readOnly: boolean, tasks = TASKS) =>
    mount(BatchBrewScheduleCard, {
      props: {
        tasks, tasksLoading: false, seeding: false, addingTask: false, taskSavingId: null,
        newTaskTitle: '', newSubtaskTitle: '', addingSubtaskFor: null, readOnly,
      },
    })

  it('offers no seeding, adding, ticking, editing or deleting', async () => {
    const wrapper = mountCard(true)
    expect(wrapper.text()).not.toContain('Add defaults')
    expect(wrapper.find('input').exists()).toBe(false)
    expect(wrapper.find('button[title="Edit"]').exists()).toBe(false)
    expect(wrapper.find('button[title="Add sub-task"]').exists()).toBe(false)
    for (const button of wrapper.findAll('button')) await button.trigger('click')
    expect(wrapper.emitted('toggle')).toBeUndefined()
    expect(wrapper.emitted('edit')).toBeUndefined()
    expect(wrapper.emitted('remove')).toBeUndefined()
  })

  it('says only that there are no tasks yet', () => {
    const text = mountCard(true, []).text()
    expect(text).toContain('No tasks yet.')
    expect(text).not.toContain('Seed Defaults')
  })

  it('still offers everything to a brewer', () => {
    const wrapper = mountCard(false)
    expect(wrapper.text()).toContain('Add defaults')
    expect(wrapper.find('input').exists()).toBe(true)
    expect(wrapper.find('button[title="Edit"]').exists()).toBe(true)
  })
})
