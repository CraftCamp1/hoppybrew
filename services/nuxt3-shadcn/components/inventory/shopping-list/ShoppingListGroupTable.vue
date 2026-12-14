<script setup lang="ts">
/**
 * One group of the shopping-list table: its heading and count, then a table
 * whose items of one order sit under a header row for that order. The
 * selection, the folded orders and the prices are the page's; they come in
 * as functions, and every action goes back up as an event. Extracted from
 * pages/inventory/shopping-list/index.vue (#66).
 */
import { Badge } from '@/components/ui/badge'
import { Card } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { Table, TableBody, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import type { WantedItem } from '~/composables/useInventoryLedger'
import {
    SHOPPING_LIST_STATUS as statusConfig,
    startsWantedOrder,
    wantedOrderGroupInfo,
    wantedOrderKey,
    type ShoppingListGroupBy,
} from '@/composables/shoppingList'
import ShoppingListItemRow from '@/components/inventory/shopping-list/ShoppingListItemRow.vue'
import ShoppingListOrderRow from '@/components/inventory/shopping-list/ShoppingListOrderRow.vue'

withDefaults(
    defineProps<{
        groupName: string
        groupItems: WantedItem[]
        groupBy: ShoppingListGroupBy
        allSelected: boolean
        indeterminate: boolean
        isSelected: (item: WantedItem) => boolean
        /** By `wantedOrderKey`: an order is its supplier and its reference (#701). */
        isOrderCollapsed: (orderKey: string) => boolean
        getItemImage: (item: WantedItem) => string | null
        getItemLineCost: (item: WantedItem) => { total: number; display: string } | null
        /** A viewer: no tick boxes, no actions (#581). */
        readOnly?: boolean
    }>(),
    { readOnly: false }
)

const emit = defineEmits<{
    toggleGroup: [event: Event]
    toggleItem: [item: WantedItem, event: Event]
    toggleOrder: [orderKey: string, event: Event]
    /** The order page needs the supplier too (#715.4). */
    openOrder: [orderRef: string, supplierId: number | null]
    open: [item: WantedItem]
    openProduct: [productId: number]
    order: [item: WantedItem]
    ship: [item: WantedItem]
    receive: [item: WantedItem]
    delete: [item: WantedItem]
}>()
</script>

<template>
    <div>
        <h2 class="text-lg font-semibold mb-3 flex items-center gap-2">
            <Icon
                v-if="groupBy === 'status'"
                :name="statusConfig[groupItems[0]?.status]?.icon || 'lucide:package'"
                :class="['h-5 w-5', groupBy === 'status' ? statusConfig[groupItems[0]?.status]?.color.replace('bg-', 'text-') : 'text-muted-foreground']" />
            {{ groupName }}
            <Badge variant="secondary" class="ml-2">{{ groupItems.length }}</Badge>
        </h2>

        <Card>
            <Table>
                <TableHeader>
                    <TableRow>
                        <TableHead class="w-10 pl-3">
                            <Checkbox
                                v-if="!readOnly"
                                :checked="allSelected"
                                :indeterminate="indeterminate"
                                aria-label="Select all in group"
                                @click="(e: Event) => emit('toggleGroup', e)" />
                        </TableHead>
                        <TableHead>Item</TableHead>
                        <TableHead>Category</TableHead>
                        <TableHead class="text-right">Qty</TableHead>
                        <TableHead>Priority</TableHead>
                        <TableHead v-if="groupBy !== 'status'">Status</TableHead>
                        <TableHead class="text-right">Price</TableHead>
                        <TableHead>Supplier</TableHead>
                        <TableHead class="text-right">{{ readOnly ? '' : 'Actions' }}</TableHead>
                    </TableRow>
                </TableHeader>
                <TableBody>
                    <template v-for="(item, idx) in groupItems" :key="item.id">
                    <!-- Order header row — shown once per order (supplier and reference) -->
                    <ShoppingListOrderRow
                        v-if="item.order_reference && startsWantedOrder(groupItems, idx)"
                        :order-ref="item.order_reference"
                        :info="wantedOrderGroupInfo(groupItems, item)"
                        :collapsed="isOrderCollapsed(wantedOrderKey(item))"
                        @open="emit('openOrder', item.order_reference, item.ordered_from_supplier_id ?? null)"
                        @toggle="(e: Event) => emit('toggleOrder', wantedOrderKey(item), e)" />
                    <!-- Item row — hidden when its order group is collapsed -->
                    <ShoppingListItemRow
                        v-show="!item.order_reference || !isOrderCollapsed(wantedOrderKey(item))"
                        :item="item"
                        :group-by="groupBy"
                        :selected="isSelected(item)"
                        :image="getItemImage(item)"
                        :line-cost="getItemLineCost(item)"
                        :read-only="readOnly"
                        @open="emit('open', item)"
                        @open-product="emit('openProduct', item.product_id!)"
                        @toggle="(e: Event) => emit('toggleItem', item, e)"
                        @order="emit('order', item)"
                        @ship="emit('ship', item)"
                        @receive="emit('receive', item)"
                        @delete="emit('delete', item)" />
                    </template>
                </TableBody>
            </Table>
        </Card>
    </div>
</template>
