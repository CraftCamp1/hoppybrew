/**
 * The planning card's amount boxes save what is typed (#604, item 1).
 *
 * `onFermentableAmountChange` and `onHopAmountChange` changed the page only:
 * no request went out, so a reload showed the old amount, and the batch's own
 * rows -- which brew day reads and the brew-day snapshot is taken from --
 * never had it. Leaving the box now saves the amount on the batch's row; a
 * failed save says so and puts the old amount back.
 */
import { describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { nextTick, ref } from 'vue'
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
    { id: 42, name: 'Citra', amount: 45, alpha: 13, use: 'Dry Hop', time: 0 },
  ],
  inventory_miscs: [{ id: 51, name: 'Irish Moss', amount: 4, use: 'Boil', time: 15 }],
}

/** What an amount box hands its handlers: the event, with the box's text. */
const boxEvent = (text: string) =>
  ({ target: { value: text } }) as unknown as Event

const setup = (over: Partial<IngredientAmountSaves> = {}) => {
  const batch = ref<Record<string, unknown>>(structuredClone(BATCH))
  const scaleFactor = ref(1)
  const amounts = {
    save: vi.fn(async () => null as string | null),
    canEdit: () => true,
    toast: { error: vi.fn() },
    ...over,
  }
  const ledger = {
    fetchBatchStock: vi.fn(async () => []),
    fetchWantedItems: vi.fn(async () => []),
  }
  const rows = useBatchIngredientRows(batch, scaleFactor, ledger as never, amounts)
  rows.hydrateFermentablesFromBatch()
  rows.hydrateHopsFromBatch()
  rows.hydrateMiscsFromBatch()

  /** Type into a malt's box, as `v-model` and the `input` event do. */
  const typeMalt = (idx: number, text: string) => {
    rows.fermentablesData.value[idx].amount = Number(text)
    rows.onFermentableAmountChange(idx, boxEvent(text))
  }
  const typeHop = (idx: number, text: string) => {
    rows.hopsData.value[idx].amount = Number(text)
    rows.onHopAmountChange(idx, boxEvent(text))
  }
  return { batch, scaleFactor, amounts, rows, typeMalt, typeHop }
}

describe('a malt amount typed on the planning card', () => {
  it('is saved on the batch row when the box is left', async () => {
    const { rows, amounts, typeMalt } = setup()
    typeMalt(0, '5.2')
    // Typing alone sends nothing: one request per edit, not one per key.
    expect(amounts.save).not.toHaveBeenCalled()

    await rows.commitFermentableAmount(0, boxEvent('5.2'))

    expect(amounts.save).toHaveBeenCalledTimes(1)
    expect(amounts.save).toHaveBeenCalledWith('fermentables', 31, 5.2)
    expect(rows.fermentablesData.value[0].amount).toBe(5.2)
    expect(rows.fermentablesData.value[0].savedAmount).toBe(5.2)
    expect(amounts.toast.error).not.toHaveBeenCalled()
  })

  it('shows a failed save and puts the old amount back', async () => {
    const { rows, amounts, typeMalt } = setup({
      save: vi.fn(async () => 'Not enough permissions'),
    })
    typeMalt(0, '5.2')
    // The share of the grist follows what is typed ...
    expect(rows.fermentablesData.value[1].percentage).toBeCloseTo(8.8, 1)

    await rows.commitFermentableAmount(0, boxEvent('5.2'))

    expect(amounts.toast.error).toHaveBeenCalledTimes(1)
    expect(amounts.toast.error).toHaveBeenCalledWith('Not enough permissions')
    expect(rows.fermentablesData.value[0].amount).toBe(4.5)
    expect(rows.fermentablesData.value[0].savedAmount).toBe(4.5)
    // ... and goes back with it.
    expect(rows.fermentablesData.value[1].percentage).toBe(10)
    expect(rows.fermentablesWeight.value).toBe('5.00')
  })

  it('sends nothing when the amount is the saved one', async () => {
    const { rows, amounts, typeMalt } = setup()
    typeMalt(0, '5')
    typeMalt(0, '4.5')

    await rows.commitFermentableAmount(0, boxEvent('4.5'))

    expect(amounts.save).not.toHaveBeenCalled()
  })

  it.each(['', '   ', '-1', 'abc'])(
    'puts the saved amount back for "%s", without a request',
    async (text) => {
      // An emptied box is not 0 kg of malt.
      const { rows, amounts } = setup()
      rows.fermentablesData.value[0].amount = 0
      rows.onFermentableAmountChange(0, boxEvent(text))

      await rows.commitFermentableAmount(0, boxEvent(text))

      expect(amounts.save).not.toHaveBeenCalled()
      expect(rows.fermentablesData.value[0].amount).toBe(4.5)
      expect(rows.fermentablesData.value[0].percentage).toBe(90)
    }
  )

  it('saves a typed 0, which leaves the malt out', async () => {
    const { rows, amounts, typeMalt } = setup()
    typeMalt(1, '0')

    await rows.commitFermentableAmount(1, boxEvent('0'))

    expect(amounts.save).toHaveBeenCalledWith('fermentables', 32, 0)
  })

  it('does not send a viewer edit, and puts the amount back', async () => {
    const { rows, amounts, typeMalt } = setup({ canEdit: () => false })
    typeMalt(0, '5.2')

    await rows.commitFermentableAmount(0, boxEvent('5.2'))

    expect(amounts.save).not.toHaveBeenCalled()
    expect(rows.fermentablesData.value[0].amount).toBe(4.5)
  })
})

describe('a hop amount typed on the planning card', () => {
  it('is saved in whole grams', async () => {
    const { rows, amounts, typeHop } = setup()
    typeHop(0, '30.4')
    expect(rows.hopsData.value[0].amount).toBe(30)

    await rows.commitHopAmount(0, boxEvent('30'))

    expect(amounts.save).toHaveBeenCalledWith('hops', 41, 30)
    expect(rows.hopsData.value[0].savedAmount).toBe(30)
    // The boil schedule shows the same amount.
    expect(rows.boilScheduleGroups.value[0].items[0].tooltip).toBe('Magnum 30g')
  })

  it('shows a failed save and puts the old amount back', async () => {
    const { rows, amounts, typeHop } = setup({
      save: vi.fn(async () => 'Failed to fetch'),
    })
    typeHop(1, '60')

    await rows.commitHopAmount(1, boxEvent('60'))

    expect(amounts.toast.error).toHaveBeenCalledTimes(1)
    expect(rows.hopsData.value[1].amount).toBe(45)
    expect(rows.hopsWeight.value).toBe(65)
  })
})

describe('amounts that are on their way', () => {
  it('keeps a newer edit when an older save fails', async () => {
    let refuse: (message: string) => void = () => {}
    const save = vi
      .fn<IngredientAmountSaves['save']>()
      .mockImplementationOnce(() => new Promise((resolve) => (refuse = resolve)))
      .mockResolvedValue(null)
    const { rows, typeMalt } = setup({ save })

    typeMalt(0, '5')
    const first = rows.commitFermentableAmount(0, boxEvent('5'))
    typeMalt(0, '6')
    refuse('The server did not answer')
    await first

    // 6 is still in the box: the failure was about 5.
    expect(rows.fermentablesData.value[0].amount).toBe(6)

    await rows.commitFermentableAmount(0, boxEvent('6'))
    expect(save).toHaveBeenLastCalledWith('fermentables', 31, 6)
    expect(rows.fermentablesData.value[0].savedAmount).toBe(6)
  })

  it('keeps what is being typed when the rows are read from the batch again', async () => {
    const { rows, batch, typeHop } = setup()
    typeHop(0, '33')

    // Something else changed the batch (a misc was added, the size scaled).
    batch.value = {
      ...structuredClone(BATCH),
      inventory_miscs: [...BATCH.inventory_miscs, { id: 52, name: 'Nutrient', amount: 5 }],
    }
    rows.hydrateHopsFromBatch()
    await flushPromises()

    expect(rows.hopsData.value[0].amount).toBe(33)
    expect(rows.hopsData.value[0].savedAmount).toBe(20)
    expect(rows.hopsData.value[1].amount).toBe(45)
  })
})

describe('the amounts shown', () => {
  it('are the batch rows as saved, with no factor applied', () => {
    const { rows } = setup()
    expect(rows.fermentablesData.value.map((f) => f.amount)).toEqual([4.5, 0.5])
    expect(rows.hopsData.value.map((h) => h.amount)).toEqual([20, 45])
    expect(rows.fermentablesData.value.map((f) => f.savedAmount)).toEqual([4.5, 0.5])
  })

  it('preview a typed size the way the server will save it', async () => {
    const { rows, scaleFactor } = setup()

    scaleFactor.value = 1.25
    await nextTick()

    // 5.625 kg and 0.625 kg to 10 g, a half going up; 56.25 g to a whole gram.
    expect(rows.fermentablesData.value.map((f) => f.amount)).toEqual([5.63, 0.63])
    expect(rows.hopsData.value.map((h) => h.amount)).toEqual([25, 56])
    // The miscs too: the server scales them with the rest.
    expect(rows.miscsData.value.map((m) => m.amount)).toEqual([5])
    // A preview is not an edit: the saved amounts are still the saved ones.
    expect(rows.fermentablesData.value.map((f) => f.savedAmount)).toEqual([4.5, 0.5])
  })

  it('never preview a small amount as nothing', async () => {
    const { rows, scaleFactor } = setup()

    scaleFactor.value = 0.01
    await nextTick()

    // 20 g of hops at a hundredth is 0.2 g, not 0 g ("leave it out").
    expect(rows.hopsData.value[0].amount).toBeCloseTo(0.2)
    expect(rows.fermentablesData.value[1].amount).toBe(0.01)
  })

  it('show a fraction of a gram of a misc, saved or previewed', async () => {
    // A batch's misc amounts are floats since 0089_column_types; grams were
    // rounded to a whole one here, so a 2.5 g misc read "3g".
    const { rows, batch, scaleFactor } = setup()
    batch.value = {
      ...structuredClone(BATCH),
      inventory_miscs: [
        { id: 51, name: 'Irish Moss', amount: 2.5, unit: 'g', use: 'Boil', time: 15 },
        { id: 52, name: 'Gypsum', amount: 4, use: 'Mash' },
      ],
    }
    rows.hydrateMiscsFromBatch()
    expect(rows.miscsData.value.map((m) => m.amount)).toEqual([2.5, 4])

    // 20 L to 23 L, as the server saves it: 2.875 g to 2.88, 4.6 g.
    scaleFactor.value = 1.15
    await nextTick()
    expect(rows.miscsData.value.map((m) => m.amount)).toEqual([2.88, 4.6])
  })
})

describe('the "on order" amount on a malt (#628, item 4)', () => {
  /** Pale Ale Malt is on two open shopping-list rows: 2 kg, then 3 kg. */
  const ordered = async (over: Partial<IngredientAmountSaves> = {}, update = vi.fn(async () => ({}))) => {
    const batch = ref<Record<string, unknown>>(structuredClone(BATCH))
    const amounts = {
      save: vi.fn(async () => null as string | null),
      canEdit: () => true,
      toast: { error: vi.fn() },
      ...over,
    }
    const ledger = {
      fetchBatchStock: vi.fn(async () => []),
      fetchWantedItems: vi.fn(async () => [
        { id: 901, custom_name: 'Pale Ale Malt', category: 'fermentable', status: 'wanted', quantity: 2 },
        { id: 902, custom_name: 'Pale Ale Malt', category: 'fermentable', status: 'ordered', quantity: 3 },
      ]),
      updateWantedItem: update,
    }
    const rows = useBatchIngredientRows(batch, ref(1), ledger as never, amounts)
    rows.hydrateFermentablesFromBatch()
    await flushPromises()
    return { rows, amounts, update }
  }

  it('is saved on the shopping list: the newest row takes the change', async () => {
    const { rows, update } = await ordered()
    expect(rows.fermentablesData.value[0].orderAmount).toBe(5)

    rows.fermentablesData.value[0].orderAmount = 6
    await rows.commitFermentableOrderAmount(0, boxEvent('6'))

    expect(update).toHaveBeenCalledTimes(1)
    expect(update).toHaveBeenCalledWith(902, { quantity: 4 })
    expect(rows.fermentablesData.value[0].orderAmount).toBe(6)
  })

  it('sends nothing for the amount already on order', async () => {
    const { rows, update } = await ordered()
    await rows.commitFermentableOrderAmount(0, boxEvent('5'))
    expect(update).not.toHaveBeenCalled()
  })

  it('puts the old amount back, and says why, when the save fails', async () => {
    const { rows, amounts } = await ordered({}, vi.fn(async () => { throw new Error('Forbidden') }))
    rows.fermentablesData.value[0].orderAmount = 6
    await rows.commitFermentableOrderAmount(0, boxEvent('6'))

    expect(rows.fermentablesData.value[0].orderAmount).toBe(5)
    expect(amounts.toast.error).toHaveBeenCalledWith(expect.stringContaining('Forbidden'))
  })

  it('refuses an amount that is not more than the other rows hold', async () => {
    const { rows, amounts, update } = await ordered()
    rows.fermentablesData.value[0].orderAmount = 1
    await rows.commitFermentableOrderAmount(0, boxEvent('1'))

    expect(update).not.toHaveBeenCalled()
    expect(rows.fermentablesData.value[0].orderAmount).toBe(5)
    expect(amounts.toast.error).toHaveBeenCalledWith(expect.stringContaining('Shopping List'))
  })

  it('does not send a viewer edit', async () => {
    const { rows, update } = await ordered({ canEdit: () => false })
    rows.fermentablesData.value[0].orderAmount = 6
    await rows.commitFermentableOrderAmount(0, boxEvent('6'))
    expect(update).not.toHaveBeenCalled()
    expect(rows.fermentablesData.value[0].orderAmount).toBe(5)
  })
})

/**
 * The malt card's quick "mark ordered" badge (#664, item 2).
 *
 * Clicking the red "missing" badge adds the malt to the shopping list. The
 * row was marked on order whether or not that worked, so a refused or failed
 * request left the card claiming an order the shopping list did not have.
 * A failure now leaves the row as it was and says why; the same for the
 * orange badge's unmark, which removes the row.
 */
describe('the quick "mark ordered" badge on a malt (#664)', () => {
  const badge = async (ledgerOver: Record<string, unknown> = {}) => {
    const batch = ref<Record<string, unknown>>(structuredClone(BATCH))
    const amounts = {
      save: vi.fn(async () => null as string | null),
      canEdit: () => true,
      toast: { error: vi.fn() },
    }
    const ledger = {
      fetchBatchStock: vi.fn(async () => []),
      fetchWantedItems: vi.fn(async () => []),
      addToShoppingList: vi.fn(async () => ({ id: 950 })),
      deleteWantedItem: vi.fn(async () => undefined),
      ...ledgerOver,
    }
    const rows = useBatchIngredientRows(batch, ref(1), ledger as never, amounts)
    rows.hydrateFermentablesFromBatch()
    await flushPromises()
    return { rows, amounts, ledger }
  }

  it('marks the malt on order when the shopping list takes it', async () => {
    const { rows, amounts, ledger } = await badge()
    await rows.quickMarkOrdered(0)

    expect(ledger.addToShoppingList).toHaveBeenCalledTimes(1)
    const row = rows.fermentablesData.value[0]
    expect(row.onOrder).toBe(true)
    expect(row.wantedItemId).toBe(950)
    expect(row.orderAmount).toBe(4.5)
    expect(amounts.toast.error).not.toHaveBeenCalled()
  })

  it('leaves the malt unmarked, and says why, when adding it fails', async () => {
    const { rows, amounts } = await badge({
      addToShoppingList: vi.fn(async () => { throw new Error('Forbidden') }),
    })
    await rows.quickMarkOrdered(0)

    const row = rows.fermentablesData.value[0]
    expect(row.onOrder).toBe(false)
    expect(row.orderAmount).toBe(0)
    expect(row.wantedItemId).toBeUndefined()
    expect(amounts.toast.error).toHaveBeenCalledTimes(1)
    expect(amounts.toast.error).toHaveBeenCalledWith(expect.stringContaining('Pale Ale Malt'))
    expect(amounts.toast.error).toHaveBeenCalledWith(expect.stringContaining('Forbidden'))
  })

  it('keeps the malt on order, and says why, when unmarking fails', async () => {
    const { rows, amounts } = await badge({
      deleteWantedItem: vi.fn(async () => { throw new Error('Not Found') }),
    })
    await rows.quickMarkOrdered(0)
    await rows.quickUnmarkOrdered(0)

    const row = rows.fermentablesData.value[0]
    expect(row.onOrder).toBe(true)
    expect(row.wantedItemId).toBe(950)
    expect(row.orderAmount).toBe(4.5)
    expect(amounts.toast.error).toHaveBeenCalledWith(expect.stringContaining('Not Found'))
  })

  it('unmarks the malt when the shopping list row is removed', async () => {
    const { rows, ledger } = await badge()
    await rows.quickMarkOrdered(0)
    await rows.quickUnmarkOrdered(0)

    expect(ledger.deleteWantedItem).toHaveBeenCalledWith(950)
    expect(rows.fermentablesData.value[0].onOrder).toBe(false)
    expect(rows.fermentablesData.value[0].wantedItemId).toBeUndefined()
  })
})

/**
 * The malt, hop and misc rows' cart button takes the row off the shopping
 * list (#667, item 1). It cleared the row on screen whether or not the
 * removal worked, and a failure went to the console only, so the card said
 * "not on order" over a shopping list that still had the row. A failure now
 * keeps the row on order and says why, as the quick badge does since #664.
 */
describe('the cart "remove from shopping list" buttons (#667)', () => {
  const onOrder = async (ledgerOver: Record<string, unknown> = {}) => {
    const batch = ref<Record<string, unknown>>(structuredClone(BATCH))
    const amounts = {
      save: vi.fn(async () => null as string | null),
      canEdit: () => true,
      toast: { error: vi.fn() },
    }
    const ledger = {
      fetchBatchStock: vi.fn(async () => []),
      fetchWantedItems: vi.fn(async () => []),
      deleteWantedItem: vi.fn(async () => undefined),
      ...ledgerOver,
    }
    const rows = useBatchIngredientRows(batch, ref(1), ledger as never, amounts)
    rows.hydrateFermentablesFromBatch()
    rows.hydrateHopsFromBatch()
    rows.hydrateMiscsFromBatch()
    await flushPromises()
    Object.assign(rows.fermentablesData.value[0], {
      onOrder: true, orderAmount: 5, wantedItemId: 950, supplierProductId: 3,
    })
    Object.assign(rows.hopsData.value[0], {
      onOrder: true, orderAmount: 100, wantedItemId: 960, supplierProductId: 4,
    })
    Object.assign(rows.miscsData.value[0], {
      onOrder: true, orderAmount: 10, wantedItemId: 970, supplierProductId: 5,
    })
    return { rows, amounts, ledger }
  }
  const refused = { deleteWantedItem: vi.fn(async () => { throw new Error('Not enough permissions') }) }

  it('takes each row off the list when the removal works', async () => {
    const { rows, amounts, ledger } = await onOrder()
    await rows.removeFromShoppingList(0)
    await rows.removeHopFromShoppingList(0)
    await rows.removeMiscFromShoppingList(0)

    expect(ledger.deleteWantedItem.mock.calls).toEqual([[950], [960], [970]])
    expect(rows.fermentablesData.value[0]).toMatchObject({ onOrder: false, orderAmount: 0, wantedItemId: undefined })
    expect(rows.hopsData.value[0]).toMatchObject({
      onOrder: false, orderAmount: 0, wantedItemId: undefined, supplierProductId: undefined,
    })
    expect(rows.miscsData.value[0]).toMatchObject({
      onOrder: false, orderAmount: 0, wantedItemId: undefined, supplierProductId: undefined,
    })
    expect(amounts.toast.error).not.toHaveBeenCalled()
  })

  it('keeps the malt on order, and says why, when the removal fails', async () => {
    const { rows, amounts } = await onOrder(refused)
    await rows.removeFromShoppingList(0)

    expect(rows.fermentablesData.value[0]).toMatchObject({ onOrder: true, orderAmount: 5, wantedItemId: 950 })
    expect(amounts.toast.error).toHaveBeenCalledTimes(1)
    expect(amounts.toast.error).toHaveBeenCalledWith(
      'Pale Ale Malt was not removed from the shopping list: Not enough permissions'
    )
  })

  it('keeps the hop on order, with its product, and says why, when the removal fails', async () => {
    const { rows, amounts } = await onOrder(refused)
    await rows.removeHopFromShoppingList(0)

    expect(rows.hopsData.value[0]).toMatchObject({
      onOrder: true, orderAmount: 100, wantedItemId: 960, supplierProductId: 4,
    })
    expect(amounts.toast.error).toHaveBeenCalledWith(
      'Magnum was not removed from the shopping list: Not enough permissions'
    )
  })

  it('keeps the misc on order, with its product, and says why, when the removal fails', async () => {
    const { rows, amounts } = await onOrder(refused)
    await rows.removeMiscFromShoppingList(0)

    expect(rows.miscsData.value[0]).toMatchObject({
      onOrder: true, orderAmount: 10, wantedItemId: 970, supplierProductId: 5,
    })
    expect(amounts.toast.error).toHaveBeenCalledWith(
      'Irish Moss was not removed from the shopping list: Not enough permissions'
    )
  })

  it('clears the row the list holds once the removal answers, if it was read again meanwhile', async () => {
    let answer: () => void = () => {}
    const { rows } = await onOrder({
      deleteWantedItem: vi.fn(() => new Promise<void>((resolve) => { answer = resolve })),
    })
    const pending = rows.removeHopFromShoppingList(0)
    rows.hydrateHopsFromBatch()
    Object.assign(rows.hopsData.value[0], { onOrder: true, orderAmount: 100, wantedItemId: 960 })
    answer()
    await pending

    expect(rows.hopsData.value[0]).toMatchObject({ onOrder: false, wantedItemId: undefined })
  })
})
