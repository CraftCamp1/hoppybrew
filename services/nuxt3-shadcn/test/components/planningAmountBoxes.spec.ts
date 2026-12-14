/**
 * The planning card's boxes say when they are done with (#604).
 *
 * The malt and hop cards told the parent about every key (`amount-input`, for
 * the live percentages) and never that an edit was finished, so there was
 * nothing to save on. They now also emit `amount-commit` when a box is left
 * (or Enter is pressed) with a new value. A viewer's boxes are disabled: the
 * API refuses a viewer's write anyway.
 */
import { describe, expect, it } from 'vitest'
import { mount, type DOMWrapper } from '@vue/test-utils'
import FermentablesCard from '@/components/batch/planning/FermentablesCard.vue'
import HopsCard from '@/components/batch/planning/HopsCard.vue'
import BatchInfoCard from '@/components/batch/planning/BatchInfoCard.vue'
import type {
  FermentablePlanningRow,
  HopPlanningRow,
} from '@/composables/useBatchIngredientRows'

const stubs = { Icon: true, NuxtLink: true }

/**
 * A key pressed in a box: the value and an `input` event, no `change`. (The
 * test utils' `setValue` fires both, which is leaving the box as well.)
 */
const type = (box: Pick<DOMWrapper<Element>, 'element' | 'trigger'>, text: string) => {
  ;(box.element as HTMLInputElement).value = text
  return box.trigger('input')
}

const malt = (over: Partial<FermentablePlanningRow> = {}): FermentablePlanningRow => ({
  batch_item_id: 31,
  name: 'Pale Ale Malt',
  amount: 4.5,
  originalAmount: 4.5,
  savedAmount: 4.5,
  percentage: 100,
  stockAmount: 10,
  stockUnit: 'kg',
  onOrder: false,
  orderAmount: 0,
  ...over,
})

const hop = (over: Partial<HopPlanningRow> = {}): HopPlanningRow => ({
  batch_item_id: 41,
  name: 'Magnum',
  amount: 20,
  originalAmount: 20,
  savedAmount: 20,
  alpha: 12,
  use: 'Boil',
  time: 60,
  stockAmount: 100,
  stockUnit: 'g',
  onOrder: false,
  orderAmount: 0,
  ...over,
})

const mountMalts = (props: Record<string, unknown> = {}) =>
  mount(FermentablesCard, {
    props: { rows: [malt()], weight: '4.50', needShoppingCount: 0, onOrderCount: 0, ...props },
    global: { stubs },
  })

const mountHops = (props: Record<string, unknown> = {}) =>
  mount(HopsCard, {
    props: { rows: [hop()], weight: 20, ibu: 30, onOrderCount: 0, ...props },
    global: { stubs },
  })

describe('the malt amount box', () => {
  it('reports each key, and the finished edit separately', async () => {
    const wrapper = mountMalts()
    const box = wrapper.get('[data-testid="fermentable-amount"]')

    await type(box, '5.2')
    expect(wrapper.emitted('amount-input')).toHaveLength(1)
    expect(wrapper.emitted('amount-commit')).toBeUndefined()

    await box.trigger('change')
    const commits = wrapper.emitted('amount-commit')!
    expect(commits).toHaveLength(1)
    expect(commits[0][0]).toBe(0)
    expect((commits[0][1] as Event).target).toBe(box.element)
  })

  it('is disabled for a viewer', () => {
    const box = (props: Record<string, unknown>) =>
      mountMalts(props).get('[data-testid="fermentable-amount"]')
    expect(box({ readOnly: true }).attributes('disabled')).toBeDefined()
    expect(box({}).attributes('disabled')).toBeUndefined()
  })
})

describe('the hop amount box', () => {
  it('reports the finished edit', async () => {
    const wrapper = mountHops()
    const box = wrapper.get('[data-testid="hop-amount"]')

    await type(box, '30')
    await box.trigger('change')

    expect(wrapper.emitted('amount-input')).toHaveLength(1)
    const commits = wrapper.emitted('amount-commit')!
    expect(commits).toHaveLength(1)
    expect(commits[0][0]).toBe(0)
  })

  it('is disabled for a viewer', () => {
    const box = mountHops({ readOnly: true }).get('[data-testid="hop-amount"]')
    expect(box.attributes('disabled')).toBeDefined()
  })
})

describe('the target batch size box', () => {
  const mountInfo = (props: Record<string, unknown> = {}) =>
    mount(BatchInfoCard, {
      props: {
        batchName: 'Citrus IPA',
        batchNumber: 3,
        brewer: 'B',
        targetBatchSize: 20,
        recipeName: 'Citrus IPA',
        scaleFactor: 1,
        ...props,
      },
      global: { stubs },
    })

  it('applies when it is left, and Enter leaves it', async () => {
    const wrapper = mountInfo({ targetBatchSize: 25, scaleFactor: 1.25 })
    const box = wrapper.get('[data-testid="target-batch-size"]')

    await box.trigger('blur')
    expect(wrapper.emitted('apply-scaling')).toHaveLength(1)

    // Enter blurs the box, which is the one thing that applies.
    let blurred = false
    ;(box.element as HTMLInputElement).blur = () => {
      blurred = true
    }
    await box.trigger('keydown', { key: 'Enter' })
    expect(blurred).toBe(true)
  })

  it('says what leaving the box will do while a new size is typed', () => {
    const typing = mountInfo({ targetBatchSize: 25, scaleFactor: 1.25 })
    expect(typing.get('[data-testid="scale-preview-note"]').text()).toContain(
      'malt, hop and misc amounts'
    )
    expect(mountInfo().find('[data-testid="scale-preview-note"]').exists()).toBe(false)
  })

  it('cancels a typed size without leaving the box first', async () => {
    const wrapper = mountInfo({ targetBatchSize: 25, scaleFactor: 1.25 })
    const cancel = wrapper.get('[data-testid="cancel-scaling"]')

    // A mouse press on a button blurs the focused box, and the blur applies
    // the size. The press is swallowed so the click can cancel instead.
    const press = new MouseEvent('mousedown', { bubbles: true, cancelable: true })
    cancel.element.dispatchEvent(press)
    expect(press.defaultPrevented).toBe(true)

    await cancel.trigger('click')
    expect(wrapper.emitted('reset-scaling')).toHaveLength(1)
    expect(wrapper.emitted('apply-scaling')).toBeUndefined()
  })

  it('is disabled while a scale is being saved, and for a viewer', () => {
    const box = (props: Record<string, unknown>) =>
      mountInfo(props).get('[data-testid="target-batch-size"]')
    expect(box({ busy: true }).attributes('disabled')).toBeDefined()
    expect(box({ readOnly: true }).attributes('disabled')).toBeDefined()
    expect(box({}).attributes('disabled')).toBeUndefined()
  })
})
