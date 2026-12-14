<script setup lang="ts">
/**
 * One item in the shopping-list table: tick box, picture and name (both open
 * the product), category, quantity, priority, status (unless grouped by
 * status), price, supplier, and the next workflow step plus delete. The rest
 * of the row opens the item. A viewer gets no tick box and no buttons: the
 * API refuses all of them (#581). Extracted from
 * pages/inventory/shopping-list/index.vue (#66).
 */
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { TableCell, TableRow } from '@/components/ui/table'
import type { WantedItem } from '~/composables/useInventoryLedger'
import {
    SHOPPING_LIST_PRIORITY as priorityConfig,
    SHOPPING_LIST_STATUS as statusConfig,
    formatShoppingListCurrency as formatCurrency,
    wantedItemName as getItemName,
    wantedRowDeletable,
    type ShoppingListGroupBy,
} from '@/composables/shoppingList'

withDefaults(
    defineProps<{
        item: WantedItem
        groupBy: ShoppingListGroupBy
        selected: boolean
        image: string | null
        lineCost: { total: number; display: string } | null
        readOnly?: boolean
    }>(),
    { readOnly: false }
)

const emit = defineEmits<{
    open: []
    openProduct: []
    toggle: [event: Event]
    order: []
    ship: []
    receive: []
    delete: []
}>()
</script>

<template>
    <TableRow
        class="hover:bg-muted/50 cursor-pointer"
        :class="{ 'bg-primary/5': selected }"
        @click="emit('open')">
        <TableCell class="pl-3" @click.stop>
            <Checkbox
                v-if="!readOnly"
                :checked="selected"
                aria-label="Select item"
                @click="(e: Event) => emit('toggle', e)" />
        </TableCell>
        <TableCell>
            <div class="flex items-center gap-2">
                <!-- Image/icon: click goes to product page, row click goes to item detail -->
                <div @click.stop="item.product_id && emit('openProduct')">
                    <div
                        v-if="image" class="w-12 h-12 rounded-lg overflow-hidden border bg-white flex-shrink-0"
                        :class="{ 'cursor-pointer hover:ring-2 hover:ring-primary': item.product_id }">
                        <img
                            :src="image || ''" :alt="getItemName(item)"
                            class="w-full h-full object-contain" loading="lazy" decoding="async" />
                    </div>
                    <div v-else class="w-12 h-12 rounded-lg border bg-muted flex items-center justify-center flex-shrink-0 max-sm:hidden">
                        <Icon name="lucide:package" class="h-5 w-5 text-muted-foreground" />
                    </div>
                </div>
                <!-- Name: click goes to product page -->
                <div>
                    <span
                        class="font-medium"
                        :class="{ 'hover:text-primary hover:underline cursor-pointer': item.product_id }"
                        @click.stop="item.product_id && emit('openProduct')">
                        {{ getItemName(item) }}
                    </span>
                </div>
            </div>
            <p v-if="item.reason" class="text-xs text-muted-foreground mt-1 sm:ml-14">
                {{ item.reason }}
            </p>
        </TableCell>
        <TableCell>
            <Badge variant="outline">{{ item.category || 'Other' }}</Badge>
        </TableCell>
        <TableCell class="text-right">
            {{ item.quantity }} {{ item.unit || '' }}
        </TableCell>
        <TableCell>
            <Badge :class="priorityConfig[item.priority]?.badge">
                {{ priorityConfig[item.priority]?.label }}
            </Badge>
        </TableCell>
        <TableCell v-if="groupBy !== 'status'">
            <Badge :class="[statusConfig[item.status]?.color, 'text-white']">
                {{ statusConfig[item.status]?.label }}
            </Badge>
        </TableCell>
        <TableCell class="text-right">
            <template v-if="item.order_cost">
                <div class="font-medium">{{ formatCurrency(item.order_cost) }}</div>
                <div class="text-xs text-muted-foreground">actual</div>
            </template>
            <template v-else-if="lineCost">
                <div class="font-medium">{{ formatCurrency(lineCost.total) }}</div>
                <div class="text-xs text-muted-foreground">{{ lineCost.display }}</div>
            </template>
            <template v-else-if="item.estimated_cost">
                <div class="font-medium">{{ formatCurrency(item.estimated_cost) }}</div>
                <div class="text-xs text-muted-foreground">estimate</div>
            </template>
            <template v-else>–</template>
        </TableCell>
        <TableCell @click.stop>
            <!-- The supplier pages are a writer's (#581): a viewer gets the name -->
            <span v-if="readOnly">{{ item.supplier_name || '–' }}</span>
            <NuxtLink
                v-else-if="item.ordered_from_supplier_id"
                :to="`/suppliers/${item.ordered_from_supplier_id}`"
                class="hover:text-primary hover:underline">
                {{ item.supplier_name || '–' }}
            </NuxtLink>
            <span v-else>–</span>
        </TableCell>
        <TableCell class="text-right" @click.stop>
            <div v-if="!readOnly" class="flex justify-end gap-1">
                <!-- Workflow actions -->
                <Button
                    v-if="item.status === 'wanted'" variant="ghost" size="sm"
                    title="Mark as Ordered" @click="emit('order')">
                    <Icon name="lucide:arrow-right" class="h-4 w-4" />
                </Button>
                <Button
                    v-else-if="item.status === 'ordered'" variant="ghost" size="sm"
                    title="Mark as Shipped" @click="emit('ship')">
                    <Icon name="lucide:truck" class="h-4 w-4" />
                </Button>
                <Button
                    v-else-if="item.status === 'shipped'" variant="ghost" size="sm"
                    title="Receive Order" @click="emit('receive')">
                    <Icon name="lucide:circle-check" class="h-4 w-4" />
                </Button>
                <!-- Delete: not a row received into stock, the record of its purchase (#613, #715.3) -->
                <Button
                    v-if="wantedRowDeletable(item)"
                    variant="ghost" size="sm"
                    class="text-destructive hover:text-destructive hover:bg-destructive/10"
                    @click="emit('delete')">
                    <Icon name="lucide:trash" class="h-4 w-4" />
                </Button>
            </div>
        </TableCell>
    </TableRow>
</template>
