/**
 * What is on hand for the planning rows, as the server answers it
 * (`GET /batches/{id}/stock`).
 *
 * The server finds each ingredient's stock item: by the batch's own link, the
 * recipe's, then the name. The cards used to look it up themselves in a list
 * of all stock, by another rule than the one a brew is taken from stock by.
 */
import type { Ref } from 'vue'
import type { BatchStockKind, BatchStockLine } from '@/composables/inventoryLedger/types'
import { convertUnits } from '@/composables/supplierCost'
import type { FermentablePlanningRow, HopPlanningRow, MiscPlanningRow } from './types'

type StockedRow = FermentablePlanningRow | HopPlanningRow | MiscPlanningRow

export function stockLookup(stockLines: Ref<BatchStockLine[]>) {
  /**
   * Write a row's on-hand figure. What this batch has already taken counts as
   * on hand for its own row: the malt in the mash is not "missing".
   */
  function applyStock(kind: BatchStockKind, row: StockedRow) {
    const line = stockLines.value.find(
      (l) => l.inventory_item_type === kind && l.inventory_item_id === row.batch_item_id
    )
    row.taken = (line != null && line.status !== 'open') || undefined
    const held = line?.on_hand ?? 0
    // The answer counts a misc in grams; its row may be shown in another unit.
    const inRowUnit = kind === 'misc' ? (convertUnits(held, 'g', row.stockUnit) ?? 0) : held
    const onHand = inRowUnit + (row.taken ? Number(row.amount) || 0 : 0)
    row.stockAmount = kind === 'hop' ? Math.round(onHand) : onHand
  }

  return { applyStock }
}
