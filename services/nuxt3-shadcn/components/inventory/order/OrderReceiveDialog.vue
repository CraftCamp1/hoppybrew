<script setup lang="ts">
/**
 * Receive Item: quantity, unit, cost, expiry, storage, notes, and whether to
 * create the inventory item. The open state and the form are the page's
 * (`v-model:open`, `v-model:form`); Receive is an event. Extracted from
 * pages/inventory/orders/[ref].vue (#66).
 */
import type { ReceiveOrderInput, WantedItem } from '~/composables/useInventoryLedger'
import { orderItemName as getItemName } from '~/composables/orderDetail'
import { shoppingListUnitChoices } from '~/composables/shoppingList'

defineProps<{ selectedItem: WantedItem | null }>()

const open = defineModel<boolean>('open', { required: true })
const receiveForm = defineModel<ReceiveOrderInput>('form', { required: true })

const emit = defineEmits<{ submit: [] }>()
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="max-w-lg">
            <DialogHeader>
                <DialogTitle>Receive Item</DialogTitle>
                <DialogDescription>
                    {{ selectedItem ? getItemName(selectedItem) : '' }}
                </DialogDescription>
            </DialogHeader>
            <div class="space-y-4">
                <div class="grid grid-cols-2 gap-4">
                    <div>
                        <Label>Received Quantity *</Label>
                        <Input v-model.number="receiveForm.received_quantity" type="number" min="0" step="any" />
                    </div>
                    <div>
                        <Label>Unit</Label>
                        <Select v-model="receiveForm.unit">
                            <SelectTrigger><SelectValue /></SelectTrigger>
                            <SelectContent>
                                <SelectItem v-for="u in shoppingListUnitChoices(receiveForm.unit)" :key="u" :value="u">{{ u }}</SelectItem>
                            </SelectContent>
                        </Select>
                    </div>
                </div>
                <div>
                    <Label>Unit Cost (€) *</Label>
                    <Input v-model.number="receiveForm.unit_cost" type="number" min="0" step="0.01" />
                </div>
                <div class="grid grid-cols-2 gap-4">
                    <div>
                        <Label>Expiry Date</Label>
                        <Input v-model="receiveForm.expiry_date" type="date" />
                    </div>
                    <div>
                        <Label>Storage Location</Label>
                        <Input v-model="receiveForm.storage_location" placeholder="e.g. Freezer" />
                    </div>
                </div>
                <div v-if="!selectedItem?.stock_item_id" class="flex items-center gap-2">
                    <Checkbox id="create-stock" v-model:checked="receiveForm.create_stock_item" />
                    <Label for="create-stock" class="font-normal">Create inventory item if missing</Label>
                </div>
                <div>
                    <Label>Notes</Label>
                    <Textarea v-model="receiveForm.notes" rows="2" />
                </div>
            </div>
            <DialogFooter>
                <Button variant="outline" @click="open = false">Cancel</Button>
                <Button :disabled="!receiveForm.received_quantity" @click="emit('submit')">
                    <Icon name="lucide:circle-check" class="w-4 h-4 mr-2" />
                    Receive & Update Inventory
                </Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>
</template>
