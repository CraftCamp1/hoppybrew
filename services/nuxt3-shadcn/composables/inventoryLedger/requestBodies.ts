/**
 * What the inventory ledger sends: each form turned into the body its endpoint
 * declares (#538).
 *
 * Internal to `composables/useInventoryLedger`, which is the public face of
 * these modules and re-exports what callers use. This folder is not
 * auto-imported by Nuxt (only the top level of `composables/` is).
 */

import type {
  AdjustmentBody,
  AdjustmentInput,
  CreateWantedItem,
  MarkAsOrderedInput,
  MarkAsShippedInput,
  PurchaseTransactionBody,
  PurchaseTransactionInput,
  ReceiveOrderInput,
  UsageTransactionBody,
  UsageTransactionInput,
  WantedItemUpdateInput,
} from './types'

// =============================================================================
// Request bodies (#538)
// =============================================================================
//
// The record dialogs bind their inputs straight to the forms above, so a field
// the brewer left empty arrives here as `''` (a text or date input, or a number
// input that was cleared) or `undefined`/`null`. The server's `Optional[date]`
// and `Optional[int]` refuse `''` with a 422 -- which is why Record Purchase
// always failed: its form starts with `manufacture_date: ''`. An id of 0 is no
// id either: the Batch ID field used to start at 0, and `POST .../use` answered
// "Batch not found". So every optional field goes out as its value or `null`,
// and only the keys each endpoint declares are sent (it refuses any other).

const isBlank = (value: unknown): boolean =>
  value === undefined ||
  value === null ||
  (typeof value === 'string' && value.trim() === '') ||
  (typeof value === 'number' && Number.isNaN(value))

/** An optional text or date field: its value, or `null` when left empty. */
const optionalText = (value: unknown): string | null =>
  isBlank(value) ? null : String(value)

/** An optional id: a positive whole number, or `null` (empty, 0, or no number). */
const optionalId = (value: unknown): number | null => {
  if (isBlank(value)) return null
  const id = Number(value)
  return Number.isInteger(id) && id > 0 ? id : null
}

export const purchaseRequestBody = (
  form: PurchaseTransactionInput
): PurchaseTransactionBody => {
  const body: PurchaseTransactionBody = {
    stock_item_id: form.stock_item_id,
    quantity: form.quantity,
    unit: form.unit,
    unit_cost: form.unit_cost,
    supplier_id: optionalId(form.supplier_id),
    supplier_name: optionalText(form.supplier_name),
    lot_number: optionalText(form.lot_number),
    expiry_date: optionalText(form.expiry_date),
    manufacture_date: optionalText(form.manufacture_date),
    order_id: optionalId(form.order_id),
    order_reference: optionalText(form.order_reference),
    transaction_date: optionalText(form.transaction_date),
    notes: optionalText(form.notes),
  }
  // Not nullable on the server (it defaults to EUR): left out when empty.
  if (!isBlank(form.currency)) body.currency = form.currency
  return body
}

export const usageRequestBody = (form: UsageTransactionInput): UsageTransactionBody => ({
  stock_item_id: form.stock_item_id,
  batch_id: optionalId(form.batch_id),
  quantity: form.quantity,
  unit: form.unit,
  lot_number: optionalText(form.lot_number),
  notes: optionalText(form.notes),
})

export const adjustmentRequestBody = (form: AdjustmentInput): AdjustmentBody => ({
  stock_item_id: form.stock_item_id,
  new_quantity: form.new_quantity,
  unit: form.unit,
  reason: form.reason,
  location: optionalText(form.location),
  notes: optionalText(form.notes),
})

/** An optional amount: its value (0 included), or `null` when left empty. */
const optionalNumber = (value: unknown): number | null => {
  if (isBlank(value)) return null
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

/** The shopping-list fields, each with how an empty value is sent. */
type FieldKind = 'id' | 'text' | 'number' | 'choice' | 'value'
const cleanField = (kind: FieldKind, value: unknown): unknown => {
  switch (kind) {
    case 'id':
      return optionalId(value)
    case 'text':
      return optionalText(value)
    case 'number':
      return optionalNumber(value)
    default:
      return value
  }
}

/**
 * The declared keys of `form`, each cleaned by its kind. A `choice` (an enum
 * the server will not take as `null`) that is empty is left out, as is every
 * key that is `undefined`; a `value` goes as it is.
 */
const pickFields = (
  form: object,
  fields: Record<string, FieldKind>
): Record<string, unknown> => {
  const source = form as Record<string, unknown>
  const body: Record<string, unknown> = {}
  for (const [key, kind] of Object.entries(fields)) {
    const value = source[key]
    if (value === undefined) continue
    if (kind === 'choice' && isBlank(value)) continue
    body[key] = cleanField(kind, value)
  }
  return body
}

/** What `WantedItemBase` declares, for `POST` and (with the order fields) `PUT`. */
const WANTED_ITEM_FIELDS: Record<string, FieldKind> = {
  product_id: 'id',
  stock_item_id: 'id',
  custom_name: 'text',
  category: 'choice',
  quantity: 'value',
  unit: 'text',
  priority: 'choice',
  reason: 'text',
  recipe_id: 'id',
  price_notes: 'text',
  estimated_cost: 'number',
  ordered_from_supplier_id: 'id',
  notes: 'text',
}

/** What `WantedItemUpdate` declares on top. */
const WANTED_ITEM_UPDATE_FIELDS: Record<string, FieldKind> = {
  ...WANTED_ITEM_FIELDS,
  order_reference: 'text',
  order_cost: 'number',
  tracking_number: 'text',
  expected_delivery: 'text',
  status: 'choice',
}

/** Body of `POST /inventory/wanted`. */
export const wantedItemRequestBody = (item: CreateWantedItem) =>
  pickFields(item, WANTED_ITEM_FIELDS)

/**
 * Body of `PUT /inventory/wanted/{id}`. Only the keys given are sent, so the
 * rest are left alone; one given empty is sent as `null` and cleared.
 */
export const wantedItemUpdateRequestBody = (updates: WantedItemUpdateInput) =>
  pickFields(updates, WANTED_ITEM_UPDATE_FIELDS)

/** Body of `POST /inventory/wanted/{id}/order`. The supplier is required. */
export const markAsOrderedRequestBody = (form: MarkAsOrderedInput) => ({
  supplier_id: optionalId(form.supplier_id),
  order_reference: optionalText(form.order_reference),
  order_cost: optionalNumber(form.order_cost),
  notes: optionalText(form.notes),
})

/**
 * Body of `POST /inventory/wanted/{id}/ship`. An empty expected delivery was
 * sent as `''` and refused (#538).
 */
export const markAsShippedRequestBody = (form: MarkAsShippedInput) => ({
  tracking_number: optionalText(form.tracking_number),
  expected_delivery: optionalText(form.expected_delivery),
  notes: optionalText(form.notes),
})

/**
 * Body of `POST /inventory/wanted/{id}/receive`. Receiving without both an
 * expiry and a manufacture date was refused, as Record Purchase was (#538).
 */
export const receiveOrderRequestBody = (form: ReceiveOrderInput) => {
  const body: Record<string, unknown> = {
    received_quantity: form.received_quantity,
    unit: form.unit,
    unit_cost: form.unit_cost,
    lot_number: optionalText(form.lot_number),
    expiry_date: optionalText(form.expiry_date),
    manufacture_date: optionalText(form.manufacture_date),
    storage_location: optionalText(form.storage_location),
    stock_item_name: optionalText(form.stock_item_name),
    notes: optionalText(form.notes),
  }
  // Not nullable on the server (it defaults to true): left out when unset.
  if (typeof form.create_stock_item === 'boolean') body.create_stock_item = form.create_stock_item
  return body
}
