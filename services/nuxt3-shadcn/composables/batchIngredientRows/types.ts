/**
 * The planning card's ingredient rows: their shapes, the amount a box shows
 * and the small helpers every part of `useBatchIngredientRows` shares.
 * Moved out of `useBatchIngredientRows.ts` (#66), which still exports every
 * name it did.
 */
import type { Ref } from 'vue'
import type { useInventoryLedger } from '@/composables/useInventoryLedger'

/** The two lists whose amounts are edited on the planning card. */
export type EditableIngredientKind = 'fermentables' | 'hops'

/** How an amount typed on the planning card is saved (#604). */
export interface IngredientAmountSaves {
  /**
   * Save `amount` on the batch's own row. Resolves the sentence to show when
   * it was not saved, or null when it was.
   */
  save: (
    kind: EditableIngredientKind,
    ingredientId: number,
    amount: number
  ) => Promise<string | null>
  /** False for a viewer: the API refuses a viewer's write. */
  canEdit: () => boolean
  toast: { error: (message: string) => unknown }
}

/**
 * An amount as its box shows it and as the server saves a scaled one
 * (`batch_service.SCALED_KINDS`): malt to 10 g, hops to a whole gram, a half
 * going up. An amount too small to show is left exact rather than rounded to
 * 0, which would turn an addition into "leave it out".
 */
export function shownAmount(kind: EditableIngredientKind, exact: number): number {
  if (!Number.isFinite(exact)) return 0
  const rounded = kind === 'hops' ? Math.round(exact) : parseFloat(exact.toFixed(2))
  return rounded === 0 && exact > 0 ? exact : rounded
}

/** What a box holds as an amount, or null when it is not one. */
export function typedAmount(kind: EditableIngredientKind, text: unknown): number | null {
  const trimmed = String(text ?? '').trim()
  if (trimmed === '') return null
  const amount = Number(trimmed)
  if (!Number.isFinite(amount) || amount < 0) return null
  return kind === 'hops' ? Math.round(amount) : amount
}

export type FermentablePlanningRow = {
  batch_item_id?: number
  name: string
  amount: number
  originalAmount: number
  savedAmount: number
  percentage: number
  type?: string
  color?: number
  stockAmount: number
  stockUnit: 'kg'
  /** This batch took it from stock already. */
  taken?: boolean
  onOrder: boolean
  orderAmount: number
  /** What the shopping list holds, as last read or saved: the box's undo. */
  savedOrderAmount?: number
  /** The part of `orderAmount` on rows other than `wantedItemId` (#628). */
  orderOtherAmount?: number
  wantedItemId?: number
  supplierProductId?: number
}

export type HopPlanningRow = {
  batch_item_id?: number
  name: string
  amount: number
  originalAmount: number
  savedAmount: number
  alpha?: number
  use: string
  time?: number
  ibu?: number
  stockAmount: number
  stockUnit: 'g'
  /** This batch took it from stock already. */
  taken?: boolean
  onOrder: boolean
  orderAmount: number
  wantedItemId?: number
  supplierProductId?: number
}

export type MiscPlanningRow = {
  batch_item_id?: number
  name: string
  amount: number
  originalAmount: number
  unit: string
  type?: string
  use?: string
  time?: number
  stockAmount: number
  stockUnit: string
  /** This batch took it from stock already. */
  taken?: boolean
  onOrder: boolean
  orderAmount: number
  wantedItemId?: number
  supplierProductId?: number
}

export type BoilScheduleItem = {
  kind: 'hop' | 'misc'
  time: number
  tooltip: string
}

export type BoilScheduleGroup = {
  time: number
  items: BoilScheduleItem[]
}

/** What a malt, hop and misc row share about the shopping list. */
export type OrderableRow = Pick<
  MiscPlanningRow,
  'batch_item_id' | 'name' | 'onOrder' | 'orderAmount' | 'wantedItemId' | 'supplierProductId'
>

/** The reason a request failed, for a toast: the server's sentence when there is one. */
export const failureReason = (error: unknown) => {
  const reason = (error as { message?: string } | null)?.message
  return reason ? `: ${reason}` : '.'
}

/**
 * A planning row as it is once a request answers: the same row, or the one
 * that replaced it if the list was read from the batch again meanwhile.
 */
export function currentRow<Row extends { batch_item_id?: number }>(
  list: Row[],
  row: Row
): Row | undefined {
  return (
    list.find((r) => r === row) ??
    (row.batch_item_id == null
      ? undefined
      : list.find((r) => r.batch_item_id === row.batch_item_id))
  )
}

/** The saved product links, by kind and ingredient name. */
export type IngredientSourcing = Partial<Record<'fermentable' | 'hop' | 'misc', Record<string, number>>>

/** The fields of the batch the parts below read. */
export interface IngredientRowsBatch {
  id?: number | string | null
  batch_name?: string | null
  ingredient_sourcing?: IngredientSourcing | null
}

/**
 * What the rows are read from: the batch's name (for the shopping list), its
 * own ingredient lists and its saved product links. A `Batch` fits, and so
 * does a plain record (the specs mount it with one). The lists are read field
 * by field, so they stay `unknown` here (#239).
 */
export interface BatchIngredientSource extends IngredientRowsBatch {
  inventory_fermentables?: unknown
  inventory_hops?: unknown
  inventory_miscs?: unknown
}

/** What the parts of `useBatchIngredientRows` share (#66). */
export interface IngredientRowsContext {
  batch: Ref<IngredientRowsBatch | null | undefined>
  inventoryLedger: ReturnType<typeof useInventoryLedger>
  amounts: IngredientAmountSaves
  fermentablesData: Ref<FermentablePlanningRow[]>
  hopsData: Ref<HopPlanningRow[]>
  miscsData: Ref<MiscPlanningRow[]>
}
