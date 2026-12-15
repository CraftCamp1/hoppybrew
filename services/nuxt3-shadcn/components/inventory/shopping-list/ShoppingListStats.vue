<script setup lang="ts">
/**
 * The shopping list's three stat cards: what is wanted, what is ordered or
 * on its way, and the total, each with and without VAT. Wanted and Ordered /
 * Shipped filter the list to their items (#581). Extracted from
 * pages/inventory/shopping-list/index.vue (#66); built on the shared list
 * page's money tile (#122), so the two that filter are buttons and show
 * when their filter is on.
 *
 * The VAT line names the rates the items are at (2.1.1): the install's VAT
 * rate for what is still wanted (Settings), each order's own rate for what is
 * ordered. With no rate at all a card shows its total and no VAT line; it
 * used to say "VAT 20%" whatever the install's rate was.
 */
import ListTotalCard from '@/components/list/ListTotalCard.vue'
import {
    formatShoppingListCurrency as formatCurrency,
    shoppingListVatLines,
    type ShoppingListStats,
    type ShoppingListStatusFilter,
} from '@/composables/shoppingList'

withDefaults(defineProps<{ stats: ShoppingListStats; active?: ShoppingListStatusFilter }>(), { active: 'all' })
const emit = defineEmits<{ filter: [status: 'wanted' | 'in_progress'] }>()
</script>

<template>
    <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <ListTotalCard
            label="Wanted"
            icon="lucide:shopping-cart"
            icon-class="text-blue-500"
            :count="stats.wanted"
            :total="formatCurrency(stats.wantedIncVat)"
            :lines="shoppingListVatLines(stats.wantedExVat, stats.wantedIncVat, stats.wantedVatLabel, formatCurrency)"
            interactive
            :active="active === 'wanted'"
            @select="emit('filter', 'wanted')" />

        <ListTotalCard
            label="Ordered / Shipped"
            icon="lucide:clock"
            icon-class="text-yellow-500"
            :count="stats.ordered + stats.shipped"
            :total="formatCurrency(stats.orderedIncVat)"
            :lines="shoppingListVatLines(stats.orderedExVat, stats.orderedIncVat, stats.orderedVatLabel, formatCurrency)"
            interactive
            :active="active === 'in_progress'"
            @select="emit('filter', 'in_progress')" />

        <ListTotalCard
            label="Total"
            icon="lucide:dollar-sign"
            icon-class="text-green-500"
            :count="stats.total"
            :total="formatCurrency(stats.totalIncVat)"
            :lines="shoppingListVatLines(stats.totalEstimated, stats.totalIncVat, stats.totalVatLabel, formatCurrency)" />
    </div>
</template>
