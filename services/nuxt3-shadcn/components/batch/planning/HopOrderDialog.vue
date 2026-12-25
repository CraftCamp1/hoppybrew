<script setup lang="ts">
/**
 * "Add Hop to Shopping List": a package size (or any amount) and, optionally,
 * the supplier product.
 *
 * The size buttons are the sizes the supplier sells the picked hop in, with
 * the cheapest set that covers the batch suggested above them (#39); the
 * standard 50-1000 g sizes are only the fallback when it lists none.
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
import { computed } from 'vue'
import PackageSuggestion from '~/components/batch/planning/PackageSuggestion.vue'
import SupplierProductPicker from '~/components/batch/planning/SupplierProductPicker.vue'
import {
  HOP_PACKAGE_SIZES,
  formatPackageAmount,
  type PackageSuggestion as Suggestion,
} from '@/composables/packageSuggestion'
import type { HopPlanningRow } from '@/composables/useBatchIngredientRows'
import type { EstimatedCost, SupplierMatch, SupplierProductLite } from '@/composables/useSupplierCatalog'

const props = defineProps<{
  rows: HopPlanningRow[]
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

/** The supplier's sizes when it lists any, else the standard ones. */
const supplierSizes = computed(() =>
  props.suggestion?.kind === 'supplier' ? props.suggestion.sizes : null
)
const sizeButtons = computed<readonly number[]>(() => supplierSizes.value ?? HOP_PACKAGE_SIZES)
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="sm:max-w-md">
      <DialogHeader>
        <DialogTitle class="flex items-center gap-2">
          <Icon name="mdi:hops" class="h-5 w-5 text-hop" />
          Add Hop to Shopping List
        </DialogTitle>
        <DialogDescription>
          Select a package size to order
        </DialogDescription>
      </DialogHeader>

      <div v-if="index >= 0" class="space-y-4 py-4">
        <!-- Item info -->
        <div class="p-3 bg-muted rounded-lg">
          <div class="font-medium">{{ rows[index]?.name }}</div>
          <div class="text-sm text-muted-foreground mt-1 space-y-1">
            <div class="flex justify-between">
              <span>Required for batch:</span>
              <span class="font-medium">{{ rows[index]?.amount }}g</span>
            </div>
            <div class="flex justify-between">
              <span>Currently in stock:</span>
              <span class="font-medium">{{ rows[index]?.stockAmount }}g</span>
            </div>
            <div class="flex justify-between text-destructive" v-if="rows[index]?.amount > rows[index]?.stockAmount">
              <span>Shortfall:</span>
              <span class="font-medium">{{ rows[index]?.amount - rows[index]?.stockAmount }}g</span>
            </div>
          </div>
        </div>

        <PackageSuggestion
          :suggestion="suggestion" :short="shortSuggestion" :amount="amount" @use="amount = $event" />

        <!-- Package size selection -->
        <div class="space-y-2">
          <Label>
            Select Package Size
            <span class="font-normal text-muted-foreground" data-testid="hop-size-source">
              {{ supplierSizes ? '(sizes the supplier sells)' : '(standard sizes, fallback)' }}
            </span>
          </Label>
          <div class="grid grid-cols-5 gap-2">
            <Button 
              v-for="size in sizeButtons"
              :key="size"
              :variant="amount === size ? 'default' : 'outline'"
              size="sm"
              class="text-sm"
              data-testid="hop-size-button"
              @click="amount = size"
            >
              {{ formatPackageAmount(size, 'g') }}
            </Button>
          </div>
        </div>

        <!-- Custom amount input -->
        <div class="space-y-2">
          <Label for="hop-order-amount">Or enter custom amount</Label>
          <div class="flex items-center gap-2">
            <Input 
              id="hop-order-amount"
              v-model.number="amount"
              type="number"
              step="10"
              min="1"
              class="flex-1 text-lg font-semibold [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
            />
            <span class="text-lg font-medium text-muted-foreground">g</span>
          </div>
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
