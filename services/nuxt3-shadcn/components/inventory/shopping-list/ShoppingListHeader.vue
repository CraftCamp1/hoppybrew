<script setup lang="ts">
/**
 * The shopping list's title and its links: Orders, Product Catalog,
 * Inventory, and Add Item (not for a viewer, #581). Extracted from
 * pages/inventory/shopping-list/index.vue (#66); laid out by the shared
 * list-page header (#122).
 */
import { Button } from '@/components/ui/button'
import ListPageHeader from '@/components/list/ListPageHeader.vue'

withDefaults(defineProps<{ readOnly?: boolean; count?: string }>(), { readOnly: false, count: undefined })
const emit = defineEmits<{ go: [path: string]; add: [] }>()
</script>

<template>
    <ListPageHeader
        title="Shopping List"
        icon="lucide:shopping-cart"
        description="Track items to buy and manage orders"
        :count="count">
        <template #actions>
            <Button variant="outline" @click="emit('go', '/inventory/orders')">
                <Icon name="lucide:clock" class="w-4 h-4 mr-2" />
                Orders
            </Button>
            <Button variant="outline" @click="emit('go', '/products')">
                <Icon name="lucide:package-search" class="w-4 h-4 mr-2" />
                Product Catalog
            </Button>
            <Button variant="outline" @click="emit('go', '/inventory/manage')">
                <Icon name="lucide:package" class="w-4 h-4 mr-2" />
                Inventory
            </Button>
            <Button v-if="!readOnly" @click="emit('add')">
                <Icon name="lucide:plus" class="w-4 h-4 mr-2" />
                Add Item
            </Button>
        </template>
    </ListPageHeader>
</template>
