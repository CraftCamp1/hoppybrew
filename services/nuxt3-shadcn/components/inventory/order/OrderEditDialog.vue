<script setup lang="ts">
/**
 * Edit Order: reference, supplier, tracking, expected delivery and notes for
 * every row of the order. The open state and the form are the page's
 * (`v-model:open`, `v-model:form`); Save Changes is an event. Extracted from
 * pages/inventory/orders/[ref].vue (#66).
 */
import type { ScrapingSupplier } from '~/composables/useSupplierScraper'
import { computed } from 'vue'
import { orderAllOf as allOf } from '~/composables/orderDetail'
import { safeOrderReference } from '~/composables/orderList'
import { withIds } from '~/lib/withIds'

const props = defineProps<{ itemCount: number; suppliers: ScrapingSupplier[]; currentRef?: string }>()

const open = defineModel<boolean>('open', { required: true })
const editForm = defineModel<{
    order_reference: string
    supplier_id: number | null
    tracking_number: string
    expected_delivery: string
    notes: string
}>('form', { required: true })

const emit = defineEmits<{ submit: [] }>()

// '/', '\\', '?', '#' and '%' cannot be in a reference (#699): a new one
// is saved with each as '-', and the dialog says so before. The reference
// the order already has is kept as it is.
const storedAs = computed(() => {
    const typed = editForm.value.order_reference ?? ''
    if (typed === props.currentRef) return null
    const safe = safeOrderReference(typed)
    return safe === typed ? null : safe
})
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="max-w-md">
            <DialogHeader>
                <DialogTitle class="flex items-center gap-2">
                    <Icon name="lucide:pencil" class="w-4 h-4" />Edit Order
                </DialogTitle>
                <DialogDescription>
                    Changes apply to {{ allOf(itemCount, 'item') }} in this order
                </DialogDescription>
            </DialogHeader>
            <div class="space-y-4">
                <div>
                    <Label>Order Reference</Label>
                    <Input v-model="editForm.order_reference" placeholder="e.g. INV-24021270" />
                    <p class="text-xs text-muted-foreground mt-1">Changing this renames the order and updates the URL</p>
                    <p v-if="storedAs" class="text-xs text-amber-600 mt-1" data-testid="order-reference-stored-as">
                        / \ ? # and % cannot be in a reference: it is saved as “{{ storedAs }}”.
                    </p>
                </div>
                <div>
                    <Label>Supplier</Label>
                    <Select v-model="editForm.supplier_id">
                        <SelectTrigger><SelectValue placeholder="Select supplier" /></SelectTrigger>
                        <SelectContent>
                            <SelectItem v-for="s in withIds(suppliers)" :key="s.id" :value="s.id">{{ s.name }}</SelectItem>
                        </SelectContent>
                    </Select>
                </div>
                <div>
                    <Label>Tracking Number</Label>
                    <Input v-model="editForm.tracking_number" placeholder="e.g. 1Z999AA…" />
                </div>
                <div>
                    <Label>Expected Delivery</Label>
                    <Input v-model="editForm.expected_delivery" type="date" />
                </div>
                <div>
                    <Label>Notes</Label>
                    <Textarea v-model="editForm.notes" rows="2" placeholder="Optional notes appended to all items" />
                </div>
            </div>
            <DialogFooter>
                <Button variant="outline" @click="open = false">Cancel</Button>
                <Button @click="emit('submit')">Save Changes</Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>
</template>
