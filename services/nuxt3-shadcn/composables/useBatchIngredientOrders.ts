/**
 * The three "Add to Shopping List" dialogs of the planning phase -- one each
 * for a fermentable, a hop and a misc -- with the supplier product they
 * suggest, the packages they suggest buying and the cost they estimate.
 *
 * Extracted from `BatchPlanningPhase.vue` (#66). Each dialog's state (open,
 * which row, amount, chosen product) lives here; opening a dialog loads the
 * supplier catalogue and pre-selects the best-ranked match, and confirming
 * writes the wanted item and marks the row on order -- only once the shopping
 * list has taken it (#667). A refusal leaves the row as it was and the dialog
 * open with what was chosen, and the toast says why.
 *
 * The product ordered for an ingredient there is no stock of is linked to it
 * (`linkOrdered`): what arrives is stocked under the shop's name, and the link
 * is how brew day finds it.
 *
 * Since #39 the amount comes from the packages the supplier sells: the
 * cheapest set of the picked product's sizes that covers the shortfall (see
 * `composables/packageSuggestion.ts`). Only when the product has no size data,
 * or none is picked, does the old fixed rule apply -- standard hop sizes, the
 * shortfall rounded up to 0.5 kg -- and the dialog says it is a fallback.
 */
import { computed, ref, watch, type Ref } from 'vue'
import type { useInventoryLedger } from '@/composables/useInventoryLedger'
import {
  estimateCost,
  type EstimatedCost,
  type SupplierMatch,
  type SupplierProductLite,
  type useSupplierCatalog,
} from '@/composables/useSupplierCatalog'
import {
  FERMENTABLE_FALLBACK,
  HOP_FALLBACK,
  HOP_PACKAGE_SIZES,
  describePackages,
  isSuggestedAmount,
  miscFallback,
  singlePackagePrice,
  suggestPackages,
  type FallbackRule,
  type PackageSuggestion,
} from '@/composables/packageSuggestion'
import {
  currentRow,
  failureReason,
  type FermentablePlanningRow,
  type HopPlanningRow,
  type MiscPlanningRow,
} from '@/composables/useBatchIngredientRows'
import { tx } from '@/lib/translate'

// Kept here too: the hop dialog imported it from this file before #39.
export { HOP_PACKAGE_SIZES }

type CatalogCategory = 'malt' | 'hop' | 'misc'
type OrderRow = { name: string; amount: number; stockAmount: number }

/**
 * The cost of ordering `amount` of `product`: the price of the suggested
 * packages when the amount is what they add up to, the price of one package
 * when it is one of the supplier's sizes, else the per-unit estimate. Null
 * without a product or a usable price.
 */
export function orderEstimate(
  product: SupplierProductLite | null,
  suggestion: PackageSuggestion | null,
  amount: number,
  unit: string
): EstimatedCost | null {
  if (!product) return null
  if (suggestion?.kind === 'supplier' && suggestion.cost != null && isSuggestedAmount(suggestion, amount)) {
    return { amount: suggestion.cost, currency: suggestion.currency }
  }
  const onePackage = singlePackagePrice(suggestion, amount)
  if (onePackage != null && suggestion?.kind === 'supplier') {
    return { amount: onePackage, currency: suggestion.currency }
  }
  const value = estimateCost(product, amount, unit)
  if (value == null) return null
  return { amount: value, currency: product.currency || 'EUR' }
}

/** " Packages: 1 × 1 kg + 1 × 500 g (supplier sizes)." for the wanted item's notes. */
export function packagesNote(suggestion: PackageSuggestion | null, amount: number): string {
  if (suggestion?.kind !== 'supplier' || !isSuggestedAmount(suggestion, amount)) return ''
  const source =
    suggestion.sizeSource === 'catalog'
      ? tx('supplier sizes')
      : suggestion.sizeSource === 'name'
        ? tx('sizes from product names')
        : tx('supplier sizes, some from product names')
  return tx(' Packages: {0} ({1}).', [describePackages(suggestion), source])
}

/** What stock does not cover of a row. */
const shortOf = (row: OrderRow) =>
  Math.max(0, (Number(row.amount) || 0) - (Number(row.stockAmount) || 0))

/**
 * What an order starts from: all the batch needs, whatever is in stock. What
 * is on the shelf may be meant for another brew, and a recipe's own small
 * packages are easier to keep apart; ordering only what is missing is one
 * press away. Stock below zero is owed as well.
 */
const wantedOf = (row: OrderRow) => Math.max(Number(row.amount) || 0, shortOf(row))

/** One order dialog's state, the same for all three ingredients. */
function useOrderDialog<Row extends OrderRow>(
  rows: Ref<Row[]>,
  category: CatalogCategory,
  unitOf: (row: Row | undefined) => string,
  fallbackOf: (row: Row) => FallbackRule,
  catalog: ReturnType<typeof useSupplierCatalog>
) {
  const { supplierCatalogProducts, ensureSupplierCatalogLoaded, searchSupplierProducts } = catalog

  const open = ref(false)
  const idx = ref(-1)
  const amount = ref(0)
  const supplierProductId = ref<string>('')

  const row = computed<Row | undefined>(() => (idx.value >= 0 ? rows.value[idx.value] : undefined))
  const unit = computed(() => unitOf(row.value))
  const shortfall = computed(() => (row.value ? shortOf(row.value) : 0))

  const selectedProduct = computed<SupplierProductLite | null>(() => {
    const id = supplierProductId.value
    if (!id || id === 'none') return null
    return supplierCatalogProducts.value.find((p) => String(p.id) === id) || null
  })

  const matches = computed<SupplierMatch[]>(() => {
    if (!row.value) return []
    return searchSupplierProducts(String(row.value.name || ''), category)
  })

  const packagesFor = (needed: number): PackageSuggestion | null =>
    row.value
      ? suggestPackages({
          product: selectedProduct.value,
          catalog: supplierCatalogProducts.value,
          shortfall: needed,
          unit: unit.value,
          fallback: fallbackOf(row.value),
        })
      : null

  /** The packages for all the batch needs: what the dialog starts from. */
  const suggestion = computed(() => (row.value ? packagesFor(wantedOf(row.value)) : null))

  /**
   * The packages for only what stock does not cover, or "covered" when it
   * covers everything; null when that is no different from the full amount.
   */
  const shortSuggestion = computed(() =>
    row.value && shortfall.value < wantedOf(row.value) ? packagesFor(shortfall.value) : null
  )

  /** The suggestion the amount in the dialog belongs to, for its price. */
  const chosen = computed(() =>
    isSuggestedAmount(shortSuggestion.value, amount.value) ? shortSuggestion.value : suggestion.value
  )

  const estimatedCost = computed(() =>
    orderEstimate(selectedProduct.value, chosen.value, amount.value, unit.value)
  )

  // Load the catalogue and pre-select the best-ranked match.
  watch(
    () => [open.value, idx.value, supplierCatalogProducts.value.length],
    async ([isOpen]) => {
      if (!isOpen) return
      await ensureSupplierCatalogLoaded()
      if (!supplierProductId.value && matches.value.length > 0) {
        supplierProductId.value = String(matches.value[0].id)
      }
    }
  )

  // A new suggestion (another row, another product) sets the amount; typing
  // an amount afterwards is left alone.
  watch(suggestion, (next) => {
    if (!open.value || !next || next.kind === 'covered') return
    if (next.total > 0) amount.value = next.total
  })

  function openFor(index: number) {
    const target = rows.value[index]
    if (!target) return
    idx.value = index
    amount.value = fallbackOf(target).amount(wantedOf(target))
    supplierProductId.value = ''
    open.value = true
  }

  return {
    open,
    idx,
    amount,
    supplierProductId,
    selectedProduct,
    matches,
    suggestion,
    shortSuggestion,
    chosen,
    estimatedCost,
    unit,
    openFor,
  }
}

export function useBatchIngredientOrders(
  /** The batch; only its name is read, for the shopping-list reason. */
  batch: Ref<{ batch_name?: string | null }>,
  rows: {
    fermentablesData: Ref<FermentablePlanningRow[]>
    hopsData: Ref<HopPlanningRow[]>
    miscsData: Ref<MiscPlanningRow[]>
  },
  catalog: ReturnType<typeof useSupplierCatalog>,
  inventoryLedger: ReturnType<typeof useInventoryLedger>,
  toast: { error: (message: string) => unknown },
  /** Link the product ordered to the ingredient, for this batch. */
  linkOrdered: (type: 'fermentable' | 'hop' | 'misc', name: string, productId: number) => unknown = () => {}
) {
  const { fermentablesData, hopsData, miscsData } = rows

  /** A refused or failed add: the row stays as it was, and the dialog open. */
  const notAdded = (name: string, error: unknown) =>
    toast.error(tx('{0} was not added to the shopping list{1}', [name, failureReason(error)]))

  /** Not when some is in stock: the link would hide that behind the order. */
  const linkIfNew = (
    type: 'fermentable' | 'hop' | 'misc',
    row: OrderRow,
    product: SupplierProductLite | null
  ) => {
    if (product && !(Number(row.stockAmount) > 0)) linkOrdered(type, row.name, Number(product.id))
  }

  const fermentable = useOrderDialog(fermentablesData, 'malt', () => 'kg', () => FERMENTABLE_FALLBACK, catalog)
  const hop = useOrderDialog(hopsData, 'hop', () => 'g', () => HOP_FALLBACK, catalog)
  const misc = useOrderDialog(
    miscsData,
    'misc',
    (row) => String(row?.unit || ''),
    (row) => miscFallback(Number(row.amount) || 0),
    catalog
  )

  const orderDialogLoading = ref(false)

  // Confirm and add to shopping list via API
  const confirmAddToShoppingList = async () => {
    const idx = fermentable.idx.value
    if (idx < 0) return

    const ferm = fermentablesData.value[idx]
    if (!ferm) return
    const selectedProduct = fermentable.selectedProduct.value
    const quantity = fermentable.amount.value
    const estimated = orderEstimate(selectedProduct, fermentable.chosen.value, quantity, 'kg')
    orderDialogLoading.value = true

    let result: { id?: number } | null | undefined
    try {
      result = await inventoryLedger.addToShoppingList({
        product_id: selectedProduct?.id,
        ordered_from_supplier_id: selectedProduct?.supplier_id,
        custom_name: ferm.name,
        category: 'fermentable',
        quantity,
        unit: 'kg',
        reason: `Batch planning - ${batch.value.batch_name || 'Unnamed batch'}`,
        priority: ferm.stockAmount < ferm.amount ? 'high' : 'normal',
        estimated_cost: estimated != null ? estimated.amount : undefined,
        notes:
          `Required: ${ferm.amount}kg, In stock: ${ferm.stockAmount}kg` +
          packagesNote(fermentable.chosen.value, quantity),
      })
    } catch (error) {
      // It used to mark the malt on order and close anyway ("for demo purposes").
      notAdded(ferm.name, error)
      return
    } finally {
      orderDialogLoading.value = false
    }

    const now = currentRow(fermentablesData.value, ferm)
    if (now) {
      now.onOrder = true
      now.orderAmount = quantity
      now.wantedItemId = result?.id
      now.supplierProductId = selectedProduct?.id
    }
    linkIfNew('fermentable', ferm, selectedProduct)
    fermentable.open.value = false
  }

  // Legacy function for backward compatibility
  const addSingleFermentableToShoppingList = (idx: number) => {
    fermentable.openFor(idx)
  }

  async function confirmAddHopToShoppingList() {
    const idx = hop.idx.value
    if (idx < 0) return

    const row = hopsData.value[idx]
    if (!row) return
    const selectedProduct = hop.selectedProduct.value
    const quantity = hop.amount.value
    const estimated = orderEstimate(selectedProduct, hop.chosen.value, quantity, 'g')

    let result: { id?: number } | null | undefined
    try {
      result = await inventoryLedger.addToShoppingList({
        product_id: selectedProduct?.id,
        ordered_from_supplier_id: selectedProduct?.supplier_id,
        custom_name: row.name,
        category: 'hop',
        quantity,
        unit: 'g',
        priority: row.stockAmount < row.amount ? 'high' : 'normal',
        estimated_cost: estimated != null ? estimated.amount : undefined,
        notes:
          `Required: ${row.amount}g, In stock: ${row.stockAmount}g` +
          packagesNote(hop.chosen.value, quantity),
      })
    } catch (error) {
      // It went to the console only, and the dialog just stayed open.
      notAdded(row.name, error)
      return
    }

    const now = currentRow(hopsData.value, row)
    if (now) {
      now.onOrder = true
      now.orderAmount = quantity
      now.wantedItemId = result?.id
      now.supplierProductId = selectedProduct?.id
    }
    linkIfNew('hop', row, selectedProduct)
    hop.open.value = false
  }

  async function confirmAddMiscToShoppingList() {
    const idx = misc.idx.value
    if (idx < 0) return

    const row = miscsData.value[idx]
    if (!row) return
    const unit = String(row.unit || '')
    const selectedProduct = misc.selectedProduct.value
    const quantity = misc.amount.value
    const estimated = orderEstimate(selectedProduct, misc.chosen.value, quantity, unit)

    let result: { id?: number } | null | undefined
    try {
      result = await inventoryLedger.addToShoppingList({
        product_id: selectedProduct?.id,
        ordered_from_supplier_id: selectedProduct?.supplier_id,
        custom_name: row.name,
        category: 'misc',
        quantity,
        unit,
        priority: (row.stockAmount || 0) < (row.amount || 0) ? 'high' : 'normal',
        estimated_cost: estimated != null ? estimated.amount : undefined,
        notes:
          `Required: ${row.amount}${unit}, In stock: ${row.stockAmount}${unit}` +
          packagesNote(misc.chosen.value, quantity),
      })
    } catch (error) {
      // It went to the console only, and the dialog just stayed open.
      notAdded(row.name, error)
      return
    }

    const now = currentRow(miscsData.value, row)
    if (now) {
      now.onOrder = true
      now.orderAmount = quantity
      now.wantedItemId = result?.id
      now.supplierProductId = selectedProduct?.id
    }
    linkIfNew('misc', row, selectedProduct)
    misc.open.value = false
  }

  return {
    orderDialogOpen: fermentable.open,
    orderDialogIdx: fermentable.idx,
    orderDialogAmount: fermentable.amount,
    orderDialogLoading,
    orderDialogSupplierProductId: fermentable.supplierProductId,
    selectedFermentableSupplierProduct: fermentable.selectedProduct,
    fermentableEstimatedCost: fermentable.estimatedCost,
    fermentableSupplierMatches: fermentable.matches,
    fermentablePackageSuggestion: fermentable.suggestion,
    fermentableShortSuggestion: fermentable.shortSuggestion,
    addSingleFermentableToShoppingList,
    confirmAddToShoppingList,
    hopOrderDialogOpen: hop.open,
    hopOrderDialogIdx: hop.idx,
    hopOrderDialogAmount: hop.amount,
    hopOrderDialogSupplierProductId: hop.supplierProductId,
    selectedHopSupplierProduct: hop.selectedProduct,
    hopEstimatedCost: hop.estimatedCost,
    hopSupplierMatches: hop.matches,
    hopPackageSuggestion: hop.suggestion,
    hopShortSuggestion: hop.shortSuggestion,
    openHopOrderDialog: hop.openFor,
    confirmAddHopToShoppingList,
    miscOrderDialogOpen: misc.open,
    miscOrderDialogIdx: misc.idx,
    miscOrderDialogAmount: misc.amount,
    miscOrderDialogSupplierProductId: misc.supplierProductId,
    selectedMiscSupplierProduct: misc.selectedProduct,
    miscEstimatedCost: misc.estimatedCost,
    miscSupplierMatches: misc.matches,
    miscPackageSuggestion: misc.suggestion,
    miscShortSuggestion: misc.shortSuggestion,
    openMiscOrderDialog: misc.openFor,
    confirmAddMiscToShoppingList,
  }
}
