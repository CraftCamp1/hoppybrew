/**
 * The ingredient rows of the planning phase -- fermentables, hops and miscs --
 * with what is on hand, what is on the shopping list, and the boil schedule
 * derived from them.
 *
 * Extracted from `BatchPlanningPhase.vue` (#66) with no change in behaviour.
 * The rows are hydrated from the batch's frozen ingredient copies, scaled by
 * the planner's scale factor, matched against a read-only stock snapshot and
 * the shopping list, and edited in place by the ingredient cards (`v-model`).
 *
 * The parent calls this right after `useBatchWaterVolumes`, so the two scale
 * watchers here are registered after the water card's, as they always were,
 * and the parent still decides when to (re)hydrate: on mount and whenever the
 * batch changes.
 *
 * The malt and hop amounts are saved (#604). They were not: the boxes changed
 * the page only, so a reload showed the old amount and brew day weighed out
 * the old one. A row now carries three amounts:
 *
 * - `originalAmount`: what the batch's own row holds, exactly;
 * - `savedAmount`: the same, as the box shows it (to 10 g of malt, to a whole
 *   gram of hops);
 * - `amount`: what the box holds -- the saved amount, a preview of it at the
 *   size being typed (`scaleFactor`), or what the brewer is typing.
 *
 * `onFermentableAmountChange` / `onHopAmountChange` follow each key, for the
 * live percentages and totals; `commitFermentableAmount` / `commitHopAmount`
 * run when the box is left and save through `amounts.save`. A failed save
 * says so and puts the saved amount back.
 *
 * The parts live in `composables/batchIngredientRows/` (#66): the shapes and
 * shared helpers (`types.ts`), on-hand lookups (`stock.ts`), the amount boxes
 * (`amounts.ts`), the shopping-list buttons and read (`shoppingList.ts`,
 * `shoppingSync.ts`), the supplier links (`sourcing.ts`) and the boil
 * schedule (`boilSchedule.ts`). This file holds the rows, reads them from
 * the batch and registers the three scale watchers, in the order they
 * always were.
 */
import { computed, ref, watch, type Ref } from 'vue'
import type { useInventoryLedger } from '@/composables/useInventoryLedger'
import {
  shownAmount,
  type BatchIngredientSource,
  type EditableIngredientKind,
  type FermentablePlanningRow,
  type HopPlanningRow,
  type IngredientAmountSaves,
  type IngredientRowsContext,
  type MiscPlanningRow,
  type StockItemLite,
} from './batchIngredientRows/types'
import { isBackSweetenRow } from '@/lib/must'
import { stockLookup } from './batchIngredientRows/stock'
import { amountBoxes } from './batchIngredientRows/amounts'
import { shoppingListButtons } from './batchIngredientRows/shoppingList'
import { shoppingListSync } from './batchIngredientRows/shoppingSync'
import { supplierLinks } from './batchIngredientRows/sourcing'
import { boilSchedule } from './batchIngredientRows/boilSchedule'

export { currentRow, failureReason, shownAmount } from './batchIngredientRows/types'
export type {
  BatchIngredientSource,
  BoilScheduleGroup,
  BoilScheduleItem,
  EditableIngredientKind,
  FermentablePlanningRow,
  HopPlanningRow,
  IngredientAmountSaves,
  MiscPlanningRow,
  StockItemLite,
} from './batchIngredientRows/types'

export function useBatchIngredientRows(
  batch: Ref<BatchIngredientSource | null | undefined>,
  scaleFactor: Ref<number>,
  inventoryLedger: ReturnType<typeof useInventoryLedger>,
  amounts: IngredientAmountSaves
) {
  // Flag to track if we've synced the shopping list
  const shoppingListSynced = ref(false)

  // Amounts that are typed but not saved yet, by row: `hops:41` -> 33. A row
  // in here keeps what its box holds when the rows are read from the batch
  // again or a new size is previewed -- another save's answer must not take
  // the digits out from under the brewer.
  const unsaved = new Map<string, number>()
  const rowKey = (kind: EditableIngredientKind, id: number | undefined) =>
    `${kind}:${id ?? 'new'}`

  /** The amount a row's box shows when nothing is being typed into it. */
  const restingAmount = (
    kind: EditableIngredientKind,
    row: { originalAmount: number }
  ) => shownAmount(kind, row.originalAmount * scaleFactor.value)

  const stockItemsSnapshot = ref<StockItemLite[]>([])
  const { getStockAmountByName, resolveStockAmount, getStockAmountByNameInUnit } =
    stockLookup(stockItemsSnapshot)

  function recalculateFermentablePercentages(rows: FermentablePlanningRow[]) {
    const total = rows.reduce((sum, f) => sum + (Number(f.amount) || 0), 0)
    rows.forEach((f) => {
      f.percentage = total > 0 ? parseFloat(((f.amount / total) * 100).toFixed(1)) : 0
    })
  }

  function hydrateFermentablesFromBatch() {
    // What a cider was back-sweetened with is a row of the batch too, but not
    // of the bill this card plans and shops for (lib/must.ts).
    const source = ((batch.value?.inventory_fermentables || []) as Record<string, unknown>[]).filter(
      (item) => !isBackSweetenRow(item as { stage?: string | null })
    )
    const rows: FermentablePlanningRow[] = source.map((item) => {
      const originalAmount = Number(item.amount || 0)
      const batchItemId = item.id != null ? Number(item.id) : undefined
      const typed = unsaved.get(rowKey('fermentables', batchItemId))
      return {
        batch_item_id: batchItemId,
        name: String(item.name || 'Unnamed fermentable'),
        amount: typed ?? restingAmount('fermentables', { originalAmount }),
        originalAmount,
        savedAmount: shownAmount('fermentables', originalAmount),
        percentage: 0,
        type: item.type ? String(item.type) : undefined,
        color: item.color != null ? Number(item.color) : undefined,
        stockAmount: getStockAmountByName(String(item.name || ''), 'kg'),
        stockUnit: 'kg',
        onOrder: false,
        orderAmount: 0,
        wantedItemId: undefined,
        supplierProductId: undefined,
      }
    })

    recalculateFermentablePercentages(rows)
    fermentablesData.value = rows
    shoppingListSynced.value = false
    void syncShoppingListWithFermentables()
  }

  function hydrateHopsFromBatch() {
    const source = (batch.value?.inventory_hops || []) as Record<string, unknown>[]
    const rows: HopPlanningRow[] = source.map((item) => {
      // Hop amounts are persisted in grams (Brewfather convention; the
      // inventory_hops row carries no unit), and the planner displays whole
      // grams. `originalAmount` is the row's exact amount, so a previewed
      // size is worked out from what the server will scale.
      const originalAmount = Number(item.amount || 0)
      const batchItemId = item.id != null ? Number(item.id) : undefined
      const typed = unsaved.get(rowKey('hops', batchItemId))
      return {
        batch_item_id: batchItemId,
        name: String(item.name || 'Unnamed hop'),
        amount: typed ?? restingAmount('hops', { originalAmount }),
        originalAmount,
        savedAmount: shownAmount('hops', originalAmount),
        alpha: item.alpha != null ? Number(item.alpha) : undefined,
        use: String(item.use || 'Boil'),
        time: item.time != null ? Number(item.time) : undefined,
        ibu: item.ibu != null ? Number(item.ibu) : undefined,
        stockAmount: Math.round(getStockAmountByName(String(item.name || ''), 'g')),
        stockUnit: 'g',
        onOrder: false,
        orderAmount: 0,
        wantedItemId: undefined,
        supplierProductId: undefined,
      }
    })

    hopsData.value = rows
    shoppingListSynced.value = false
    void syncShoppingListWithFermentables()
  }

  const miscsData = ref<MiscPlanningRow[]>([])
  const miscs = computed(() => miscsData.value)

  const isWaterAgent = (type?: string) =>
    ['water agent', 'water_agent'].includes((type ?? '').toLowerCase().trim())

  const waterMiscs = computed(() =>
    miscsData.value.map((m, i) => ({ ...m, _idx: i })).filter((m) => isWaterAgent(m.type)))

  const regularMiscs = computed(() =>
    miscsData.value.map((m, i) => ({ ...m, _idx: i })).filter((m) => !isWaterAgent(m.type)))


  function hydrateMiscsFromBatch() {
    const source = (batch.value?.inventory_miscs || []) as Record<string, unknown>[]
    const rows: MiscPlanningRow[] = source.map((item) => {
      const originalAmount = Number(item.amount || 0)
      const unit = String(item.unit || 'g')
      return {
        batch_item_id: item.id != null ? Number(item.id) : undefined,
        name: String(item.name || 'Unnamed misc'),
        amount: miscAmountAt(originalAmount),
        originalAmount,
        unit,
        type: item.type ? String(item.type) : undefined,
        use: item.use ? String(item.use) : undefined,
        time: item.time != null ? Number(item.time) : undefined,
        stockAmount: getStockAmountByNameInUnit(String(item.name || ''), unit),
        stockUnit: unit,
        onOrder: false,
        orderAmount: 0,
        wantedItemId: undefined,
        supplierProductId: undefined,
      }
    })

    miscsData.value = rows
    shoppingListSynced.value = false
    void syncShoppingListWithFermentables()
  }

  /**
   * A misc amount at the size being typed, to two decimals -- what the
   * server saves for a scaled misc (`batch_service.SCALED_KINDS`).
   *
   * Grams used to be rounded to a whole one here. The batch's misc amounts
   * were integers then; since `0089_column_types` they are floats, and a
   * 2.5 g misc shown as "3g" is not what brew day weighs out.
   */
  function miscAmountAt(originalAmount: number) {
    return shownAmount('fermentables', originalAmount * scaleFactor.value)
  }

  // The miscs follow a typed size like the malts and hops (#604). They were
  // only scaled when the rows were read from the batch, so the preview showed
  // scaled malts beside unscaled finings -- and the server scales all three.
  watch(scaleFactor, () => {
    miscsData.value = miscsData.value.map((m) => ({
      ...m,
      amount: miscAmountAt(m.originalAmount),
    }))
  })

  async function fetchStockSnapshot() {
    try {
      // Keep this as a single snapshot fetch; batch planning uses it read-only.
      stockItemsSnapshot.value = await inventoryLedger.fetchStockItems({
        active_only: true,
        limit: 500,
      })
    } catch {
      stockItemsSnapshot.value = []
    }
  }

  // Reactive fermentables with editable amounts (hydrated from batch)
  const fermentablesData = ref<FermentablePlanningRow[]>([])

  // Watch for scale factor changes to preview the fermentables at the size
  // being typed. A row whose box is being typed into keeps what it holds.
  watch(scaleFactor, () => {
    fermentablesData.value = fermentablesData.value.map(f => ({
      ...f,
      amount: unsaved.has(rowKey('fermentables', f.batch_item_id))
        ? f.amount
        : restingAmount('fermentables', f),
    }))
    recalculateFermentablePercentages(fermentablesData.value)
  })

  // Computed alias for template compatibility
  const fermentables = computed(() => fermentablesData.value)

  // `Number(...) || 0`: while a box is empty its row's amount is `''`, not a
  // number (the box's `v-model.number` writes what it holds). Added as it was,
  // that made the total a string, and `.toFixed` threw in the middle of a
  // render the moment a malt box was emptied.
  const fermentablesWeight = computed(() => {
    return fermentables.value
      .reduce((total, f) => total + (Number(f.amount) || 0), 0)
      .toFixed(2)
  })

  // Fermentables that need shopping (stock < required and not on order with enough)
  const fermentablesNeedShopping = computed(() => {
    return fermentables.value.filter(f => {
      const totalAvailable = f.stockAmount + (f.onOrder ? f.orderAmount : 0)
      return totalAvailable < f.amount
    })
  })

  // Fermentables that are on order
  const fermentablesOnOrder = computed(() => {
    return fermentables.value.filter(f => f.onOrder)
  })


  // Reactive hops with editable amounts (hydrated from batch)
  const hopsData = ref<HopPlanningRow[]>([])

  // Watch for scale factor changes to preview the hops at the size being
  // typed. A row whose box is being typed into keeps what it holds.
  watch(scaleFactor, () => {
    hopsData.value = hopsData.value.map(h => ({
      ...h,
      amount: unsaved.has(rowKey('hops', h.batch_item_id))
        ? h.amount
        : restingAmount('hops', h),
    }))
  })

  // The parts that act on the rows (#66), made once all three lists exist.
  const rows: IngredientRowsContext = {
    batch,
    inventoryLedger,
    amounts,
    fermentablesData,
    hopsData,
    miscsData,
  }
  const { onFermentableAmountChange, onHopAmountChange, commitFermentableAmount, commitHopAmount } =
    amountBoxes(rows, { unsaved, rowKey, restingAmount, recalculateFermentablePercentages })
  const {
    quickMarkOrdered,
    quickUnmarkOrdered,
    commitFermentableOrderAmount,
    removeFromShoppingList,
    removeHopFromShoppingList,
    removeMiscFromShoppingList,
  } = shoppingListButtons(rows)
  const { syncShoppingListWithFermentables } = shoppingListSync(rows, shoppingListSynced)
  const { applySourcingFromBatch, linkSupplierProduct, unlinkSupplierProduct } =
    supplierLinks(rows, resolveStockAmount)

  // Computed alias for template compatibility
  const hops = computed(() => hopsData.value)

  const boilHops = computed(() => hopsData.value.filter(h => h.use === 'Boil'))

  // Count hops on order
  const hopsOnOrderCount = computed(() => hopsData.value.filter(h => h.onOrder).length)


  // `Number(...) || 0` for the reason given on `fermentablesWeight`: an
  // emptied box used to turn this total into text ("045").
  const hopsWeight = computed(() => {
    return hops.value.reduce((total, h) => total + (Number(h.amount) || 0), 0)
  })

  const { boilScheduleGroups } = boilSchedule(boilHops, miscs)



  return {
    fermentablesData,
    hopsData,
    miscsData,
    fermentablesWeight,
    fermentablesNeedShopping,
    fermentablesOnOrder,
    hopsWeight,
    hopsOnOrderCount,
    waterMiscs,
    regularMiscs,
    boilScheduleGroups,
    fetchStockSnapshot,
    hydrateFermentablesFromBatch,
    hydrateHopsFromBatch,
    hydrateMiscsFromBatch,
    applySourcingFromBatch,
    linkSupplierProduct,
    unlinkSupplierProduct,
    onFermentableAmountChange,
    onHopAmountChange,
    commitFermentableAmount,
    commitHopAmount,
    quickMarkOrdered,
    quickUnmarkOrdered,
    commitFermentableOrderAmount,
    removeFromShoppingList,
    removeHopFromShoppingList,
    removeMiscFromShoppingList,
  }
}
