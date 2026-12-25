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
      ? 'supplier sizes'
      : suggestion.sizeSource === 'name'
        ? 'sizes from product names'
        : 'supplier sizes, some from product names'
  return ` Packages: ${describePackages(suggestion)} (${source}).`
}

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
  const shortfall = computed(() =>
    row.value ? Math.max(0, (Number(row.value.amount) || 0) - (Number(row.value.stockAmount) || 0)) : 0
  )

  const selectedProduct = computed<SupplierProductLite | null>(() => {
    const id = supplierProductId.value
    if (!id || id === 'none') return null
    return supplierCatalogProducts.value.find((p) => String(p.id) === id) || null
  })

  const matches = computed<SupplierMatch[]>(() => {
    if (!row.value) return []
    return searchSupplierProducts(String(row.value.name || ''), category)
  })

  const suggestion = computed<PackageSuggestion | null>(() => {
    if (!row.value) return null
    return suggestPackages({
      product: selectedProduct.value,
      catalog: supplierCatalogProducts.value,
      shortfall: shortfall.value,
      unit: unit.value,
      fallback: fallbackOf(row.value),
    })
  })

  const estimatedCost = computed(() =>
    orderEstimate(selectedProduct.value, suggestion.value, amount.value, unit.value)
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
    const short = Math.max(0, (Number(target.amount) || 0) - (Number(target.stockAmount) || 0))
    amount.value = fallbackOf(target).amount(short)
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
    toast.error(`${name} was not added to the shopping list${failureReason(error)}`)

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
    const estimated = orderEstimate(selectedProduct, fermentable.suggestion.value, quantity, 'kg')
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
          packagesNote(fermentable.suggestion.value, quantity),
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
    const estimated = orderEstimate(selectedProduct, hop.suggestion.value, quantity, 'g')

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
          packagesNote(hop.suggestion.value, quantity),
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
    const estimated = orderEstimate(selectedProduct, misc.suggestion.value, quantity, unit)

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
          packagesNote(misc.suggestion.value, quantity),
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
    openMiscOrderDialog: misc.openFor,
    confirmAddMiscToShoppingList,
  }
}
