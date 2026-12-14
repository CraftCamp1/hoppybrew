<script setup lang="ts">
/**
 * The shopping list's filter bar: search, status, priority, grouping and
 * the table/cards toggle. The values are the page's (v-model); a new status
 * or priority sends `reload`, because the API filters by priority and by a
 * received or cancelled status (see `useShoppingList`).
 * Extracted from pages/inventory/shopping-list/index.vue (#66); built on the
 * shared list-page toolbar and view toggle (#122).
 */
import ListToolbar from '@/components/list/ListToolbar.vue'
import ListViewToggle from '@/components/list/ListViewToggle.vue'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import type { WantedItemPriority } from '~/composables/useInventoryLedger'
import type { ShoppingListGroupBy, ShoppingListStatusFilter } from '@/composables/shoppingList'

const search = defineModel<string>('search', { required: true })
const status = defineModel<ShoppingListStatusFilter>('status', { required: true })
const priority = defineModel<WantedItemPriority | 'all'>('priority', { required: true })
const groupBy = defineModel<ShoppingListGroupBy>('groupBy', { required: true })
const viewMode = defineModel<'table' | 'cards'>('viewMode', { required: true })

const emit = defineEmits<{ reload: [] }>()
</script>

<template>
    <ListToolbar v-model:search="search" placeholder="Search items...">
        <Select v-model="status" @update:model-value="emit('reload')">
            <SelectTrigger class="w-full sm:w-[150px]" aria-label="Status">
                <SelectValue placeholder="Status" />
            </SelectTrigger>
            <SelectContent>
                <SelectItem value="all">All Status</SelectItem>
                <SelectItem value="wanted">Wanted</SelectItem>
                <SelectItem value="in_progress">Ordered / Shipped</SelectItem>
                <SelectItem value="ordered">Ordered</SelectItem>
                <SelectItem value="shipped">Shipped</SelectItem>
                <SelectItem value="received">Received</SelectItem>
                <SelectItem value="cancelled">Cancelled</SelectItem>
            </SelectContent>
        </Select>
        <Select v-model="priority" @update:model-value="emit('reload')">
            <SelectTrigger class="w-full sm:w-[150px]" aria-label="Priority">
                <SelectValue placeholder="Priority" />
            </SelectTrigger>
            <SelectContent>
                <SelectItem value="all">All Priority</SelectItem>
                <SelectItem value="urgent">Urgent</SelectItem>
                <SelectItem value="high">High</SelectItem>
                <SelectItem value="normal">Normal</SelectItem>
                <SelectItem value="low">Low</SelectItem>
            </SelectContent>
        </Select>
        <Select v-model="groupBy">
            <SelectTrigger class="w-full sm:w-[150px]" aria-label="Group by">
                <SelectValue placeholder="Group by" />
            </SelectTrigger>
            <SelectContent>
                <SelectItem value="status">By Status</SelectItem>
                <SelectItem value="category">By Category</SelectItem>
                <SelectItem value="supplier">By Supplier</SelectItem>
                <SelectItem value="none">No Grouping</SelectItem>
            </SelectContent>
        </Select>
        <template #end>
            <ListViewToggle v-model="viewMode" />
        </template>
    </ListToolbar>
</template>
