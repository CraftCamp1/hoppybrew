<script setup lang="ts">
/**
 * "Add Misc Item to Shopping List": an amount in the misc's own unit and,
 * optionally, the supplier product for a cost estimate.
 *
 * The amount starts at the cheapest set of the packages the supplier sells
 * that covers the batch, when the product's size converts to the misc's unit
 * (#39); otherwise the amount as it is, labelled as the fallback.
 *
 * Extracted from BatchPlanningPhase.vue (#66). Presentational: the dialog's
 * state lives in `useBatchIngredientOrders` in the parent and comes in as
 * `v-model`s; the Add button emits `confirm`.
 */
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import PackageSuggestion from '~/components/batch/planning/PackageSuggestion.vue'
import SupplierProductPicker from '~/components/batch/planning/SupplierProductPicker.vue'
import type { PackageSuggestion as Suggestion } from '@/composables/packageSuggestion'
import type { MiscPlanningRow } from '@/composables/useBatchIngredientRows'
import type { EstimatedCost, SupplierMatch, SupplierProductLite } from '@/composables/useSupplierCatalog'

defineProps<{
  rows: MiscPlanningRow[]
  /** The row being ordered; -1 when none. */
  index: number
  catalogLoading: boolean
  catalogError: string | null
  matches: SupplierMatch[]
  estimatedCost: EstimatedCost | null
  selectedProduct: SupplierProductLite | null
  supplierName: (id: number) => string
  /** The packages to buy; null before a row is picked. */
  suggestion: Suggestion | null
  /** The packages for only what stock does not cover; null when that is the same. */
  shortSuggestion?: Suggestion | null
}>()

const open = defineModel<boolean>('open', { default: false })
const amount = defineModel<number>('amount', { required: true })
const supplierProductId = defineModel<string>('supplierProductId', { required: true })

const emit = defineEmits<{
  confirm: []
}>()
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="sm:max-w-md">
      <DialogHeader>
        <DialogTitle class="flex items-center gap-2">
          <Icon name="mdi:flask" class="h-5 w-5 text-extra" />
          Add Misc Item to Shopping List
        </DialogTitle>
        <DialogDescription>
          Choose an amount and (optionally) the supplier product for cost estimation
        </DialogDescription>
      </DialogHeader>

      <div v-if="index >= 0" class="space-y-4 py-4">
        <div class="p-3 bg-muted rounded-lg">
          <div class="font-medium">{{ rows[index]?.name }}</div>
          <div class="text-sm text-muted-foreground mt-1 space-y-1">
            <div class="flex justify-between">
              <span>Required for batch:</span>
              <span class="font-medium">
                {{ rows[index]?.amount }}{{ rows[index]?.unit }}
              </span>
            </div>
            <div class="flex justify-between">
              <span>Currently in stock:</span>
              <span class="font-medium">
                {{ rows[index]?.stockAmount }}{{ rows[index]?.unit }}
              </span>
            </div>
          </div>
        </div>

        <PackageSuggestion
          :suggestion="suggestion" :short="shortSuggestion" :amount="amount" @use="amount = $event" />

        <div class="space-y-2">
          <Label for="misc-order-amount">Order Amount</Label>
          <div class="flex items-center gap-2">
            <Input
              id="misc-order-amount"
              v-model.number="amount"
              type="number"
              step="1"
              min="0.1"
              class="flex-1 text-lg font-semibold [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
            />
            <span class="text-lg font-medium text-muted-foreground">
              {{ rows[index]?.unit }}
            </span>
          </div>
        </div>

        <SupplierProductPicker
          v-model="supplierProductId"
          :loading="catalogLoading"
          :error="catalogError"
          :matches="matches"
          :estimated-cost="estimatedCost"
          :selected-product="selectedProduct"
          :supplier-name="supplierName"
        />
      </div>

      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button @click="emit('confirm')" :disabled="amount <= 0">
          <Icon name="mdi:cart-plus" class="h-4 w-4 mr-2" />
          Add to Shopping List
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
