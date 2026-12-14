<script setup lang="ts">
/**
 * Mark Order as Shipped: tracking, expected delivery and notes for every
 * ordered row. The open state and the form are the page's (`v-model:open`,
 * `v-model:form`); Mark Shipped is an event. Extracted from
 * pages/inventory/orders/[ref].vue (#66).
 */
import type { MarkAsShippedInput } from '~/composables/useInventoryLedger'

defineProps<{ description: string }>()

const open = defineModel<boolean>('open', { required: true })
const shipForm = defineModel<MarkAsShippedInput>('form', { required: true })

const emit = defineEmits<{ submit: [] }>()
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="max-w-md">
            <DialogHeader>
                <DialogTitle class="flex items-center gap-2">
                    <Icon name="lucide:truck" class="w-5 h-5" />
                    Mark Order as Shipped
                </DialogTitle>
                <DialogDescription>
                    {{ description }}
                </DialogDescription>
            </DialogHeader>
            <div class="space-y-4">
                <div>
                    <Label>Tracking Number</Label>
                    <Input v-model="shipForm.tracking_number" placeholder="e.g. 1Z999AA…" />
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
                <Button @click="emit('submit')">
                    <Icon name="lucide:truck" class="w-4 h-4 mr-2" />
                    Mark Shipped
                </Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>
</template>
