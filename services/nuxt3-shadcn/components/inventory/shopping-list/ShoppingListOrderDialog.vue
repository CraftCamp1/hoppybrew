<script setup lang="ts">
/**
 * The shopping list's Mark as Ordered dialog for one item. The open state
 * and the form are the page's (`v-model:open`, `v-model:form`); Mark Ordered
 * is an event. Extracted from pages/inventory/shopping-list/index.vue (#66).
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
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import type { MarkAsOrderedInput } from '~/composables/useInventoryLedger'
import type { ScrapingSupplier } from '~/composables/useSupplierScraper'
import { supplierIdFromSelect, supplierSelectValue } from '@/composables/shoppingList'

defineProps<{ itemName: string; suppliers: ScrapingSupplier[] }>()

const open = defineModel<boolean>('open', { required: true })
const orderForm = defineModel<MarkAsOrderedInput>('form', { required: true })

const emit = defineEmits<{ save: [] }>()
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="max-w-md">
            <DialogHeader>
                <DialogTitle>Mark as Ordered</DialogTitle>
                <DialogDescription>
                    Record order details for {{ itemName }}
                </DialogDescription>
            </DialogHeader>
            <div class="space-y-4">
                <div>
                    <Label>Supplier *</Label>
                    <!-- A string value: see supplierSelectValue (#581) -->
                    <Select
                        :model-value="supplierSelectValue(orderForm.supplier_id)"
                        @update:model-value="(v) => (orderForm.supplier_id = supplierIdFromSelect(v))">
                        <SelectTrigger>
                            <SelectValue placeholder="Select supplier" />
                        </SelectTrigger>
                        <SelectContent>
                            <SelectItem v-for="supplier in suppliers.filter((s) => s.id)" :key="supplier.id" :value="supplierSelectValue(supplier.id)">
                                {{ supplier.name }}
                            </SelectItem>
                        </SelectContent>
                    </Select>
                </div>
                <div>
                    <Label>Order Reference</Label>
                    <Input v-model="orderForm.order_reference" placeholder="e.g., ORD-12345" />
                </div>
                <div>
                    <Label>Order Cost (€)</Label>
                    <Input v-model.number="orderForm.order_cost" type="number" min="0" step="0.01" />
                </div>
                <div>
                    <Label>Notes</Label>
                    <Textarea v-model="orderForm.notes" rows="2" />
                </div>
            </div>
            <DialogFooter>
                <Button variant="outline" @click="open = false">Cancel</Button>
                <Button :disabled="!orderForm.supplier_id" @click="emit('save')">
                    Mark Ordered
                </Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>
</template>
