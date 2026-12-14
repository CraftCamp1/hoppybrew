<script setup lang="ts">
import { plural } from '~/lib/plural'
/**
 * The Product Catalog's "Add to Shopping List" dialog for the selected
 * products.
 *
 * Extracted from pages/products/index.vue (#66). Presentational: quantity,
 * priority and reason are `v-model`s, and the page's useProductShoppingList
 * does the adding.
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import type { SupplierProduct } from '~/composables/useSupplierScraper'
import type { WantedItemPriority } from '~/composables/useInventoryLedger'

defineProps<{
  open: boolean
  /** The selected product ids, and all products to name them from. */
  selectedProducts: Set<number>
  products: SupplierProduct[]
  adding: boolean
}>()

const quantity = defineModel<number>('quantity', { required: true })
const priority = defineModel<WantedItemPriority>('priority', { required: true })
const reason = defineModel<string>('reason', { required: true })

const emit = defineEmits<{
  close: []
  confirm: []
}>()
</script>

<template>
  <Dialog :open="open" @update:open="(val) => !val && emit('close')">
    <DialogContent class="sm:max-w-md">
      <DialogHeader>
        <DialogTitle>Add to Shopping List</DialogTitle>
        <DialogDescription>
          Add {{ plural(selectedProducts.size, 'selected product') }} to your shopping list.
        </DialogDescription>
      </DialogHeader>

      <div class="space-y-4 py-4">
        <!-- Quantity -->
        <div class="space-y-2">
          <Label>Quantity (per product)</Label>
          <Input type="number" v-model.number="quantity" min="1" placeholder="1" />
        </div>

        <!-- Priority -->
        <div class="space-y-2">
          <Label>Priority</Label>
          <Select v-model="priority">
            <SelectTrigger>
              <SelectValue placeholder="Select priority" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="low">Low</SelectItem>
              <SelectItem value="normal">Normal</SelectItem>
              <SelectItem value="high">High</SelectItem>
              <SelectItem value="urgent">Urgent</SelectItem>
            </SelectContent>
          </Select>
        </div>

        <!-- Reason -->
        <div class="space-y-2">
          <Label>Reason (optional)</Label>
          <Input v-model="reason" placeholder="e.g., For next brew, running low..." />
        </div>

        <!-- Selected products preview -->
        <div class="text-xs text-muted-foreground bg-muted p-3 rounded-md max-h-32 overflow-y-auto">
          <p class="font-medium mb-2">Selected products:</p>
          <ul class="space-y-1">
            <li v-for="productId in Array.from(selectedProducts).slice(0, 10)" :key="productId">
              {{products.find(p => p.id === productId)?.name || `Product #${productId}`}}
            </li>
            <li v-if="selectedProducts.size > 10" class="text-muted-foreground italic">
              ... and {{ selectedProducts.size - 10 }} more
            </li>
          </ul>
        </div>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="emit('close')">Cancel</Button>
        <Button @click="emit('confirm')" :disabled="adding">
          <Icon v-if="adding" name="lucide:loader-2" class="w-4 h-4 mr-2 animate-spin" />
          <Icon v-else name="lucide:shopping-cart" class="w-4 h-4 mr-2" />
          {{ adding ? 'Adding...' : 'Add to Shopping List' }}
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
