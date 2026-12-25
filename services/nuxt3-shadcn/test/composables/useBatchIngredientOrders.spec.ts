/**
 * Opening an order dialog pre-selects the best-ranked supplier product and
 * sets the amount to the cheapest packages it is sold in (#39); confirming
 * stores the packages' cost and lists them in the wanted item's notes.
 */
import { describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { nextTick, ref } from 'vue'
import { useBatchIngredientOrders } from '@/composables/useBatchIngredientOrders'
import { useSupplierCatalog, type SupplierProductLite } from '@/composables/useSupplierCatalog'

const DEXTRIN: SupplierProductLite[] = [
  {
    id: 156,
    supplier_id: 2,
    name: 'Crisp Dextrin Malt – Dextrínový slad – 500G',
    category: 'fermentable',
    price: 1.5,
    currency: 'EUR',
    in_stock: true,
  },
  {
    id: 155,
    supplier_id: 2,
    name: 'Crisp Dextrin Malt – Dextrínový slad – 1kg',
    category: 'fermentable',
    package_size: '1',
    package_unit: 'kg',
    package_size_value: 1000,
    price: 2.4,
    price_per_unit: 0.0024,
    currency: 'EUR',
    in_stock: true,
  },
]

const setup = (
  addToShoppingList = vi.fn(async (item: unknown) => ({ id: 7, ...(item as object) }))
) => {
  // The catalogue as loaded; no request goes out.
  const loaded = useSupplierCatalog((path) => path)
  loaded.supplierCatalogProducts.value = DEXTRIN
  const catalog = { ...loaded, ensureSupplierCatalogLoaded: async () => {} }
  const fermentablesData = ref([
    { name: 'Dextrin', amount: 1.2, stockAmount: 0, originalAmount: 1.2, savedAmount: 1.2, percentage: 8, stockUnit: 'kg' as const, onOrder: false, orderAmount: 0 },
  ])
  const hopsData = ref([
    { name: 'Saaz', amount: 50, stockAmount: 0, originalAmount: 50, savedAmount: 50, use: 'Boil', stockUnit: 'g' as const, onOrder: false, orderAmount: 0 },
  ])
  const miscsData = ref([
    { name: 'Irish Moss', amount: 5, stockAmount: 0, originalAmount: 5, unit: 'g', stockUnit: 'g', onOrder: false, orderAmount: 0 },
  ])
  const toast = { error: vi.fn() }
  const linkOrdered = vi.fn()
  const orders = useBatchIngredientOrders(
    ref({ batch_name: 'Autumn' }),
    { fermentablesData, hopsData, miscsData },
    catalog,
    { addToShoppingList } as any,
    toast,
    linkOrdered
  )
  return { linkOrdered, orders, addToShoppingList, fermentablesData, hopsData, miscsData, toast }
}

describe('the fermentable order dialog state', () => {
  it('pre-selects the best match and orders its cheapest packages', async () => {
    const { orders, addToShoppingList } = setup()
    orders.addSingleFermentableToShoppingList(0)
    // Before the catalogue answers: the 0.5 kg fallback.
    expect(orders.orderDialogAmount.value).toBe(1.5)
    await flushPromises()
    await nextTick()

    // The 1 kg row is cheaper per kg, so it ranks first even though the
    // catalogue lists the 500 g first.
    expect(orders.orderDialogSupplierProductId.value).toBe('155')
    expect(orders.fermentablePackageSuggestion.value).toMatchObject({ kind: 'supplier' })
    expect(orders.orderDialogAmount.value).toBeCloseTo(1.5)
    expect(orders.fermentableEstimatedCost.value?.amount).toBeCloseTo(3.9)

    await orders.confirmAddToShoppingList()
    const item = addToShoppingList.mock.calls[0][0] as any
    expect(item).toMatchObject({ product_id: 155, quantity: 1.5, unit: 'kg' })
    expect(item.estimated_cost).toBeCloseTo(3.9)
    expect(item.notes).toBe(
      'Required: 1.2kg, In stock: 0kg Packages: 1 × 1 kg + 1 × 500 g (supplier sizes, some from product names).'
    )
  })

  it('starts from all the batch needs, and prices only what is missing when that is chosen', async () => {
    const { orders, fermentablesData, hopsData } = setup()
    fermentablesData.value[0].stockAmount = 0.8
    orders.addSingleFermentableToShoppingList(0)
    await flushPromises()
    await nextTick()
    expect(orders.orderDialogAmount.value).toBeCloseTo(1.5)
    expect(orders.fermentableShortSuggestion.value).toMatchObject({ kind: 'supplier', total: 0.5 })
    orders.orderDialogAmount.value = 0.5
    expect(orders.fermentableEstimatedCost.value?.amount).toBeCloseTo(1.5)

    // Enough on the shelf still orders the batch its own; stock below zero is owed too.
    hopsData.value[0].stockAmount = 80
    orders.openHopOrderDialog(0)
    expect(orders.hopOrderDialogAmount.value).toBe(50)
    expect(orders.hopShortSuggestion.value).toMatchObject({ kind: 'covered' })
    hopsData.value[0].stockAmount = -40
    orders.openHopOrderDialog(0)
    expect(orders.hopOrderDialogAmount.value).toBe(100)
    expect(orders.hopShortSuggestion.value).toBeNull()
  })

  it('leaves a typed amount alone and estimates it per unit', async () => {
    const { orders } = setup()
    orders.addSingleFermentableToShoppingList(0)
    await flushPromises()
    await nextTick()
    orders.orderDialogAmount.value = 3
    await nextTick()
    expect(orders.orderDialogAmount.value).toBe(3)
    expect(orders.fermentableEstimatedCost.value?.amount).toBeCloseTo(7.2)
  })
})

/**
 * What arrives is stocked under the shop's name, so the product ordered is
 * linked to the ingredient it was ordered for: that is how brew day finds it.
 */
describe('linking the product that was ordered', () => {
  const order = async (state: ReturnType<typeof setup>) => {
    state.orders.addSingleFermentableToShoppingList(0)
    await flushPromises()
    await nextTick()
    await state.orders.confirmAddToShoppingList()
  }

  it('links it when there is none of the ingredient in stock', async () => {
    const state = setup()
    await order(state)
    expect(state.linkOrdered.mock.calls).toEqual([['fermentable', 'Dextrin', 155]])
  })

  it('leaves what is in stock found as it was', async () => {
    const state = setup()
    state.fermentablesData.value[0].stockAmount = 0.2
    await order(state)
    expect(state.linkOrdered).not.toHaveBeenCalled()
  })

  it('links nothing when the shopping list refused the order', async () => {
    const state = setup(vi.fn(async (): Promise<{ id: number }> => { throw new Error('No') }))
    await order(state)
    expect(state.linkOrdered).not.toHaveBeenCalled()
  })
})

/**
 * Confirming an order dialog when the shopping list refuses the row (#667).
 * The malt dialog marked the malt on order anyway ("for demo purposes") and
 * closed; the hop and misc dialogs stayed open without a word. Each now
 * leaves the row as it was, keeps the dialog open with what was chosen, and
 * says why.
 */
describe('an order dialog whose row the shopping list refuses (#667)', () => {
  const refusing = () => vi.fn(async (): Promise<{ id: number }> => {
    throw new Error('Not enough permissions')
  })

  it('leaves the malt unmarked, keeps the dialog open and says why', async () => {
    const { orders, fermentablesData, toast } = setup(refusing())
    orders.addSingleFermentableToShoppingList(0)
    await flushPromises()
    await orders.confirmAddToShoppingList()

    expect(fermentablesData.value[0]).toMatchObject({ onOrder: false, orderAmount: 0 })
    expect(orders.orderDialogOpen.value).toBe(true)
    expect(orders.orderDialogLoading.value).toBe(false)
    expect(toast.error).toHaveBeenCalledWith(
      'Dextrin was not added to the shopping list: Not enough permissions'
    )
  })

  it('leaves the hop unmarked, keeps the dialog open and says why', async () => {
    const { orders, hopsData, toast } = setup(refusing())
    orders.openHopOrderDialog(0)
    await flushPromises()
    await orders.confirmAddHopToShoppingList()

    expect(hopsData.value[0]).toMatchObject({ onOrder: false, orderAmount: 0 })
    expect(orders.hopOrderDialogOpen.value).toBe(true)
    expect(toast.error).toHaveBeenCalledWith(
      'Saaz was not added to the shopping list: Not enough permissions'
    )
  })

  it('leaves the misc unmarked, keeps the dialog open and says why', async () => {
    const { orders, miscsData, toast } = setup(refusing())
    orders.openMiscOrderDialog(0)
    await flushPromises()
    await orders.confirmAddMiscToShoppingList()

    expect(miscsData.value[0]).toMatchObject({ onOrder: false, orderAmount: 0 })
    expect(orders.miscOrderDialogOpen.value).toBe(true)
    expect(toast.error).toHaveBeenCalledWith(
      'Irish Moss was not added to the shopping list: Not enough permissions'
    )
  })

  it('marks each row on order and closes its dialog when the list takes it', async () => {
    const { orders, fermentablesData, hopsData, miscsData, toast } = setup()
    orders.addSingleFermentableToShoppingList(0)
    await flushPromises()
    await orders.confirmAddToShoppingList()
    orders.openHopOrderDialog(0)
    await flushPromises()
    await orders.confirmAddHopToShoppingList()
    orders.openMiscOrderDialog(0)
    await flushPromises()
    await orders.confirmAddMiscToShoppingList()

    expect(fermentablesData.value[0]).toMatchObject({ onOrder: true, wantedItemId: 7 })
    expect(hopsData.value[0]).toMatchObject({ onOrder: true, wantedItemId: 7 })
    expect(miscsData.value[0]).toMatchObject({ onOrder: true, wantedItemId: 7 })
    expect(orders.orderDialogOpen.value).toBe(false)
    expect(orders.hopOrderDialogOpen.value).toBe(false)
    expect(orders.miscOrderDialogOpen.value).toBe(false)
    expect(toast.error).not.toHaveBeenCalled()
  })
})
