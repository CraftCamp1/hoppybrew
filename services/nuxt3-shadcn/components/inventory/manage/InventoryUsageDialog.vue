<script setup lang="ts">
/**
 * Manage Inventory's Record Usage dialog.
 *
 * Extracted from pages/inventory/manage.vue (#66). The open state and the
 * form are the page's (`v-model:open`, `v-model:form`); Record Usage is an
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
import type { StockItem, UsageTransactionInput } from '~/composables/useInventoryLedger'
import { formatStockQuantity, INVENTORY_UNITS } from '@/composables/inventoryManage'

defineProps<{
  item: StockItem | null
}>()

const open = defineModel<boolean>('open', { required: true })
const usageForm = defineModel<UsageTransactionInput>('form', { required: true })

const emit = defineEmits<{
  save: []
}>()
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle>Record Usage</DialogTitle>
        <DialogDescription>
          Record usage of {{ item?.name }}
        </DialogDescription>
      </DialogHeader>
      <div class="space-y-4">
        <div class="p-3 bg-muted rounded-lg">
          <div class="text-sm text-muted-foreground">On Hand</div>
          <div class="text-lg font-bold">
            {{ formatStockQuantity(item?.current_stock, item?.current_stock_unit) }}
          </div>
        </div>
        <div class="grid grid-cols-2 gap-4">
          <div>
            <Label>Quantity Used *</Label>
            <Input v-model.number="usageForm.quantity" type="number" min="0" step="1" />
          </div>
          <div>
            <Label>Unit</Label>
            <Select v-model="usageForm.unit">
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
          <Label>Batch ID (optional)</Label>
          <Input v-model.number="usageForm.batch_id" type="number" placeholder="Link to brew batch" />
        </div>
        <div>
          <Label>Lot Number (optional)</Label>
          <Input v-model="usageForm.lot_number" placeholder="From specific lot" />
        </div>
        <div>
          <Label>Notes</Label>
          <Textarea v-model="usageForm.notes" rows="2" />
        </div>
      </div>
      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button @click="emit('save')" :disabled="!usageForm.quantity">
          Record Usage
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
