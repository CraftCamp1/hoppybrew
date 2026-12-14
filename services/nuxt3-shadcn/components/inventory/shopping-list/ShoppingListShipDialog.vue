<script setup lang="ts">
/**
 * The shopping list's Mark as Shipped dialog for one item. The open state
 * and the form are the page's (`v-model:open`, `v-model:form`); Mark Shipped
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
import { Textarea } from '@/components/ui/textarea'
import type { MarkAsShippedInput } from '~/composables/useInventoryLedger'

defineProps<{ itemName: string }>()

const open = defineModel<boolean>('open', { required: true })
const shipForm = defineModel<MarkAsShippedInput>('form', { required: true })

const emit = defineEmits<{ save: [] }>()
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="max-w-md">
            <DialogHeader>
                <DialogTitle>Mark as Shipped</DialogTitle>
                <DialogDescription>
                    Record shipping info for {{ itemName }}
                </DialogDescription>
            </DialogHeader>
            <div class="space-y-4">
                <div>
                    <Label>Tracking Number</Label>
                    <Input v-model="shipForm.tracking_number" placeholder="e.g., 1Z999AA..." />
                </div>
                <div>
                    <Label>Expected Delivery</Label>
                    <Input v-model="shipForm.expected_delivery" type="date" />
                </div>
                <div>
                    <Label>Notes</Label>
                    <Textarea v-model="shipForm.notes" rows="2" />
                </div>
            </div>
            <DialogFooter>
                <Button variant="outline" @click="open = false">Cancel</Button>
                <Button @click="emit('save')">
                    Mark Shipped
                </Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>
</template>
