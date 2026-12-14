<script setup lang="ts">
/**
 * Manage Inventory's Record Purchase dialog.
 *
 * Extracted from pages/inventory/manage.vue (#66). The open state and the
 * form are the page's (`v-model:open`, `v-model:form`); Record Purchase is an
 * event.
 */
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import type { PurchaseTransactionInput, StockItem } from '~/composables/useInventoryLedger'
import type { ScrapingSupplier } from '~/composables/useSupplierScraper'
import { withIds } from '~/lib/withIds'
import { INVENTORY_UNITS } from '@/composables/inventoryManage'

defineProps<{
  item: StockItem | null
  suppliers: ScrapingSupplier[]
}>()

const open = defineModel<boolean>('open', { required: true })
const purchaseForm = defineModel<PurchaseTransactionInput>('form', { required: true })

const emit = defineEmits<{
  save: []
}>()
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle>Record Purchase</DialogTitle>
        <DialogDescription>
          Add inventory for {{ item?.name }}
        </DialogDescription>
      </DialogHeader>
      <div class="space-y-4">
        <div class="grid grid-cols-2 gap-4">
          <div>
            <Label>Quantity *</Label>
            <Input v-model.number="purchaseForm.quantity" type="number" min="0" step="1" />
          </div>
          <div>
            <Label>Unit</Label>
            <Select v-model="purchaseForm.unit">
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem v-for="unit in INVENTORY_UNITS" :key="unit" :value="unit">{{ unit }}</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>
        <div>
          <Label>Unit Cost ({{ purchaseForm.currency || 'EUR' }}) *</Label>
          <Input v-model.number="purchaseForm.unit_cost" type="number" min="0" step="0.01" />
        </div>
        <div>
          <Label>Supplier</Label>
          <Select v-model="purchaseForm.supplier_id">
            <SelectTrigger>
              <SelectValue placeholder="Select supplier" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem v-for="supplier in withIds(suppliers)" :key="supplier.id" :value="supplier.id">
                {{ supplier.name }}
              </SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div>
          <Label>Lot Number</Label>
          <Input v-model="purchaseForm.lot_number" placeholder="Optional" />
        </div>
        <div class="grid grid-cols-2 gap-4">
          <div>
            <Label>Expiry Date</Label>
            <Input v-model="purchaseForm.expiry_date" type="date" />
          </div>
          <div>
            <Label>Purchase Date</Label>
            <Input v-model="purchaseForm.transaction_date" type="date" />
          </div>
        </div>
        <div>
          <Label>Order Reference</Label>
          <Input v-model="purchaseForm.order_reference" placeholder="e.g., ORD-12345" />
        </div>
        <div>
          <Label>Notes</Label>
          <Textarea v-model="purchaseForm.notes" rows="2" />
        </div>
      </div>
      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button @click="emit('save')" :disabled="!purchaseForm.quantity || !purchaseForm.unit_cost">
          Record Purchase
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
