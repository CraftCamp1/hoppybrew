/**
 * Typing into and leaving the malt and hop amount boxes (#604): the live
 * totals while typing, and the save when a box is left. Moved out of
 * `useBatchIngredientRows.ts` (#66); see the notes at the top of that file.
 */
import type { Ref } from 'vue'
import {
  typedAmount,
  type EditableIngredientKind,
  type FermentablePlanningRow,
  type HopPlanningRow,
  type IngredientRowsContext,
} from './types'
import { tx } from '@/lib/translate'

/** The typed-but-unsaved amounts, and what a box shows at rest. */
export interface TypedAmounts {
  unsaved: Map<string, number>
  rowKey: (kind: EditableIngredientKind, id: number | undefined) => string
  restingAmount: (kind: EditableIngredientKind, row: { originalAmount: number }) => number
  recalculateFermentablePercentages: (rows: FermentablePlanningRow[]) => void
}

export function amountBoxes(
  { fermentablesData, hopsData, amounts }: IngredientRowsContext,
  { unsaved, rowKey, restingAmount, recalculateFermentablePercentages }: TypedAmounts
) {
  /**
   * Remember that a row's box holds something that is not saved yet -- or
   * forget it, when what is typed is what the box would show anyway (a 5
   * typed over a 4.5 and changed back: the box fires no `change` for that).
   */
  function noteTyped(
    kind: EditableIngredientKind,
    row: { batch_item_id?: number; originalAmount: number },
    amount: number | null
  ) {
    const key = rowKey(kind, row.batch_item_id)
    if (amount === null || amount === restingAmount(kind, row)) unsaved.delete(key)
    else unsaved.set(key, amount)
  }

  /**
   * A key in an amount box: the totals and percentages follow what is typed.
   * Nothing is saved here; `commitAmount` does that when the box is left.
   *
   * A box that holds no amount (emptied on the way to a new number, a lone
   * minus) leaves the row to the box's own `v-model`. It used to be turned
   * into 0 here, which is an amount -- and now that amounts are saved, not
   * one to make up for the brewer.
   */
  function followTyping(kind: EditableIngredientKind, idx: number, event: Event) {
    const row = (kind === 'fermentables' ? fermentablesData : hopsData).value[idx]
    if (!row) return
    const typed = typedAmount(kind, (event.target as HTMLInputElement | null)?.value)
    if (typed !== null) row.amount = typed
    noteTyped(kind, row, typed)
    if (kind === 'fermentables') {
      recalculateFermentablePercentages(fermentablesData.value)
    }
  }

  const onFermentableAmountChange = (idx: number, event: Event) =>
    followTyping('fermentables', idx, event)

  /**
   * A box was left (or Enter pressed) with a new value: save it (#604).
   *
   * - Not an amount (emptied, negative, not a number), or a viewer: the saved
   *   amount goes back in the box and nothing is sent. An emptied box is not
   *   0 kg of malt; a typed 0 is, and is saved.
   * - The saved amount again: nothing is sent.
   * - Refused or failed: the sentence is shown and the saved amount goes back
   *   -- unless something newer has been typed into the box since, which the
   *   failure was not about.
   *
   * The row is looked up again after the save: the answer replaces the batch,
   * and the rows may have been read from it again in the meantime.
   */
  async function commitAmount(
    kind: EditableIngredientKind,
    idx: number,
    event: Event
  ) {
    const rows: Ref<Array<FermentablePlanningRow | HopPlanningRow>> =
      kind === 'fermentables' ? fermentablesData : hopsData
    const row = rows.value[idx]
    if (!row) return
    const id = row.batch_item_id
    const key = rowKey(kind, id)
    const afterChange = () => {
      if (kind === 'fermentables') {
        recalculateFermentablePercentages(fermentablesData.value)
      }
    }
    const putBack = (target: FermentablePlanningRow | HopPlanningRow) => {
      unsaved.delete(key)
      target.amount = restingAmount(kind, target)
      afterChange()
    }

    const typed = typedAmount(kind, (event.target as HTMLInputElement | null)?.value)
    if (typed === null || !amounts.canEdit()) {
      putBack(row)
      return
    }
    if (id == null) {
      putBack(row)
      amounts.toast.error(
        tx('{0} is not on this batch yet, so its amount could not be saved. Reload the page and try again.', [row.name])
      )
      return
    }

    row.amount = typed
    afterChange()
    if (typed === restingAmount(kind, row)) {
      unsaved.delete(key)
      return
    }
    unsaved.set(key, typed)

    const refusal = await amounts.save(kind, id, typed)

    const now = rows.value.find((r) => r.batch_item_id === id)
    const stillTyped = unsaved.get(key) === typed
    if (refusal) {
      amounts.toast.error(refusal)
      if (now && stillTyped) putBack(now)
      return
    }
    if (now) {
      now.originalAmount = typed
      now.savedAmount = typed
    }
    if (stillTyped) unsaved.delete(key)
  }

  const commitFermentableAmount = (idx: number, event: Event) =>
    commitAmount('fermentables', idx, event)
  const commitHopAmount = (idx: number, event: Event) =>
    commitAmount('hops', idx, event)

  // Every key, in whole grams. Nothing is saved here; `commitHopAmount` does.
  const onHopAmountChange = (idx: number, event: Event) =>
    followTyping('hops', idx, event)

  return { onFermentableAmountChange, onHopAmountChange, commitFermentableAmount, commitHopAmount }
}
