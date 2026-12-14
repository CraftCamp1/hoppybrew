<script setup lang="ts">
/**
 * Manage Inventory's Adjust Inventory dialog: set what is on hand, with a
 * reason.
 *
 * Extracted from pages/inventory/manage.vue (#66). The open state and the
 * form are the page's (`v-model:open`, `v-model:form`); Adjust Inventory is an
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
import type { AdjustmentInput, StockItem } from '~/composables/useInventoryLedger'
import { formatStockQuantity, INVENTORY_UNITS } from '@/composables/inventoryManage'

defineProps<{
  item: StockItem | null
}>()

const open = defineModel<boolean>('open', { required: true })
const adjustForm = defineModel<AdjustmentInput>('form', { required: true })

const emit = defineEmits<{
  save: []
}>()
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle>Adjust Inventory</DialogTitle>
        <DialogDescription>
          Correct inventory level for {{ item?.name }}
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
            <Label>New Quantity *</Label>
            <Input v-model.number="adjustForm.new_quantity" type="number" min="0" step="1" />
          </div>
          <div>
            <Label>Unit</Label>
            <Select v-model="adjustForm.unit">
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
          <Label>Reason *</Label>
          <Select v-model="adjustForm.reason">
            <SelectTrigger>
              <SelectValue placeholder="Select reason" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="inventory_count">Physical count / Inventory</SelectItem>
              <SelectItem value="spillage">Spillage</SelectItem>
              <SelectItem value="spoilage">Spoilage</SelectItem>
              <SelectItem value="damage">Damaged</SelectItem>
              <SelectItem value="correction">Data correction</SelectItem>
              <SelectItem value="other">Other</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div>
          <Label>Notes</Label>
          <Textarea v-model="adjustForm.notes" rows="2" placeholder="Explain the adjustment" />
        </div>
      </div>
      <DialogFooter>
        <Button variant="outline" @click="open = false">Cancel</Button>
        <Button @click="emit('save')" :disabled="!adjustForm.reason">
          Adjust Inventory
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
