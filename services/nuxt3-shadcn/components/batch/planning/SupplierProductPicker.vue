<script setup lang="ts">
/**
 * The "Supplier product (optional)" block of the three order dialogs: a
 * select over the catalogue matches, and the estimated cost of the order
 * with the chosen product.
 *
 * Extracted from BatchPlanningPhase.vue (#66), where the same markup was
 * repeated in the fermentable, hop and misc order dialogs. The selection is
 * the `v-model` (a product id as a string, or 'none' for generic).
 *
 * The matches arrive ranked and the first one is pre-selected (#39); while it
 * is the one selected, a line under the select says why it came first.
 */
import { computed } from 'vue'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  formatCurrency,
  type EstimatedCost,
  type SupplierMatch,
  type SupplierProductLite,
} from '@/composables/useSupplierCatalog'
import { tx } from '@/lib/translate'

const props = defineProps<{
  loading: boolean
  error: string | null
  matches: SupplierMatch[]
  estimatedCost: EstimatedCost | null
  selectedProduct: SupplierProductLite | null
  supplierName: (id: number) => string
}>()

const productId = defineModel<string>({ required: true })

/** Why the pre-selected (first) match is first, while it is the one picked. */
const preselectedReason = computed(() => {
  const first = props.matches[0]
  if (!first || productId.value !== String(first.id)) return ''
  const others = props.matches.length - 1
  const of = others > 0 ? tx(' — best of {0} matches', [props.matches.length]) : tx(' — the only match')
  return tx('Pre-selected: {0}{1}', [first.match.reason, of])
})
</script>

<template>
  <div class="space-y-2">
    <Label>Supplier product (optional)</Label>
    <div v-if="loading" class="text-sm text-muted-foreground">Loading catalog…</div>
    <div v-else-if="error" class="text-sm text-destructive">{{ error }}</div>
    <div v-else>
      <Select v-model="productId">
        <SelectTrigger class="h-9">
          <SelectValue placeholder="Pick a supplier product (recommended)" />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="none">Generic (no supplier selected)</SelectItem>
          <SelectItem v-for="p in matches" :key="p.id" :value="String(p.id)">
            {{ p.name }} — {{ supplierName(p.supplier_id) }}
          </SelectItem>
        </SelectContent>
      </Select>
      <p
        v-if="preselectedReason"
        class="text-xs text-muted-foreground mt-1"
        data-testid="supplier-match-reason"
      >
        {{ preselectedReason }}
      </p>
      <p v-if="estimatedCost" class="text-xs text-muted-foreground mt-2">
        Estimated: {{ formatCurrency(estimatedCost.amount, estimatedCost.currency) }}
        <span v-if="selectedProduct">
          • {{ supplierName(selectedProduct.supplier_id) }}
        </span>
      </p>
    </div>
  </div>
</template>
