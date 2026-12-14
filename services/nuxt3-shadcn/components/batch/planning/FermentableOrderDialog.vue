<script setup lang="ts">
/**
 * "Add to Shopping List" for a fermentable: how much to order, and from which
 * supplier product.
 *
 * The amount starts at the cheapest set of the packages the supplier sells
 * that covers the shortfall, shown with its cost and source (#39); the
 * shortfall rounded up to 0.5 kg is only the fallback when it lists none.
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
import {
  FERMENTABLE_FALLBACK,
  type PackageSuggestion as Suggestion,
} from '@/composables/packageSuggestion'
import type { FermentablePlanningRow } from '@/composables/useBatchIngredientRows'
import type { EstimatedCost, SupplierMatch, SupplierProductLite } from '@/composables/useSupplierCatalog'

defineProps<{
  rows: FermentablePlanningRow[]
  /** The row being ordered; -1 when none. */
  index: number
  /** The order is being written. */
  loading: boolean
  catalogLoading: boolean
  catalogError: string | null
  matches: SupplierMatch[]
  estimatedCost: EstimatedCost | null
  selectedProduct: SupplierProductLite | null
  supplierName: (id: number) => string
  /** The packages to buy; null before a row is picked. */
  suggestion: Suggestion | null
}>()

const open = defineModel<boolean>('open', { default: false })
const amount = defineModel<number>('amount', { required: true })
const supplierProductId = defineModel<string>('supplierProductId', { required: true })

const emit = defineEmits<{
  confirm: []
}>()

/** The shortfall rounded up to 0.5 kg: the fallback rule's amount. */
const roundedShortfall = (row: FermentablePlanningRow | undefined) =>
  FERMENTABLE_FALLBACK.amount((row?.amount ?? 0) - (row?.stockAmount ?? 0))
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="sm:max-w-md">
      <DialogHeader>
        <DialogTitle class="flex items-center gap-2">
          <Icon name="mdi:cart-plus" class="h-5 w-5 text-primary" />
          Add to Shopping List
        </DialogTitle>
        <DialogDescription>
          Specify how much you want to order
        </DialogDescription>
      </DialogHeader>

      <div v-if="index >= 0" class="space-y-4 py-4">
        <!-- Item info -->
        <div class="p-3 bg-muted rounded-lg">
          <div class="font-medium">{{ rows[index]?.name }}</div>
          <div class="text-sm text-muted-foreground mt-1 space-y-1">
            <div class="flex justify-between">
              <span>Required for batch:</span>
              <span class="font-medium">{{ rows[index]?.amount }}kg</span>
            </div>
            <div class="flex justify-between">
              <span>Currently in stock:</span>
              <span class="font-medium">{{ rows[index]?.stockAmount }}kg</span>
            </div>
            <div class="flex justify-between text-destructive" v-if="rows[index]?.amount > rows[index]?.stockAmount">
              <span>Shortfall:</span>
              <span class="font-medium">{{ (rows[index]?.amount - rows[index]?.stockAmount).toFixed(2) }}kg</span>
            </div>
          </div>
        </div>

        <PackageSuggestion :suggestion="suggestion" :amount="amount" @use="amount = $event" />

        <!-- Order amount input -->
        <div class="space-y-2">
          <Label for="order-amount">Order Amount</Label>
          <div class="flex items-center gap-2">
            <Input 
              id="order-amount"
              v-model.number="amount"
              type="number"
              step="0.5"
              min="0.1"
              class="flex-1 text-lg font-semibold [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
            />
            <span class="text-lg font-medium text-muted-foreground">kg</span>
          </div>
          <p class="text-xs text-muted-foreground">
            Tip: Order extra for future brews or to account for losses
          </p>
        </div>

        <!-- Supplier selection (optional, enables estimated cost + supplier on shopping list) -->
        <SupplierProductPicker
          v-model="supplierProductId"
          :loading="catalogLoading"
          :error="catalogError"
          :matches="matches"
          :estimated-cost="estimatedCost"
          :selected-product="selectedProduct"
          :supplier-name="supplierName"
        />

        <!-- Quick amount buttons -->
        <div class="flex flex-wrap gap-2">
          <Button 
            variant="outline" 
            size="sm"
            @click="amount = roundedShortfall(rows[index])"
          >
            Shortfall, rounded to 0.5 kg ({{ roundedShortfall(rows[index]) }}kg)
          </Button>
          <Button 
            variant="outline" 
            size="sm"
            @click="amount = rows[index]?.amount"
          >
            Full batch ({{ rows[index]?.amount }}kg)
          </Button>
          <Button 
            variant="outline" 
            size="sm"
            @click="amount = Math.ceil(rows[index]?.amount * 2)"
          >
            2x batch ({{ Math.ceil(rows[index]?.amount * 2) }}kg)
          </Button>
        </div>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button @click="emit('confirm')" :disabled="loading || amount <= 0">
          <Icon v-if="loading" name="mdi:loading" class="h-4 w-4 mr-2 animate-spin" />
          <Icon v-else name="mdi:cart-plus" class="h-4 w-4 mr-2" />
          Add to Shopping List
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
