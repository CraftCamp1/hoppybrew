<template>
  <!-- Order Amount Dialog — extracted to planning/FermentableOrderDialog.vue (#66) -->
  <FermentableOrderDialog
    v-model:open="orderDialogOpen"
    v-model:amount="orderDialogAmount"
    v-model:supplier-product-id="orderDialogSupplierProductId"
    :rows="fermentablesData"
    :index="orderDialogIdx"
    :loading="orderDialogLoading"
    :catalog-loading="supplierCatalogLoading"
    :catalog-error="supplierCatalogError"
    :matches="fermentableSupplierMatches"
    :suggestion="fermentablePackageSuggestion"
    :short-suggestion="fermentableShortSuggestion"
    :estimated-cost="fermentableEstimatedCost"
    :selected-product="selectedFermentableSupplierProduct"
    :supplier-name="getSupplierNameById"
    @confirm="confirmAddToShoppingList"
  />

  <!-- Hop Order Amount Dialog — extracted to planning/HopOrderDialog.vue (#66) -->
  <HopOrderDialog
    v-model:open="hopOrderDialogOpen"
    v-model:amount="hopOrderDialogAmount"
    v-model:supplier-product-id="hopOrderDialogSupplierProductId"
    :rows="hopsData"
    :index="hopOrderDialogIdx"
    :catalog-loading="supplierCatalogLoading"
    :catalog-error="supplierCatalogError"
    :matches="hopSupplierMatches"
    :suggestion="hopPackageSuggestion"
    :short-suggestion="hopShortSuggestion"
    :estimated-cost="hopEstimatedCost"
    :selected-product="selectedHopSupplierProduct"
    :supplier-name="getSupplierNameById"
    @confirm="confirmAddHopToShoppingList"
  />

  <!-- Misc Order Amount Dialog — extracted to planning/MiscOrderDialog.vue (#66) -->
  <MiscOrderDialog
    v-model:open="miscOrderDialogOpen"
    v-model:amount="miscOrderDialogAmount"
    v-model:supplier-product-id="miscOrderDialogSupplierProductId"
    :rows="miscsData"
    :index="miscOrderDialogIdx"
    :catalog-loading="supplierCatalogLoading"
    :catalog-error="supplierCatalogError"
    :matches="miscSupplierMatches"
    :suggestion="miscPackageSuggestion"
    :short-suggestion="miscShortSuggestion"
    :estimated-cost="miscEstimatedCost"
    :selected-product="selectedMiscSupplierProduct"
    :supplier-name="getSupplierNameById"
    @confirm="confirmAddMiscToShoppingList"
  />
</template>

<script setup lang="ts">
/**
 * The three "Add to Shopping List" dialogs of the planning phase (malt, hop,
 * misc). Their state is the page's (`useBatchIngredientOrders` and the
 * supplier catalogue): the refs are taken as they are, so the dialogs' boxes
 * write straight into it, as they did when this markup sat in
 * BatchPlanningPhase.vue. Extracted from it (#66).
 */
import type { PropType } from 'vue'
import FermentableOrderDialog from '~/components/batch/planning/FermentableOrderDialog.vue'
import HopOrderDialog from '~/components/batch/planning/HopOrderDialog.vue'
import MiscOrderDialog from '~/components/batch/planning/MiscOrderDialog.vue'
import type { useBatchIngredientOrders } from '@/composables/useBatchIngredientOrders'
import type { useSupplierCatalog } from '@/composables/useSupplierCatalog'
import type {
  FermentablePlanningRow,
  HopPlanningRow,
  MiscPlanningRow,
} from '@/composables/useBatchIngredientRows'

const props = defineProps({
  orders: { type: Object as PropType<ReturnType<typeof useBatchIngredientOrders>>, required: true },
  catalog: { type: Object as PropType<ReturnType<typeof useSupplierCatalog>>, required: true },
  fermentablesData: { type: Array as PropType<FermentablePlanningRow[]>, required: true },
  hopsData: { type: Array as PropType<HopPlanningRow[]>, required: true },
  miscsData: { type: Array as PropType<MiscPlanningRow[]>, required: true },
})

const {
  orderDialogOpen,
  orderDialogIdx,
  orderDialogAmount,
  orderDialogLoading,
  orderDialogSupplierProductId,
  selectedFermentableSupplierProduct,
  fermentableEstimatedCost,
  fermentableSupplierMatches,
  fermentablePackageSuggestion,
  fermentableShortSuggestion,
  confirmAddToShoppingList,
  hopOrderDialogOpen,
  hopOrderDialogIdx,
  hopOrderDialogAmount,
  hopOrderDialogSupplierProductId,
  selectedHopSupplierProduct,
  hopEstimatedCost,
  hopSupplierMatches,
  hopPackageSuggestion,
  hopShortSuggestion,
  confirmAddHopToShoppingList,
  miscOrderDialogOpen,
  miscOrderDialogIdx,
  miscOrderDialogAmount,
  miscOrderDialogSupplierProductId,
  selectedMiscSupplierProduct,
  miscEstimatedCost,
  miscSupplierMatches,
  miscPackageSuggestion,
  miscShortSuggestion,
  confirmAddMiscToShoppingList,
} = props.orders
const { supplierCatalogLoading, supplierCatalogError, getSupplierNameById } = props.catalog
</script>
