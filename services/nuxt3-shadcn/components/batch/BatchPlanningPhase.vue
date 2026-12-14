<template>
  <div class="space-y-6">
    <!-- Phase header: advance the batch from Planning into Brew Day. The other
         phases already have their "start next phase" button; Planning was the
         only one missing one, so there was no way to activate brewing. -->
    <PlanningPhaseHeader
      :status="props.batch?.status"
      :read-only="readOnly"
      @start-brew="$emit('start-brew')"
      @view-phase="(phase) => $emit('view-phase', phase)"
    />

    <!-- Batch Information — extracted to planning/BatchInfoCard.vue (#66) -->
    <BatchInfoCard
      v-model:batch-name="editForm.batch_name"
      v-model:batch-number="editForm.batch_number"
      v-model:brewer="editForm.brewer"
      v-model:target-batch-size="targetBatchSize"
      :recipe-name="recipeName"
      :recipe-id="batch.recipe?.id"
      :max-volume="selectedEquipment?.max_volume"
      :scale-factor="scaleFactor"
      :busy="scaling"
      :read-only="readOnly"
      @save-info="saveInfo"
      @apply-scaling="applyScaling"
      @reset-scaling="resetScaling"
    />

    <!-- Brew Schedule slot (injected from parent page) -->
    <slot name="brew-schedule" />

    <!-- Top Row: Style + Equipment + Water.
         `grid-cols-1` below md, as on the two grids further down: a grid with
         no column definition sizes its track to the widest child's
         min-content, which on a phone was wider than the screen (#449). -->
    <div class="grid grid-cols-1 md:grid-cols-3 gap-6">
      <!-- Style Comparison Card (#20) — extracted to StyleComparisonCard.vue (#66) -->
      <BatchStyleComparisonCard
        :recipe-stats="recipeStats"
        :style-guide="styleGuide"
        :style-name="selectedStyle?.name || batch.recipe?.style || (readOnly ? 'No style' : 'Select Style')"
        :read-only="readOnly"
        @open-selector="openStyleSelector"
      />

      <!-- Equipment Profile Card (#21) — extracted to EquipmentProfileCard.vue (#66) -->
      <BatchEquipmentProfileCard
        :equipment="selectedEquipment"
        :planned-og="batch.planned_og_basis"
        :read-only="readOnly"
        @edit="equipmentDialogOpen = true"
      />

      <!-- Equipment Selection Dialog — extracted to planning/EquipmentSelectDialog.vue (#66) -->
      <EquipmentSelectDialog
        v-model:open="equipmentDialogOpen"
        :loading="loadingEquipment"
        :profiles="equipmentProfiles"
        :selected-id="selectedEquipmentId"
        @select="selectEquipment"
        @confirm="confirmEquipmentSelection"
      />

      <!-- Water Card (#22) — extracted to planning/WaterVolumesCard.vue (#66) -->
      <WaterVolumesCard
        v-model:mash-water="waterValues.mashWater"
        v-model:sparge-water="waterValues.spargeWater"
        v-model:total-water="waterValues.totalWater"
        v-model:mash-thickness="waterLossParams.mashThickness"
        v-model:grain-absorption="waterLossParams.grainAbsorption"
        v-model:evap-rate="waterLossParams.evapRate"
        v-model:trub-loss="waterLossParams.trubLoss"
        :manually-edited="waterManuallyEdited"
        :estimated-final-volume="estimatedFinalVolume"
        :sources="lossSources"
        @mash-water-input="onMashWaterChange"
        @sparge-water-input="onSpargeWaterChange"
        @total-water-input="onTotalWaterChange"
        @loss-input="recalculateWater"
        @reset="resetWaterToCalculated"
      />
    </div>

    <!-- Fermentables Card (#23) — extracted to planning/FermentablesCard.vue (#66) -->
    <FermentablesCard
      v-model:rows="fermentablesData"
      :weight="fermentablesWeight"
      :need-shopping-count="fermentablesNeedShopping.length"
      :on-order-count="fermentablesOnOrder.length"
      :read-only="readOnly"
      @amount-input="onFermentableAmountChange"
      @amount-commit="commitFermentableAmount"
      @order-amount-commit="commitFermentableOrderAmount"
      @pair="openPairing"
      @order="addSingleFermentableToShoppingList"
      @remove-order="removeFromShoppingList"
      @quick-mark="quickMarkOrdered"
      @quick-unmark="quickUnmarkOrdered"
    />

    <!-- Hops + Misc -->
    <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
      <!-- Hops Card (#24) — extracted to planning/HopsCard.vue (#66) -->
      <HopsCard
        v-model:rows="hopsData"
        :weight="hopsWeight"
        :ibu="recipeStats.ibu"
        :on-order-count="hopsOnOrderCount"
        :read-only="readOnly"
        @amount-input="onHopAmountChange"
        @amount-commit="commitHopAmount"
        @pair="openPairing"
        @order="openHopOrderDialog"
        @remove-order="removeHopFromShoppingList"
      />

      <!-- Miscellaneous Card — extracted, with its add-a-misc form, to planning/MiscCard.vue (#66) -->
      <MiscCard
        :batch-id="batch?.id"
        :miscs="regularMiscs"
        :read-only="readOnly"
        @pair="openPairing"
        @order="openMiscOrderDialog"
        @remove-order="removeMiscFromShoppingList"
        @refetch="emit('refetch')"
      />
    </div>

    <!-- Water Profile Card — extracted, with its fetches and selection, to
         planning/WaterProfileCard.vue (#66) -->
    <WaterProfileCard :batch="batch" :read-only="readOnly" @update-batch="(data) => emit('update-batch', data)" />

    <!-- Water Additions Card — extracted to WaterAdditionsCard.vue (#66) -->
    <BatchWaterAdditionsCard
      :water-miscs="waterMiscs"
      :read-only="readOnly"
      @order="openMiscOrderDialog"
      @remove-order="removeMiscFromShoppingList"
    />

    <!-- Mash Profile Card (#25) — extracted to MashProfileCard.vue (#66) -->
    <BatchMashProfileCard
      :mash-profiles="mashProfiles"
      :mash-steps="mashSteps"
      :total-mash-time="totalMashTime"
      :loading="loadingMashProfiles"
      :mash-chart-steps="mashChartSteps"
      :selected-profile-id="selectedMashProfileId"
      :read-only="readOnly"
      @select="(id) => handleMashProfileSelection(String(id))"
      @refresh="refreshMashProfiles"
    />

    <!-- Boil Schedule Card — extracted to BoilScheduleCard.vue (#66) -->
    <BatchBoilScheduleCard :boil-time="equipmentBoilTime" :groups="boilScheduleGroups" />

    <!-- Yeast Card (#26, #27) and its calculator dialog — extracted, with the
         calculator, to planning/YeastCard.vue (#66) -->
    <YeastCard
      :batch="batch"
      :batch-size="targetBatchSize"
      :og="recipeStats.og"
      :read-only="readOnly"
      @update-batch="(data) => emit('update-batch', data)"
    />

		    <!-- Fermentation Profile — extracted to FermentationProfileCard.vue (#66) -->
		    <BatchFermentationProfileCard
		      :fermentation-profiles="fermentationProfiles"
		      :fermentation-steps="fermentationStepsView"
		      :fermentation-chart-steps="fermentationChartSteps"
		      :is-pressurized="fermentationIsPressurized"
		      :total-days="fermentationTotalDays"
		      :loading="loadingFermentationProfiles"
		      :selected-profile-id="selectedFermentationProfileId"
		      :read-only="readOnly"
		      @select="(id) => { selectedFermentationProfileId = id; handleFermentationProfileSelection(id) }"
		      @refresh="refreshFermentationProfiles"
		    />
		
		    <!-- Batch Notes -->
    <PlanningNotesCard v-model="batchNotes" :read-only="readOnly" @blur="updateNotes" />

    <!-- Ingredient Pairing Dialog -->
    <IngredientPairingDialog
      v-model:open="pairingDialogOpen"
      :batch-id="props.batch.id"
      :ingredient-name="pairingIngredientName"
      :ingredient-type="pairingIngredientType"
      :current-product-id="pairingCurrentProductId"
      @linked="onPairingLinked"
      @unlinked="onPairingUnlinked"
    />

    <!-- Style Selection Dialog — extracted to planning/StylePickerDialog.vue (#66) -->
    <StylePickerDialog
      v-model:open="styleDialogOpen"
      :styles="allStyles"
      :loading="loadingStyles"
      :guideline-sources="guidelineSources"
      :active-source-ids="activeSourceIds"
      :selected-style="selectedStyle"
      :recipe-stats="recipeStats"
      @select="selectStyle"
      @confirm="confirmStyleSelection"
      @toggle-source="toggleSource"
    />

    <PlanningOrderDialogs
      :orders="orders"
      :catalog="supplierCatalog"
      :fermentables-data="fermentablesData"
      :hops-data="hopsData"
      :miscs-data="miscsData"
    />
	  </div>
	</template>

<script setup lang="ts">
import { ref } from 'vue'
import IngredientPairingDialog from '~/components/batch/IngredientPairingDialog.vue'
import BatchInfoCard from '~/components/batch/planning/BatchInfoCard.vue'
import EquipmentSelectDialog from '~/components/batch/planning/EquipmentSelectDialog.vue'
import WaterVolumesCard from '~/components/batch/planning/WaterVolumesCard.vue'
import WaterProfileCard from '~/components/batch/planning/WaterProfileCard.vue'
import YeastCard from '~/components/batch/planning/YeastCard.vue'
import StylePickerDialog from '~/components/batch/planning/StylePickerDialog.vue'
import FermentablesCard from '~/components/batch/planning/FermentablesCard.vue'
import HopsCard from '~/components/batch/planning/HopsCard.vue'
import MiscCard from '~/components/batch/planning/MiscCard.vue'
import PlanningPhaseHeader from '~/components/batch/planning/PlanningPhaseHeader.vue'
import PlanningNotesCard from '~/components/batch/planning/PlanningNotesCard.vue'
import PlanningOrderDialogs from '~/components/batch/planning/PlanningOrderDialogs.vue'
import { usePlanningPhaseBasics } from '@/composables/batchPlanningPhase/basics'
import { usePlanningPhaseIngredients } from '@/composables/batchPlanningPhase/ingredients'
import type { PlanningBatch } from '@/composables/batchPlanningPhase/basics'
import type { BatchStatus, BatchUpdate } from '@/composables/useBatches'

const props = defineProps<{
  batch: PlanningBatch
}>()

const emit = defineEmits<{
  'start-brew': []
  'update-batch': [data: BatchUpdate]
  'refetch': []
  'view-phase': [phase: BatchStatus]
}>()

// The phase's state lives in two composables (#66), called here in the order
// the code ran when it sat in this file: the notes, saves, size, brewhouse,
// profiles and info row first, then the load, the recipe figures, the style
// picker, the water card, the ingredient rows and the order dialogs.
const basics = usePlanningPhaseBasics(props, emit)
const {
  batchNotes, updateNotes, readOnly, editForm, recipeName, saveInfo,
  targetBatchSize, scaleFactor, scaling, applyScaling, resetScaling,
  equipmentDialogOpen, equipmentProfiles, loadingEquipment, selectedEquipment,
  selectedEquipmentId, selectEquipment, confirmEquipmentSelection,
  mashProfiles, loadingMashProfiles, selectedMashProfileId, mashSteps, mashChartSteps,
  totalMashTime, handleMashProfileSelection, refreshMashProfiles,
  fermentationProfiles, loadingFermentationProfiles, selectedFermentationProfileId,
  fermentationStepsView, fermentationChartSteps, fermentationIsPressurized,
  fermentationTotalDays, handleFermentationProfileSelection, refreshFermentationProfiles,
} = basics
const {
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
} = usePlanningPhaseIngredients(props, emit, basics)

// Ingredient pairing dialog — declared after all three ingredient refs to avoid TDZ
const pairingDialogOpen = ref(false)
const pairingIngredientName = ref('')
const pairingIngredientType = ref('fermentable')
const pairingCurrentProductId = ref<number | null>(null)

function openPairing(name: string, type: string, currentProductId?: number | null) {
  pairingIngredientName.value = name
  pairingIngredientType.value = type
  pairingCurrentProductId.value = currentProductId ?? null
  pairingDialogOpen.value = true
}

function onPairingLinked(productId: number, productName: string) {
  linkSupplierProduct(pairingIngredientType.value, pairingIngredientName.value, productId)
}

function onPairingUnlinked() {
  unlinkSupplierProduct(pairingIngredientType.value, pairingIngredientName.value)
}

// `updateNotes` is `useBatchNotesBox`'s `flush`, bound to the textarea's
// `@blur` at the top of this file (#403, T8).
</script>
