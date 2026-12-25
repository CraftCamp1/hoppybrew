/**
 * The planning phase from the load on: the mount and the batch watcher, the
 * recipe figures, the style picker, the water card, the ingredient rows, the
 * supplier catalogue and the three order dialogs. Moved out of
 * BatchPlanningPhase.vue (#66) in the order it ran there, right after
 * `usePlanningPhaseBasics`, so every composable is called, and every watcher
 * and the mount hook registered, as before.
 */
import { computed, onMounted, watch } from 'vue'
import { useBatchWaterVolumes } from '@/composables/useBatchWaterVolumes'
import { useBatchStylePicker } from '@/composables/useBatchStylePicker'
import { useBatchIngredientRows } from '@/composables/useBatchIngredientRows'
import { useBatchIngredientOrders } from '@/composables/useBatchIngredientOrders'
import { useSupplierCatalog } from '@/composables/useSupplierCatalog'
import { useSupplierProducts } from '@/composables/useSupplierProducts'
import { storedColourToEbc } from '@/lib/colour'
import { beverageHasPlanningCard, isWortBased } from '@/lib/beverageTypes'
import type { PlanningPhaseEmit, PlanningPhaseProps, usePlanningPhaseBasics } from './basics'
import { tx } from '@/lib/translate'

const rounded = (value: number | null | undefined, digits: number) => Number((value ?? 0).toFixed(digits))

/** The planned figures of a beer: what somebody typed on the recipe, else its estimates. */
export const wortRecipeStats = (recipe: PlanningPhaseProps['batch']['recipe']) => ({
  abv: recipe?.abv || rounded(recipe?.est_abv, 2) || 6.0,
  ibu: rounded(recipe?.ibu, 1) || 45,
  og: recipe?.og || recipe?.est_og || 1.064,
  fg: recipe?.fg || recipe?.est_fg || 1.012,
  // EBC, like the style range it is drawn against (`color_*_ebc`). The
  // recipe's `est_color` is SRM, so it is converted (#427).
  color: Math.round(storedColourToEbc(recipe?.est_color || recipe?.srm) ?? 12),
})

export function usePlanningPhaseIngredients(
  props: PlanningPhaseProps,
  emit: PlanningPhaseEmit,
  basics: ReturnType<typeof usePlanningPhaseBasics>
) {
  const {
    inventoryLedger, buildUrl, saveIngredientAmount, toast, saveInOrder, canEdit,
    targetBatchSize, scaleFactor, selectedEquipment, equipmentDialogOpen, equipmentProfiles,
    fetchEquipmentProfiles, fetchMashProfiles, fetchFermentationProfiles,
    restoreMashSelection, restoreFermentationSelection,
  } = basics

  // Equipment fetching, selection and restore moved into
  // `useBatchEquipmentSelection`; see the wiring above.

  // Reload the choices if the dialog is opened before the list has arrived --
  // e.g. the first fetch failed. `useBatchEquipmentSelection` owns the rest.
  watch(equipmentDialogOpen, (open) => {
    if (open && equipmentProfiles.value.length === 0) {
      fetchEquipmentProfiles()
    }
  })

  onMounted(async () => {
    fetchStyles()
    // The equipment and the mash lists are for the cards that show them: a
    // drink with no equipment or mash card (a cider) asks for neither.
    const type = props.batch?.beverage_type
    if (beverageHasPlanningCard(type, 'equipment')) fetchEquipmentProfiles()
    if (beverageHasPlanningCard(type, 'mashProfile')) fetchMashProfiles()
    fetchFermentationProfiles()

    // Restore per-batch selections (prefer DB-backed fields; fallback to localStorage).
    if (beverageHasPlanningCard(type, 'mashProfile')) restoreMashSelection()
    restoreFermentationSelection()

    await fetchStockSnapshot()
    hydrateRowsFromBatch()
    if (!waterManuallyEdited.value) initializeWaterValues()
  })

  function hydrateRowsFromBatch() {
    hydrateFermentablesFromBatch()
    hydrateHopsFromBatch()
    hydrateMiscsFromBatch()
    applySourcingFromBatch()
  }

  watch(
    // Include ingredient counts so adding a batch ingredient (which doesn't bump
    // batches.updated_at) still re-hydrates the planning lists. #66
    () => [
      props.batch?.id,
      props.batch?.updated_at,
      props.batch?.inventory_miscs?.length,
      props.batch?.inventory_fermentables?.length,
      props.batch?.inventory_hops?.length,
    ],
    async () => {
      // The rows first, in the same tick as the batch changed (#604). A scale's
      // answer sets the size and the amounts together; waiting for the stock
      // request before reading the rows showed the old amounts beside the new
      // size until it came back. The stock figures follow.
      hydrateRowsFromBatch()
      if (!waterManuallyEdited.value) initializeWaterValues()
      await fetchStockSnapshot()
      applySourcingFromBatch()
    }
  )


  // Recipe calculated stats
  //
  // A drink not made from wort (a cider) has no bitterness and no colour, and
  // its recipe's gravities are the must estimate, which the batch carries as
  // the plan of its as-brewed figures (`modules/as_brewed.py`). Those are
  // read here; nothing is made up for a figure the plan does not have.
  const plannedFigure = (key: string) =>
    props.batch.as_brewed?.figures?.find((figure) => figure.key === key)?.planned ?? 0
  const recipeStats = computed(() => isWortBased(props.batch.beverage_type) ? wortRecipeStats(props.batch.recipe) : ({
    abv: props.batch.recipe?.abv || plannedFigure('abv'),
    ibu: 0,
    og: props.batch.recipe?.og || plannedFigure('og'),
    fg: props.batch.recipe?.fg || plannedFigure('fg'),
    color: 0,
  }))

  // The style the batch is compared against (#20) and the picker's shared
  // state, in `useBatchStylePicker` (#66); the picker's own search, preview and
  // keyboard state live in StylePickerDialog.vue. Called here, where the code
  // used to sit, so its recipe-stats watcher keeps its place in the order.
  const {
    styleDialogOpen,
    allStyles,
    guidelineSources,
    activeSourceIds,
    loadingStyles,
    selectedStyle,
    styleGuide,
    fetchStyles,
    openStyleSelector,
    selectStyle,
    confirmStyleSelection,
    toggleSource,
  } = useBatchStylePicker(
    computed(() => props.batch),
    recipeStats,
    (payload) => emit('update-batch', payload),
    buildUrl,
    () => props.batch.beverage_type
  )

  // Bar position helpers for style guide visualization
  // Style-comparison bar geometry moved into BatchStyleComparisonCard.vue (#66).

  /**
   * How long this batch boils, in minutes.
   *
   * It used to be read off the equipment profile, which is what #451 removed:
   * a boil time is a property of the recipe, and `equipment.boil_time` matched
   * the owning recipe's in 40 of live's 40 rows anyway -- it was a copy. The
   * batch's own frozen recipe copy is the right source, and the 60 min fallback
   * is unchanged for a batch that has no recipe at all.
   */
  const equipmentBoilTime = computed(
    () => props.batch?.recipe?.boil_time || props.batch?.boil_time || 60
  )

  // The Water card's figures (#22). Moved into `useBatchWaterVolumes` (#66) and
  // called here, where the code used to sit, so its watchers keep their order:
  // its scale watcher still runs before the fermentables' one further down.
  // The grain weight is read lazily because `fermentablesWeight` is declared
  // below.
  const {
    waterLossParams,
    lossSources,
    waterManuallyEdited,
    waterValues,
    estimatedFinalVolume,
    recalculateWater,
    initializeWaterValues,
    resetWaterToCalculated,
    onMashWaterChange,
    onSpargeWaterChange,
    onTotalWaterChange,
  } = useBatchWaterVolumes({
    fermentablesWeight: () => fermentablesWeight.value,
    boilTime: equipmentBoilTime,
    batchSize: targetBatchSize,
    scaleFactor,
    equipment: selectedEquipment,
  })

  // The ingredient rows (#23, #24) -- hydration, stock snapshot, shopping-list
  // state, boil schedule -- live in `useBatchIngredientRows` (#66). Called right
  // after the water composable, so its two scale watchers keep their place in
  // the order; this file still decides when to (re)hydrate.
  const {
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
    refreshStock,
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
  } = useBatchIngredientRows(computed(() => props.batch), scaleFactor, inventoryLedger, {
    save: (kind, ingredientId, amount) => {
      const batchId = props.batch.id
      return saveInOrder(async () => {
        const { error } = await saveIngredientAmount(batchId, kind, ingredientId, amount)
        return error ? tx('The amount was not saved: {0}', [error]) : null
      })
    },
    canEdit,
    toast,
  })

  // The batch took something from stock, or put it back.
  watch(() => props.stockRevision, () => refreshStock())

  // The product just ordered for an ingredient. The order stands whether or
  // not the link was saved, so a failure is silent; the pairing dialog and the
  // list on brew day can still make it.
  const { setIngredientSourcing } = useSupplierProducts()
  async function linkOrdered(type: string, name: string, productId: number) {
    try {
      await setIngredientSourcing(props.batch.id, {
        ingredient_type: type,
        ingredient_name: name,
        supplier_product_id: productId,
      })
      await linkSupplierProduct(type, name, productId)
    } catch {
      // As above.
    }
  }

  // The supplier catalogue and the three "Add to Shopping List" dialogs (#66).
  const supplierCatalog = useSupplierCatalog(buildUrl)
  const orders = useBatchIngredientOrders(
    computed(() => props.batch),
    { fermentablesData, hopsData, miscsData },
    supplierCatalog,
    inventoryLedger,
    toast,
    linkOrdered
  )
  const { addSingleFermentableToShoppingList, openHopOrderDialog, openMiscOrderDialog } = orders

  return {
    recipeStats, equipmentBoilTime,
    styleDialogOpen, allStyles, guidelineSources, activeSourceIds, loadingStyles, selectedStyle,
    styleGuide, openStyleSelector, selectStyle, confirmStyleSelection, toggleSource,
    waterLossParams, lossSources, waterManuallyEdited, waterValues, estimatedFinalVolume,
    recalculateWater, resetWaterToCalculated, onMashWaterChange, onSpargeWaterChange,
    onTotalWaterChange,
    fermentablesData, hopsData, miscsData, fermentablesWeight, fermentablesNeedShopping,
    fermentablesOnOrder, hopsWeight, hopsOnOrderCount, waterMiscs, regularMiscs,
    boilScheduleGroups, linkSupplierProduct, unlinkSupplierProduct,
    onFermentableAmountChange, onHopAmountChange, commitFermentableAmount, commitHopAmount,
    quickMarkOrdered, quickUnmarkOrdered, commitFermentableOrderAmount,
    removeFromShoppingList, removeHopFromShoppingList, removeMiscFromShoppingList,
    supplierCatalog, orders,
    addSingleFermentableToShoppingList, openHopOrderDialog, openMiscOrderDialog,
  }
}
