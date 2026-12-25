/**
 * The inventory ledger's types: stock items, transactions, the shopping list,
 * the record forms and their bodies, stock counts and the dashboard.
 *
 * Internal to `composables/useInventoryLedger`, which is the public face of
 * these modules and re-exports what callers use. This folder is not
 * auto-imported by Nuxt (only the top level of `composables/` is).
 */


export interface StockItem {
  id: number
  product_id?: number
  library_fermentable_id?: number
  library_hop_id?: number
  library_yeast_id?: number
  library_misc_id?: number
  name: string
  category: string
  subcategory?: string
  default_unit: string
  reorder_point?: number
  reorder_quantity?: number
  storage_location?: string
  storage_notes?: string
  preferred_supplier_id?: number
  notes?: string
  is_active: boolean
  created_at: string
  updated_at: string
  // Computed fields (from API)
  current_stock?: number
  current_stock_unit?: string
  average_cost?: number
  nearest_expiry?: string
  last_purchase_date?: string
  last_usage_date?: string
  is_low_stock?: boolean
  product_name?: string
  supplier_name?: string
}

/** The kinds of ingredient a batch has, as stock names them. */
export type BatchStockKind = 'hop' | 'fermentable' | 'yeast' | 'misc'

/** One of a batch's ingredients with its stock (`GET /batches/{id}/stock`). */
export interface BatchStockLine {
  inventory_item_type: BatchStockKind
  inventory_item_id: number
  name?: string | null
  amount?: number | null
  /** What `amount` is in; null when the batch does not say. */
  unit?: string | null
  /** What is on hand: kg for a fermentable, g for a hop or misc. */
  on_hand: number
  /** What it is taken from: the batch's link, the recipe's, or its name. */
  stock_item?: { id: number; name: string; unit: string; on_hand: number } | null
  matched_by?: 'product' | 'recipe' | 'name' | null
  /** `imported`: a Brewfather import took it. */
  status: 'open' | 'taken' | 'imported'
  taken?: { quantity: number; unit?: string | null; stock_item_name?: string | null } | null
}

export interface StockTransaction {
  id: number
  stock_item_id: number
  transaction_type:
    | 'purchase'
    | 'use'
    | 'sample'
    | 'waste'
    | 'adjust_up'
    | 'adjust_down'
    | 'transfer_in'
    | 'transfer_out'
    | 'return'
    | 'gift_in'
    | 'gift_out'
  quantity: number
  unit: string
  unit_cost?: number
  total_cost?: number
  currency?: string
  supplier_id?: number
  supplier_name?: string
  batch_id?: number
  batch_name?: string
  lot_number?: string
  expiry_date?: string
  manufacture_date?: string
  location?: string
  order_id?: number
  order_reference?: string
  transaction_date: string
  notes?: string
  stock_item_name?: string
}

export type WantedItemStatus =
  | 'wanted'
  | 'ordered'
  | 'shipped'
  | 'received'
  | 'cancelled'
export type WantedItemPriority = 'low' | 'normal' | 'high' | 'urgent'

/**
 * The product a shopping-list row is linked to, as the API sends it with the
 * row (#722.1): the shopping list and the orders used to look it up in the
 * first 1000 products of the catalogue, which misses most of a full scrape.
 * `price` is in `currency`, for one pack.
 */
export interface LinkedProduct {
  id: number
  name?: string | null
  category?: string | null
  supplier_id?: number | null
  price?: number | null
  currency?: string | null
  package_size?: string | null
  package_unit?: string | null
  package_size_value?: number | null
  price_per_unit?: number | null
  image_url?: string | null
  /** The picture HoppyBrew stored (#690); see `productImageSrc`. */
  image_local_path?: string | null
}

export interface WantedItem {
  id: number
  product_id?: number
  stock_item_id?: number
  custom_name?: string
  category?: string
  quantity: number
  unit?: string
  reason?: string
  recipe_id?: number
  priority: WantedItemPriority
  status: WantedItemStatus
  /** Free-text notes on the price; the item page shows and edits them (#673). */
  price_notes?: string | null
  estimated_cost?: number
  ordered_at?: string
  ordered_from_supplier_id?: number
  order_reference?: string
  order_cost?: number
  /**
   * The row's VAT rate, a fraction (#688); the API sends decimals as
   * strings. Null on a row ordered before 2.1.1: the old fixed 20 % default.
   * See `orderTotals.ts` for the money fields.
   */
  vat_rate?: number | string | null
  order_cost_gross?: number | string | null
  currency?: string | null
  original_cost_gross?: number | string | null
  shipped_at?: string
  tracking_number?: string
  expected_delivery?: string
  received_at?: string
  received_quantity?: number
  /** The unit `received_quantity` is in; `unit` is what was ordered (#607). */
  received_unit?: string | null
  notes?: string
  created_at: string
  updated_at: string
  // Enriched from API
  product_name?: string
  stock_item_name?: string
  supplier_name?: string
  recipe_name?: string
  /**
   * A stock transaction references the row (#701.3): it was received into
   * stock. Only such a row cannot be deleted; an imported order's rows can.
   */
  on_stock_ledger?: boolean
  /** The linked product (#722.1); null or absent when there is none. */
  linked_product?: LinkedProduct | null
}

/** What `renameOrder` answers (#715.2). */
export interface OrderRenameResult {
  order_reference: string
  supplier_id: number | null
  rows: number
  attachments: number
  /** The files stayed: another supplier's order still has the old reference. */
  attachments_kept: boolean
}

export interface CreateStockItem {
  product_id?: number
  library_fermentable_id?: number
  library_hop_id?: number
  library_yeast_id?: number
  library_misc_id?: number
  name: string
  category: string
  subcategory?: string
  default_unit: string
  reorder_point?: number
  reorder_quantity?: number
  storage_location?: string
  storage_notes?: string
  preferred_supplier_id?: number
  notes?: string
}

/**
 * The Record Purchase form. An optional field the brewer left empty is `''`
 * (a text or date input) or `undefined`/`null` (a select); `recordPurchase`
 * sends it as `null` (see `purchaseRequestBody`).
 */
export interface PurchaseTransactionInput {
  stock_item_id: number
  quantity: number
  unit: string
  unit_cost: number
  currency?: string
  supplier_id?: number | string | null
  supplier_name?: string | null
  lot_number?: string | null
  expiry_date?: string | null
  manufacture_date?: string | null
  order_id?: number | string | null
  order_reference?: string | null
  transaction_date?: string | null
  notes?: string | null
}

/** The Record Usage form. Batch ID is optional: empty or 0 is no batch. */
export interface UsageTransactionInput {
  stock_item_id: number
  batch_id?: number | string | null
  quantity: number
  unit: string
  lot_number?: string | null
  notes?: string | null
}

export interface AdjustmentInput {
  stock_item_id: number
  new_quantity: number
  unit: string
  reason: string
  location?: string | null
  notes?: string | null
}

/** Body of `POST /inventory/transactions/purchase`. */
export interface PurchaseTransactionBody {
  stock_item_id: number
  quantity: number
  unit: string
  unit_cost: number
  currency?: string
  supplier_id: number | null
  supplier_name: string | null
  lot_number: string | null
  expiry_date: string | null
  manufacture_date: string | null
  order_id: number | null
  order_reference: string | null
  transaction_date: string | null
  notes: string | null
}

/** Body of `POST /inventory/transactions/use`. */
export interface UsageTransactionBody {
  stock_item_id: number
  batch_id: number | null
  quantity: number
  unit: string
  lot_number: string | null
  notes: string | null
}

/** Body of `POST /inventory/transactions/adjust`. */
export interface AdjustmentBody {
  stock_item_id: number
  new_quantity: number
  unit: string
  reason: string
  location: string | null
  notes: string | null
}


/** Body of `POST /inventory/stock-count`. The endpoint refuses any other key. */
export interface StockCountInput {
  items: { stock_item_id: number; counted_quantity: number }[]
  /** `YYYY-MM-DD`, the day the shelves were counted. Today when left out. */
  count_date?: string
  note?: string
}

export interface StockCountLineResult {
  stock_item_id: number
  name: string
  unit: string
  previous_quantity: number
  counted_quantity: number
  difference: number
  /** `null` when the count matched the ledger: nothing was written. */
  transaction_type: 'adjust_up' | 'adjust_down' | null
  transaction_id: number | null
}

export interface StockCountResult {
  count_date: string
  counted: number
  adjusted: number
  unchanged: number
  items: StockCountLineResult[]
}

/**
 * A new shopping-list row. As with the record forms, an optional field left
 * empty may be `''` or `null`; `addToShoppingList` sends it as `null`.
 */
export interface CreateWantedItem {
  product_id?: number | string | null
  stock_item_id?: number | string | null
  custom_name?: string | null
  category?: string | null
  quantity: number
  unit?: string | null
  reason?: string | null
  recipe_id?: number | string | null
  priority?: WantedItemPriority | ''
  price_notes?: string | null
  estimated_cost?: number | string | null
  ordered_from_supplier_id?: number | string | null
  notes?: string | null
}

/**
 * A change to a shopping-list row (`PUT /inventory/wanted/{id}`). A key left
 * out (or `undefined`) is left as it is; a key sent empty clears the field.
 */
export interface WantedItemUpdateInput extends Partial<Omit<CreateWantedItem, 'quantity'>> {
  quantity?: number
  order_reference?: string | null
  order_cost?: number | string | null
  tracking_number?: string | null
  expected_delivery?: string | null
  status?: WantedItemStatus
}

export interface MarkAsOrderedInput {
  /** Required by the API; null while none is picked, so the Select shows its placeholder. */
  supplier_id: number | string | null
  order_reference?: string | null
  order_cost?: number | string | null
  notes?: string | null
}

export interface MarkAsShippedInput {
  tracking_number?: string | null
  expected_delivery?: string | null
  notes?: string | null
}

export interface ReceiveOrderInput {
  received_quantity: number
  unit: string
  unit_cost: number
  lot_number?: string | null
  expiry_date?: string | null
  manufacture_date?: string | null
  storage_location?: string | null
  stock_item_name?: string | null
  create_stock_item?: boolean
  notes?: string | null
}

export interface InventoryDashboard {
  total_items: number
  total_value: number
  low_stock_count: number
  expiring_soon_count: number
  low_stock_items: StockItem[]
  expiring_soon_items: StockItem[]
  recent_purchases: StockTransaction[]
  category_breakdown: Record<string, { count: number; value: number }>
}

export interface CostAnalysisReport {
  period_start: string
  period_end: string
  total_purchases: number
  total_batches: number
  average_cost_per_batch?: number
  by_category: {
    category: string
    total_cost: number
    percentage: number
    item_count: number
  }[]
  by_supplier: {
    supplier_name: string
    total_cost: number
    percentage: number
    order_count: number
  }[]
  monthly_trend: { period: string; cost: number }[]
}

export interface ItemCostHistory {
  item_id: number
  item_name: string
  purchase_count: number
  average_cost?: number
  min_cost?: number
  max_cost?: number
  history: {
    date: string
    quantity: number
    unit: string
    unit_cost?: number
    total_cost?: number
    supplier?: string
  }[]
}
