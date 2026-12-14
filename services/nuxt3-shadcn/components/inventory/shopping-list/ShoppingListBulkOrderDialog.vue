<script setup lang="ts">
import { plural } from '~/lib/plural'
/**
 * The shopping list's Create Order dialog: the ticked wanted items go out
 * as one order under one supplier and reference. The open state and the
 * form are the page's (`v-model:open`, `v-model:form`); Mark as Ordered is an
 * event. Extracted from pages/inventory/shopping-list/index.vue (#66).
 *
 * After a partly failed order the items that went through are no longer
 * ticked, so the list here is the ones left to send, and `failures` says why
 * each of them was refused (#581).
 */
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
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
import type { WantedItem } from '~/composables/useInventoryLedger'
import type { ScrapingSupplier } from '~/composables/useSupplierScraper'
import {
    supplierIdFromSelect,
    supplierSelectValue,
    wantedItemName as getItemName,
    type BulkOrderFailure,
    type BulkOrderForm,
} from '@/composables/shoppingList'

withDefaults(
    defineProps<{
        selectedCount: number
        wantedItems: WantedItem[]
        suppliers: ScrapingSupplier[]
        getItemImage: (item: WantedItem) => string | null
        failures?: BulkOrderFailure[]
    }>(),
    { failures: () => [] }
)

const open = defineModel<boolean>('open', { required: true })
const bulkOrderForm = defineModel<BulkOrderForm>('form', { required: true })

const emit = defineEmits<{ save: [] }>()
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="max-w-md">
            <DialogHeader>
                <DialogTitle class="flex items-center gap-2">
                    <Icon name="lucide:list-checks" class="w-5 h-5" />
                    Create Order for {{ wantedItems.length }} Item{{ wantedItems.length !== 1 ? 's' : '' }}
                </DialogTitle>
                <DialogDescription>
                    All selected items will be marked as ordered under this reference
                </DialogDescription>
            </DialogHeader>
            <div class="space-y-4">
                <!-- What the last attempt could not order, and why (#581) -->
                <Alert v-if="failures.length > 0" variant="destructive" data-testid="bulk-order-failures">
                    <Icon name="lucide:triangle-alert" class="h-4 w-4" />
                    <AlertTitle>
                        {{ failures.length }} item{{ failures.length !== 1 ? 's were' : ' was' }} not ordered
                    </AlertTitle>
                    <AlertDescription>
                        <ul class="list-disc pl-4 space-y-0.5">
                            <li v-for="f in failures" :key="f.id">
                                <span class="font-medium">{{ f.name }}</span>: {{ f.reason }}
                            </li>
                        </ul>
                        <p class="mt-1">Mark as Ordered again sends only these.</p>
                    </AlertDescription>
                </Alert>
                <!-- Item summary -->
                <div class="rounded-md border bg-muted/30 divide-y max-h-40 overflow-y-auto">
                    <div
                        v-for="item in wantedItems" :key="item.id"
                        class="px-3 py-2 flex items-center gap-2 text-sm">
                        <div v-if="getItemImage(item)" class="w-7 h-7 rounded border bg-white flex-shrink-0">
                            <img
                                :src="getItemImage(item) || ''" :alt="getItemName(item)"
                                class="w-full h-full object-contain" />
                        </div>
                        <Icon v-else name="lucide:package" class="w-4 h-4 text-muted-foreground flex-shrink-0" />
                        <span class="flex-1 truncate font-medium">{{ getItemName(item) }}</span>
                        <span class="text-muted-foreground">{{ item.quantity }} {{ item.unit }}</span>
                    </div>
                </div>
                <div
                    v-if="selectedCount > wantedItems.length"
                    class="text-xs text-muted-foreground flex items-center gap-1">
                    <Icon name="lucide:triangle-alert" class="w-3 h-3 text-yellow-500" />
                    {{ plural(selectedCount - wantedItems.length, 'non-wanted item') }} will be skipped
                </div>
                <div>
                    <Label>Supplier *</Label>
                    <!-- A string value: see supplierSelectValue (#581) -->
                    <Select
                        :model-value="supplierSelectValue(bulkOrderForm.supplier_id)"
                        @update:model-value="(v) => (bulkOrderForm.supplier_id = supplierIdFromSelect(v))">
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
                    <Input v-model="bulkOrderForm.order_reference" placeholder="e.g., INV-12345" />
                </div>
                <div>
                    <Label>Notes</Label>
                    <Textarea v-model="bulkOrderForm.notes" rows="2" placeholder="Optional notes for all items" />
                </div>
            </div>
            <DialogFooter>
                <Button variant="outline" @click="open = false">Cancel</Button>
                <Button :disabled="!bulkOrderForm.supplier_id || wantedItems.length === 0" @click="emit('save')">
                    <Icon name="lucide:list-checks" class="w-4 h-4 mr-2" />
                    Mark {{ wantedItems.length }} as Ordered
                </Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>
</template>
