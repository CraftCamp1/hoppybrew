/**
 * The planning rows' shopping-list buttons: mark and unmark, the malt's
 * on-order box, and taking a row off the list. Moved out of
 * `useBatchIngredientRows.ts` (#66).
 */
import type { Ref } from 'vue'
import {
  currentRow,
  failureReason,
  type FermentablePlanningRow,
  type IngredientRowsContext,
  type OrderableRow,
} from './types'
import { tx } from '@/lib/translate'

export function shoppingListButtons({
  batch,
  inventoryLedger,
  amounts,
  fermentablesData,
  hopsData,
  miscsData,
}: IngredientRowsContext) {
  /**
   * Take a row off the shopping list: delete its wanted item, then clear the
   * row -- only once the delete has worked (#667). It used to clear the row
   * whatever happened, so a refused or failed delete left the card saying
   * "not on order" over a shopping list that still had the row. A failure
   * keeps the row on order and the toast says why. A hop or misc row also
   * forgets its product, as it always did.
   */
  async function takeOffShoppingList<Row extends OrderableRow>(
    list: Ref<Row[]>,
    idx: number,
    forgetProduct: boolean
  ) {
    const row = list.value[idx]
    if (!row) return
    if (row.wantedItemId) {
      try {
        await inventoryLedger.deleteWantedItem(row.wantedItemId)
      } catch (error) {
        amounts.toast.error(
          tx('{0} was not removed from the shopping list{1}', [row.name, failureReason(error)])
        )
        return
      }
    }
    const now = currentRow(list.value, row)
    if (!now) return
    now.onOrder = false
    now.orderAmount = 0
    now.wantedItemId = undefined
    if (forgetProduct) now.supplierProductId = undefined
  }

  /** The malt row's cart button: off the shopping list, once that worked (#667). */
  const removeFromShoppingList = (idx: number) =>
    takeOffShoppingList(fermentablesData, idx, false)

  /** The malt row as it is once a request answers; see `currentRow`. */
  const currentFermentable = (row: FermentablePlanningRow) =>
    currentRow(fermentablesData.value, row)

  /**
   * Quick mark as ordered (no dialog) -- for items already ordered externally.
   *
   * The row is marked only once the shopping list has taken it (#664): it was
   * marked whether or not the request worked, so a refusal left the card
   * claiming an order that was nowhere on the shopping list.
   */
  const quickMarkOrdered = async (idx: number) => {
    const ferm = fermentablesData.value[idx]
    if (!ferm) return
    const amount = Math.max(ferm.amount - ferm.stockAmount, ferm.amount)
    let created: { id?: number } | null | undefined
    try {
      created = await inventoryLedger.addToShoppingList({
        product_id: ferm.supplierProductId,
        custom_name: ferm.name,
        category: 'fermentable',
        quantity: amount,
        unit: 'kg',
        reason: `Batch planning - ${batch.value.batch_name || 'Unnamed batch'}`,
        priority: 'high',
      })
    } catch (error) {
      amounts.toast.error(
        tx('{0} was not added to the shopping list{1}', [ferm.name, failureReason(error)])
      )
      return
    }
    const now = currentFermentable(ferm)
    if (!now) return
    now.wantedItemId = created?.id
    now.onOrder = true
    now.orderAmount = amount
    now.savedOrderAmount = amount
    now.orderOtherAmount = 0
  }

  /**
   * The malt card's "on order" box was left with a new amount (#628, item 4).
   *
   * The box changed the page only. Its figure is the sum of every open
   * shopping-list row for the malt; the change goes on the newest of them
   * (the one the card's other actions use), so the others keep what they
   * hold. A total that is not more than those others hold cannot be made
   * that way, and is for the Shopping List page. A refusal, or a viewer,
   * puts the saved amount back.
   */
  async function commitFermentableOrderAmount(idx: number, event: Event) {
    const row = fermentablesData.value[idx]
    if (!row) return
    const saved = row.savedOrderAmount ?? row.orderAmount
    const putBack = () => {
      const now = fermentablesData.value.find((r) => r.batch_item_id === row.batch_item_id)
      if (now) now.orderAmount = saved
    }
    const text = (event.target as HTMLInputElement | null)?.value ?? ''
    const typed = text.trim() === '' ? NaN : Number(text)
    if (!Number.isFinite(typed) || typed < 0 || !amounts.canEdit()) {
      putBack()
      return
    }
    const total = Math.round(typed * 1000) / 1000
    if (total === saved) {
      row.orderAmount = saved
      return
    }
    const others = row.orderOtherAmount ?? 0
    if (row.wantedItemId == null || total <= others) {
      putBack()
      amounts.toast.error(
        row.wantedItemId == null
          ? tx('{0} is not on the shopping list yet, so the amount on order could not be saved.', [row.name])
          : tx('{0} kg of {1} is on other shopping-list rows. Change those on the Shopping List.', [others, row.name])
      )
      return
    }
    row.orderAmount = total
    try {
      await inventoryLedger.updateWantedItem(row.wantedItemId, {
        quantity: Math.round((total - others) * 1000) / 1000,
      })
    } catch (error) {
      putBack()
      amounts.toast.error(tx('The amount on order was not saved{0}', [failureReason(error)]))
      return
    }
    const now = fermentablesData.value.find((r) => r.batch_item_id === row.batch_item_id)
    if (now) now.savedOrderAmount = total
  }

  /** The orange badge's unmark: kept on order, and said why, if the removal fails (#664). */
  const quickUnmarkOrdered = (idx: number) => takeOffShoppingList(fermentablesData, idx, false)

  /** The hop row's cart button: off the shopping list, once that worked (#667). */
  const removeHopFromShoppingList = (idx: number) =>
    takeOffShoppingList(hopsData, idx, true)

  /** The misc row's cart button: off the shopping list, once that worked (#667). */
  const removeMiscFromShoppingList = (idx: number) =>
    takeOffShoppingList(miscsData, idx, true)

  return {
    quickMarkOrdered,
    quickUnmarkOrdered,
    commitFermentableOrderAmount,
    removeFromShoppingList,
    removeHopFromShoppingList,
    removeMiscFromShoppingList,
  }
}
