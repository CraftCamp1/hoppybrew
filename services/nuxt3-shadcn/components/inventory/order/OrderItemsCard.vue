<script setup lang="ts">
/**
 * "Items in this order": each row with its picture, quantity, cost and
 * status, and its Receive, ship and revert buttons. The actions are events;
 * the page does the work. Extracted from pages/inventory/orders/[ref].vue
 * (#66).
 *
 * On a phone (below `sm`) each row is a card-like block instead of a table
 * row (#770): the item on its own line, then quantity, cost and status, and
 * the actions at the end of that line, wrapping under it when they do not
 * fit. Five columns were wider than a 390 px screen, so Receive and Mark
 * received could only be reached by scrolling sideways. The column heads are
 * hidden there, as each value says what it is beside the item.
 */
import type { WantedItem } from '~/composables/useInventoryLedger'
import {
    ORDER_ITEM_STATUS_CONFIG as itemStatusConfig,
    ORDER_PREV_STATUS as prevStatus,
    formatOrderCurrency as formatCurrency,
    isNonStockLine,
    orderItemName as getItemName,
    orderRowDeletable,
} from '~/composables/orderDetail'
import { rowOriginalText } from '~/composables/orderTotals'

const props = defineProps<{
    items: WantedItem[]
    productImageById: Map<number, string>
}>()

const emit = defineEmits<{
    'open-product': [productId: number]
    'open-item': [itemId: number]
    receive: [item: WantedItem]
    ship: [item: WantedItem]
    revert: [item: WantedItem]
    /** A shipping, fee, discount or refund line: received with no stock (#701.2). */
    'receive-line': [item: WantedItem]
    delete: [item: WantedItem]
}>()

// Goods are received into stock; a line that is not goods is only marked
// received (#701.2), from any status before received.
const marksReceived = (item: WantedItem) =>
    isNonStockLine(item) && ['wanted', 'ordered', 'shipped'].includes(item.status)

const getItemImage = (item: WantedItem) =>
    item.product_id ? (props.productImageById.get(item.product_id) ?? null) : null
</script>

<template>
    <Card>
        <CardHeader class="pb-2">
            <CardTitle class="text-base">Items in this order</CardTitle>
        </CardHeader>
        <Table class="max-sm:block">
            <TableHeader class="max-sm:hidden">
                <TableRow>
                    <TableHead>Item</TableHead>
                    <TableHead class="text-right">Qty</TableHead>
                    <!-- Each row's cost without VAT; the card above says incl. VAT (#719.4) -->
                    <TableHead class="text-right">Cost excl. VAT</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead class="text-right">Action</TableHead>
                </TableRow>
            </TableHeader>
            <TableBody class="max-sm:block">
                <TableRow
                    v-for="item in items" :key="item.id"
                    class="max-sm:flex max-sm:flex-wrap max-sm:items-center max-sm:gap-x-3 max-sm:px-4 max-sm:py-3">
                    <TableCell class="max-sm:basis-full max-sm:p-0 max-sm:pb-1">
                        <div class="flex items-center gap-2">
                            <div
                                v-if="getItemImage(item)"
                                class="w-10 h-10 rounded border bg-white flex-shrink-0 cursor-pointer"
                                @click="item.product_id && emit('open-product', item.product_id)">
                                <img
                                    :src="getItemImage(item) || ''" :alt="getItemName(item)"
                                    class="w-full h-full object-contain" />
                            </div>
                            <div v-else class="w-10 h-10 rounded border bg-muted flex items-center justify-center flex-shrink-0">
                                <Icon name="lucide:package" class="h-4 w-4 text-muted-foreground" />
                            </div>
                            <span
                                class="font-medium cursor-pointer hover:text-primary hover:underline"
                                @click="emit('open-item', item.id)">
                                {{ getItemName(item) }}
                            </span>
                        </div>
                    </TableCell>
                    <TableCell class="text-right max-sm:p-0 max-sm:whitespace-nowrap">{{ item.quantity }} {{ item.unit }}</TableCell>
                    <TableCell class="text-right max-sm:p-0 max-sm:text-left max-sm:whitespace-nowrap">
                        {{ formatCurrency(item.order_cost) }}
                        <div v-if="rowOriginalText(item)" class="text-xs text-muted-foreground">{{ rowOriginalText(item) }}</div>
                    </TableCell>
                    <TableCell class="max-sm:p-0">
                        <Badge :class="[itemStatusConfig[item.status]?.color, 'text-white']">
                            {{ itemStatusConfig[item.status]?.label }}
                        </Badge>
                    </TableCell>
                    <TableCell class="text-right max-sm:p-0 max-sm:ml-auto">
                        <div class="flex items-center justify-end gap-1">
                            <Button
                                v-if="marksReceived(item)" size="sm" variant="outline"
                                title="Mark received, with no stock item"
                                @click="emit('receive-line', item)">
                                <Icon name="lucide:circle-check" class="w-4 h-4 mr-1" />
                                Mark received
                            </Button>
                            <Button
                                v-else-if="item.status === 'shipped'" size="sm" variant="outline"
                                @click="emit('receive', item)">
                                <Icon name="lucide:circle-check" class="w-4 h-4 mr-1" />
                                Receive
                            </Button>
                            <Button
                                v-else-if="item.status === 'ordered'" size="sm" variant="ghost"
                                title="Mark this item shipped individually"
                                @click="emit('ship', item)">
                                <Icon name="lucide:truck" class="w-4 h-4" />
                            </Button>
                            <span
                                v-else-if="item.status === 'received'"
                                class="text-xs text-muted-foreground">Done</span>
                            <!-- Revert button — step status back one level -->
                            <Button
                                v-if="prevStatus[item.status]" size="sm" variant="ghost"
                                :title="`Revert to ${prevStatus[item.status]}`"
                                class="text-muted-foreground hover:text-foreground"
                                @click="emit('revert', item)">
                                <Icon name="lucide:rotate-ccw" class="w-4 h-4" />
                            </Button>
                            <Button
                                v-if="orderRowDeletable(item)" size="sm" variant="ghost"
                                title="Delete this row"
                                class="text-destructive hover:text-destructive hover:bg-destructive/10"
                                @click="emit('delete', item)">
                                <Icon name="lucide:trash" class="w-4 h-4" />
                            </Button>
                        </div>
                    </TableCell>
                </TableRow>
            </TableBody>
        </Table>
    </Card>
</template>
