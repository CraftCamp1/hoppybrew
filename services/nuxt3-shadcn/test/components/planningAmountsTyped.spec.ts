/**
 * The malt and hop cards wired to the rows they edit, as on the planning
 * page (#604): the real boxes, the real `v-model`, the real handlers.
 *
 * The boxes write a row twice per key. The `input` handler runs first; the
 * box's own `v-model.number` lands a tick later (the `Input` component emits
 * from a watcher) and writes what the box holds -- which for an emptied box
 * is `''`, not a number. Found in a real browser:
 *
 * - emptying a malt box made the grain total a string, and `.toFixed` threw
 *   in the middle of the render;
 * - the handler turned an emptied box into 0, which is an amount. Harmless
 *   while nothing was saved; with amounts saved, not one to make up.
 */
import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type DOMWrapper } from '@vue/test-utils'
import { defineComponent, h, ref } from 'vue'
import FermentablesCard from '@/components/batch/planning/FermentablesCard.vue'
import HopsCard from '@/components/batch/planning/HopsCard.vue'
import {
  useBatchIngredientRows,
  type IngredientAmountSaves,
} from '@/composables/useBatchIngredientRows'

const BATCH = {
  id: 7,
  batch_name: 'Citrus IPA',
  batch_size: 20,
  inventory_fermentables: [
    { id: 31, name: 'Pale Ale Malt', amount: 4.5, color: 3 },
    { id: 32, name: 'Crystal 60', amount: 0.5, color: 60 },
  ],
  inventory_hops: [
    { id: 41, name: 'Magnum', amount: 20, alpha: 12, use: 'Boil', time: 60 },
    { id: 42, name: 'Citra', amount: 45, alpha: 13, use: 'Dry Hop', time: 3 },
  ],
  inventory_miscs: [] as unknown[],
}

const setup = (save: IngredientAmountSaves['save'] = async () => null) => {
  const amounts = {
    save: vi.fn(save),
    canEdit: () => true,
    toast: { error: vi.fn() },
  }
  const ledger = {
    fetchBatchStock: vi.fn(async () => []),
    fetchWantedItems: vi.fn(async () => []),
  }
  const Page = defineComponent({
    setup() {
      const rows = useBatchIngredientRows(
        ref<Record<string, unknown>>(structuredClone(BATCH)),
        ref(1),
        ledger as never,
        amounts
      )
      rows.hydrateFermentablesFromBatch()
      rows.hydrateHopsFromBatch()
      return () => [
        h(FermentablesCard, {
          rows: rows.fermentablesData.value,
          'onUpdate:rows': (value) => (rows.fermentablesData.value = value),
          weight: rows.fermentablesWeight.value,
          needShoppingCount: 0,
          onOrderCount: 0,
          onAmountInput: rows.onFermentableAmountChange,
          onAmountCommit: rows.commitFermentableAmount,
        }),
        h(HopsCard, {
          rows: rows.hopsData.value,
          'onUpdate:rows': (value) => (rows.hopsData.value = value),
          weight: rows.hopsWeight.value,
          ibu: 30,
          onOrderCount: 0,
          onAmountInput: rows.onHopAmountChange,
          onAmountCommit: rows.commitHopAmount,
        }),
      ]
    },
  })
  const wrapper = mount(Page, { global: { stubs: { Icon: true } } })
  const malt = (n: number) => wrapper.findAll('[data-testid="fermentable-amount"]')[n]
  const hop = (n: number) => wrapper.findAll('[data-testid="hop-amount"]')[n]
  return { wrapper, amounts, malt, hop }
}

/** A key: the box's text and an `input` event, then the tick `v-model` lands on. */
const type = async (box: DOMWrapper<Element>, text: string) => {
  ;(box.element as HTMLInputElement).value = text
  await box.trigger('input')
  await flushPromises()
}

/** The box is left with a new value. */
const leave = async (box: DOMWrapper<Element>) => {
  await box.trigger('change')
  await flushPromises()
}

const shown = (box: DOMWrapper<Element>) => (box.element as HTMLInputElement).value

describe('typing in a malt box', () => {
  it('saves the amount when the box is left, and the totals follow', async () => {
    const { wrapper, amounts, malt } = setup()

    await type(malt(0), '5.5')
    expect(wrapper.text()).toContain('Total: 6.00kg')
    expect(amounts.save).not.toHaveBeenCalled()

    await leave(malt(0))
    expect(amounts.save).toHaveBeenCalledTimes(1)
    expect(amounts.save).toHaveBeenCalledWith('fermentables', 31, 5.5)
    expect(shown(malt(0))).toBe('5.5')
  })

  it('keeps the totals a number while a box is empty', async () => {
    const { wrapper, malt } = setup()

    await type(malt(0), '')

    // The box stays empty for the next digits; the other malt is the total.
    expect(shown(malt(0))).toBe('')
    expect(wrapper.text()).toContain('Total: 0.50kg')
  })

  it('puts the saved amount back in a box that is left empty, and saves nothing', async () => {
    const { wrapper, amounts, malt } = setup()

    await type(malt(0), '')
    await leave(malt(0))

    expect(amounts.save).not.toHaveBeenCalled()
    expect(shown(malt(0))).toBe('4.5')
    expect(wrapper.text()).toContain('Total: 5.00kg')
  })

  it('saves the digits typed into an emptied box, not a 0 on the way', async () => {
    const { amounts, malt } = setup()

    await type(malt(1), '')
    await type(malt(1), '1')
    await leave(malt(1))

    expect(amounts.save).toHaveBeenCalledTimes(1)
    expect(amounts.save).toHaveBeenCalledWith('fermentables', 32, 1)
  })

  it('puts the saved amount back in the box when the save fails', async () => {
    const { wrapper, amounts, malt } = setup(async () => 'The amount was not saved: offline')

    await type(malt(0), '9')
    await leave(malt(0))

    expect(amounts.toast.error).toHaveBeenCalledWith('The amount was not saved: offline')
    expect(shown(malt(0))).toBe('4.5')
    expect(wrapper.text()).toContain('Total: 5.00kg')
  })
})

describe('typing in a hop box', () => {
  it('saves whole grams and shows them', async () => {
    const { wrapper, amounts, hop } = setup()

    await type(hop(0), '30.4')
    await leave(hop(0))

    expect(amounts.save).toHaveBeenCalledWith('hops', 41, 30)
    expect(shown(hop(0))).toBe('30')
    expect(wrapper.text()).toContain('Total: 75g')
  })

  it('keeps the total a number while a box is empty', async () => {
    const { wrapper, hop } = setup()

    await type(hop(0), '')

    expect(wrapper.text()).toContain('Total: 45g')
  })

  it('puts the saved amount back in a box that is left empty', async () => {
    const { amounts, hop } = setup()

    await type(hop(1), '')
    await leave(hop(1))

    expect(amounts.save).not.toHaveBeenCalled()
    expect(shown(hop(1))).toBe('45')
  })
})

describe('an ingredient this batch has taken from stock', () => {
  it('says "Taken" where the stock was, and is not missing', async () => {
    const taken = { originalAmount: 5, savedAmount: 5, onOrder: false, orderAmount: 0, taken: true }
    const malt = mount(FermentablesCard, {
      global: { stubs: { Icon: true } },
      props: {
        rows: [{ ...taken, name: 'Pale Malt', amount: 5, percentage: 100, stockAmount: 5, stockUnit: 'kg' }],
        weight: '5.00', needShoppingCount: 0, onOrderCount: 0,
      },
    })
    expect(malt.findAll('td').map((cell) => cell.text())).toContain('Taken')
    const hop = mount(HopsCard, {
      global: { stubs: { Icon: true } },
      props: {
        rows: [{ ...taken, name: 'Fuggle', amount: 5, use: 'Boil', stockAmount: 5, stockUnit: 'g' }],
        weight: 5, ibu: 10, onOrderCount: 0,
      },
    })
    expect(hop.findAll('td').map((cell) => cell.text())).toContain('Taken')
  })
})
