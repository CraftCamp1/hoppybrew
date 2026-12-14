<script setup lang="ts">
/**
 * The shopping list's Add to Shopping List dialog. The open state and the
 * form are the page's (`v-model:open`, `v-model:form`); Add Item is an event.
 * Extracted from pages/inventory/shopping-list/index.vue (#66).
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
import {
    SHOPPING_LIST_CATEGORIES as categories,
    SHOPPING_LIST_UNITS as units,
    type NewWantedItemForm,
} from '@/composables/shoppingList'

const open = defineModel<boolean>('open', { required: true })
const newItem = defineModel<NewWantedItemForm>('form', { required: true })

const emit = defineEmits<{ save: [] }>()
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="max-w-md">
            <DialogHeader>
                <DialogTitle>Add to Shopping List</DialogTitle>
                <DialogDescription>
                    Add an item you want to purchase
                </DialogDescription>
            </DialogHeader>
            <div class="space-y-4">
                <div>
                    <Label>Item Name</Label>
                    <Input v-model="newItem.custom_name" placeholder="e.g., Cascade Hops" />
                </div>
                <div>
                    <Label>Category</Label>
                    <Select v-model="newItem.category">
                        <SelectTrigger>
                            <SelectValue placeholder="Select category" />
                        </SelectTrigger>
                        <SelectContent>
                            <SelectItem v-for="cat in categories" :key="cat.value" :value="cat.value">
                                {{ cat.label }}
                            </SelectItem>
                        </SelectContent>
                    </Select>
                </div>
                <div class="grid grid-cols-2 gap-4">
                    <div>
                        <Label>Quantity</Label>
                        <Input v-model.number="newItem.quantity" type="number" min="0" step="1" />
                    </div>
                    <div>
                        <Label>Unit</Label>
                        <Select v-model="newItem.unit">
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
                    <Label>Priority</Label>
                    <Select v-model="newItem.priority">
                        <SelectTrigger>
                            <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                            <SelectItem value="low">Low</SelectItem>
                            <SelectItem value="normal">Normal</SelectItem>
                            <SelectItem value="high">High</SelectItem>
                            <SelectItem value="urgent">Urgent</SelectItem>
                        </SelectContent>
                    </Select>
                </div>
                <div>
                    <Label>Estimated Cost (€)</Label>
                    <Input
                        v-model.number="newItem.estimated_cost" type="number" min="0" step="0.01"
                        placeholder="0.00" />
                </div>
                <div>
                    <Label>Reason / Notes</Label>
                    <Textarea v-model="newItem.reason" placeholder="Why do you need this?" rows="2" />
                </div>
            </div>
            <DialogFooter>
                <Button variant="outline" @click="open = false">Cancel</Button>
                <Button :disabled="!newItem.custom_name" @click="emit('save')">
                    Add Item
                </Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>
</template>
