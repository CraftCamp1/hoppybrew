<script setup lang="ts">
/**
 * The header row over the items of one order in the shopping-list table:
 * the reference, the supplier, how many items and the total with VAT. The
 * chevron folds the order's items away; the rest of the row opens the order.
 * Extracted from pages/inventory/shopping-list/index.vue (#66).
 */
import { plural } from '~/lib/plural'
import { TableCell, TableRow } from '@/components/ui/table'
import { Badge } from '@/components/ui/badge'
import { formatShoppingListCurrency as formatCurrency, orderTotalIncVat } from '@/composables/shoppingList'

defineProps<{
    orderRef: string
    info: { total: number; gross?: number; count: number; supplier_name?: string }
    collapsed: boolean
}>()

const emit = defineEmits<{ open: []; toggle: [event: Event] }>()
</script>

<template>
    <TableRow class="bg-muted/50 hover:bg-primary/5 cursor-pointer select-none" @click="emit('open')">
        <TableCell class="pl-3" @click.stop>
            <button
                type="button"
                class="relative flex items-center justify-center w-5 h-5 rounded hover:bg-muted pointer-coarse:after:absolute pointer-coarse:after:-inset-2.5"
                :title="collapsed ? 'Expand' : 'Collapse'"
                :aria-label="`${collapsed ? 'Show' : 'Hide'} the items of order ${orderRef}`"
                :aria-expanded="!collapsed"
                @click="emit('toggle', $event)">
                <Icon v-if="!collapsed" name="lucide:chevron-down" class="w-3.5 h-3.5 text-muted-foreground" />
                <Icon v-else name="lucide:chevron-right" class="w-3.5 h-3.5 text-muted-foreground" />
            </button>
        </TableCell>
        <TableCell colspan="99" class="py-2.5 pr-4">
            <div class="flex items-center gap-3">
                <Icon name="lucide:hash" class="w-3.5 h-3.5 text-muted-foreground flex-shrink-0" />
                <span class="font-semibold text-sm">Order #{{ orderRef }}</span>
                <span
                    v-if="info.supplier_name"
                    class="text-xs text-muted-foreground">
                    {{ info.supplier_name }}
                </span>
                <Badge variant="secondary" class="text-xs ml-1">
                    {{ plural(info.count, 'item') }}
                </Badge>
                <!-- No cost on the order (a bulk order sends none): no "– incl. VAT" (#581) -->
                <span v-if="orderTotalIncVat(info) != null" class="ml-auto text-sm font-medium">
                    {{ formatCurrency(orderTotalIncVat(info)) }}
                    <span v-if="orderTotalIncVat(info) !== info.total" class="text-xs font-normal text-muted-foreground ml-1">incl. VAT</span>
                </span>
                <span v-else class="ml-auto" />
                <Icon name="lucide:chevron-right" class="w-4 h-4 text-muted-foreground flex-shrink-0" />
            </div>
        </TableCell>
    </TableRow>
</template>
