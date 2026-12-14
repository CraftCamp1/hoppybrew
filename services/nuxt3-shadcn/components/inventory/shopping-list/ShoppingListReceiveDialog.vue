<script setup lang="ts">
/**
 * The shopping list's Receive Order dialog for one item: what arrived, at
 * what cost, its lot and dates, and whether to create the inventory item.
 * The open state and the form are the page's (`v-model:open`,
 * `v-model:form`); Receive & Update Inventory is an event. Extracted from
 * pages/inventory/shopping-list/index.vue (#66).
 */
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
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
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import type { ReceiveOrderInput, WantedItem } from '~/composables/useInventoryLedger'
import { SHOPPING_LIST_UNITS as units, wantedItemName as getItemName } from '@/composables/shoppingList'

defineProps<{ item: WantedItem | null }>()

const open = defineModel<boolean>('open', { required: true })
const receiveForm = defineModel<ReceiveOrderInput>('form', { required: true })

const emit = defineEmits<{ save: [] }>()
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="max-w-lg">
            <DialogHeader>
                <DialogTitle>Receive Order</DialogTitle>
                <DialogDescription>
                    Record received items for {{ item ? getItemName(item) : '' }}
                </DialogDescription>
            </DialogHeader>
            <div class="space-y-4">
                <div class="grid grid-cols-2 gap-4">
                    <div>
                        <Label>Received Quantity *</Label>
                        <Input v-model.number="receiveForm.received_quantity" type="number" min="0" step="1" />
                    </div>
                    <div>
                        <Label>Unit</Label>
                        <Select v-model="receiveForm.unit">
                            <SelectTrigger>
                                <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                                <SelectItem v-for="unit in units" :key="unit" :value="unit">{{ unit }}</SelectItem>
                            </SelectContent>
                        </Select>
                    </div>
                </div>
                <div>
                    <Label>Unit Cost (€) *</Label>
                    <Input v-model.number="receiveForm.unit_cost" type="number" min="0" step="0.01" />
                </div>
                <div>
                    <Label>Lot Number</Label>
                    <Input v-model="receiveForm.lot_number" placeholder="Optional batch/lot number" />
                </div>
                <div class="grid grid-cols-2 gap-4">
                    <div>
                        <Label>Expiry Date</Label>
                        <Input v-model="receiveForm.expiry_date" type="date" />
                    </div>
                    <div>
                        <Label>Manufacture Date</Label>
                        <Input v-model="receiveForm.manufacture_date" type="date" />
                    </div>
                </div>
                <div>
                    <Label>Storage Location</Label>
                    <Input v-model="receiveForm.storage_location" placeholder="e.g., Freezer, Shelf A" />
                </div>
                <div v-if="!item?.stock_item_id" class="flex items-center gap-2">
                    <Checkbox id="create-inventory-item" v-model:checked="receiveForm.create_stock_item" />
                    <Label for="create-inventory-item" class="font-normal">
                        Create inventory item if missing
                    </Label>
                </div>
                <div v-if="receiveForm.create_stock_item && !item?.stock_item_id">
                    <Label>Inventory Item Name</Label>
                    <Input v-model="receiveForm.stock_item_name" />
                </div>
                <div>
                    <Label>Notes</Label>
                    <Textarea v-model="receiveForm.notes" rows="2" />
                </div>
            </div>
            <DialogFooter>
                <Button variant="outline" @click="open = false">Cancel</Button>
                <Button :disabled="!receiveForm.received_quantity" @click="emit('save')">
                    Receive & Update Inventory
                </Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>
</template>
