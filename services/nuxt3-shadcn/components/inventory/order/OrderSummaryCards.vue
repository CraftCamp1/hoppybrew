<script setup lang="ts">
/**
 * The four cards under the order's heading: total with VAT, items, tracking,
 * expected delivery. Extracted from pages/inventory/orders/[ref].vue (#66).
 */
import { formatOrderCurrency as formatCurrency, formatOrderDate as formatDate } from '~/composables/orderDetail'
import { orderPageVatLabel, originalsText, type OrderCostTotals } from '~/composables/orderTotals'

defineProps<{
    /** Each row at its own VAT rate and currency (#688). */
    totals: OrderCostTotals
    itemCount: number
    tracking?: string
    expectedDelivery?: string
}>()
</script>

<template>
    <div class="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <Card class="max-sm:col-span-2">
            <CardContent class="pt-4">
                <div class="text-xs text-muted-foreground">Total incl. VAT</div>
                <div class="text-xl font-bold mt-1">{{ formatCurrency(totals.gross) }}</div>
                <div v-if="originalsText(totals)" class="text-xs text-muted-foreground mt-0.5">{{ originalsText(totals) }}</div>
                <div class="text-xs text-muted-foreground mt-0.5">excl. {{ formatCurrency(totals.exVat) }} · {{ orderPageVatLabel(totals.rates) }} {{ formatCurrency(totals.vat) }}</div>
            </CardContent>
        </Card>
        <Card>
            <CardContent class="pt-4">
                <div class="text-xs text-muted-foreground">Items</div>
                <div class="text-xl font-bold mt-1">{{ itemCount }}</div>
            </CardContent>
        </Card>
        <Card>
            <CardContent class="pt-4">
                <div class="text-xs text-muted-foreground">Tracking</div>
                <div class="text-sm font-medium mt-1 truncate">{{ tracking || '–' }}</div>
            </CardContent>
        </Card>
        <Card>
            <CardContent class="pt-4">
                <div class="text-xs text-muted-foreground">Expected Delivery</div>
                <div class="text-sm font-medium mt-1">{{ formatDate(expectedDelivery) }}</div>
            </CardContent>
        </Card>
    </div>
</template>
