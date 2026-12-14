<script setup lang="ts">
/**
 * The shopping list as a flat grid of cards (grouping is a table-mode
 * feature). Each card has its tick box, the next workflow step and delete;
 * the rest of the card opens the item. Extracted from
 * pages/inventory/shopping-list/index.vue (#66).
 */
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import type { WantedItem } from '~/composables/useInventoryLedger'
import {
    SHOPPING_LIST_PRIORITY as priorityConfig,
    SHOPPING_LIST_STATUS as statusConfig,
    wantedRowDeletable,
    formatShoppingListCurrency as formatCurrency,
    wantedItemName as getItemName,
} from '@/composables/shoppingList'

withDefaults(
    defineProps<{
        items: WantedItem[]
        isSelected: (item: WantedItem) => boolean
        getItemImage: (item: WantedItem) => string | null
        getItemLineCost: (item: WantedItem) => { total: number; display: string } | null
        /** A viewer: no tick boxes, no buttons (#581). */
        readOnly?: boolean
    }>(),
    { readOnly: false }
)

const emit = defineEmits<{
    toggleItem: [item: WantedItem, event: Event]
    open: [item: WantedItem]
    order: [item: WantedItem]
    ship: [item: WantedItem]
    receive: [item: WantedItem]
    delete: [item: WantedItem]
}>()
</script>

<template>
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        <Card
            v-for="item in items" :key="item.id"
            class="flex flex-col cursor-pointer transition-colors hover:bg-muted/30"
            :class="{ 'ring-2 ring-primary': isSelected(item) }"
            @click="emit('open', item)">
            <CardContent class="p-4 flex flex-col gap-3 flex-1">
                <div class="flex items-start gap-3">
                    <Checkbox
                        v-if="!readOnly"
                        :checked="isSelected(item)" aria-label="Select item"
                        @click.stop="(e: Event) => emit('toggleItem', item, e)" />
                    <div
                        class="w-12 h-12 rounded-lg overflow-hidden border flex-shrink-0"
                        :class="getItemImage(item) ? 'bg-white' : 'bg-muted flex items-center justify-center'">
                        <img
                            v-if="getItemImage(item)" :src="getItemImage(item) || ''" :alt="getItemName(item)"
                            class="w-full h-full object-contain" loading="lazy" decoding="async" />
                        <Icon v-else name="lucide:package" class="h-5 w-5 text-muted-foreground" />
                    </div>
                    <div class="min-w-0 flex-1">
                        <p class="font-medium truncate">{{ getItemName(item) }}</p>
                        <p v-if="item.reason" class="text-xs text-muted-foreground truncate">{{ item.reason }}</p>
                    </div>
                </div>
                <div class="flex flex-wrap gap-1.5">
                    <Badge variant="outline">{{ item.category || 'Other' }}</Badge>
                    <Badge :class="priorityConfig[item.priority]?.badge">{{ priorityConfig[item.priority]?.label }}</Badge>
                    <Badge :class="[statusConfig[item.status]?.color, 'text-white']">{{ statusConfig[item.status]?.label }}</Badge>
                </div>
                <div class="flex items-center justify-between text-sm">
                    <span class="text-muted-foreground">{{ item.quantity }} {{ item.unit || '' }}</span>
                    <span class="font-medium">
                        <template v-if="item.order_cost">{{ formatCurrency(item.order_cost) }}</template>
                        <template v-else-if="getItemLineCost(item)">{{ formatCurrency(getItemLineCost(item)!.total) }}</template>
                        <template v-else-if="item.estimated_cost">{{ formatCurrency(item.estimated_cost) }}</template>
                        <template v-else>–</template>
                    </span>
                </div>
                <div v-if="item.supplier_name" class="text-xs text-muted-foreground truncate">
                    {{ item.supplier_name }}
                </div>
                <div v-if="!readOnly" class="flex items-center gap-1 mt-auto pt-2 border-t" @click.stop>
                    <Button
                        v-if="item.status === 'wanted'" variant="ghost" size="sm" class="flex-1"
                        title="Mark as Ordered" @click="emit('order', item)">
                        <Icon name="lucide:arrow-right" class="h-4 w-4 mr-1" /> Order
                    </Button>
                    <Button
                        v-else-if="item.status === 'ordered'" variant="ghost" size="sm" class="flex-1"
                        title="Mark as Shipped" @click="emit('ship', item)">
                        <Icon name="lucide:truck" class="h-4 w-4 mr-1" /> Ship
                    </Button>
                    <Button
                        v-else-if="item.status === 'shipped'" variant="ghost" size="sm" class="flex-1"
                        title="Receive Order" @click="emit('receive', item)">
                        <Icon name="lucide:circle-check" class="h-4 w-4 mr-1" /> Receive
                    </Button>
                    <div v-else class="flex-1" />
                    <!-- Not a row received into stock, the record of its purchase (#613, #715.3) -->
                    <Button
                        v-if="wantedRowDeletable(item)"
                        variant="ghost" size="sm"
                        class="text-destructive hover:text-destructive hover:bg-destructive/10"
                        title="Delete" @click="emit('delete', item)">
                        <Icon name="lucide:trash" class="h-4 w-4" />
                    </Button>
                </div>
            </CardContent>
        </Card>
    </div>
</template>
