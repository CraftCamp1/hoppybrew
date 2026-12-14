<script setup lang="ts">
/**
 * The shopping list's three stat cards: what is wanted, what is ordered or
 * on its way, and the total, each with and without VAT. Wanted and Ordered /
 * Shipped filter the list to their items (#581). Extracted from
 * pages/inventory/shopping-list/index.vue (#66); built on the shared list
 * page's money tile (#122), so the two that filter are buttons and show
 * when their filter is on.
 */
import ListTotalCard from '@/components/list/ListTotalCard.vue'
import {
    formatShoppingListCurrency as formatCurrency,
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
            :lines="[
                `excl. VAT: ${formatCurrency(stats.wantedExVat)}`,
                `VAT 20%: ${formatCurrency(stats.wantedIncVat - stats.wantedExVat)}`,
            ]"
            interactive
            :active="active === 'wanted'"
            @select="emit('filter', 'wanted')" />

        <ListTotalCard
            label="Ordered / Shipped"
            icon="lucide:clock"
            icon-class="text-yellow-500"
            :count="stats.ordered + stats.shipped"
            :total="formatCurrency(stats.orderedIncVat)"
            :lines="[
                `excl. VAT: ${formatCurrency(stats.orderedExVat)}`,
                `VAT 20%: ${formatCurrency(stats.orderedIncVat - stats.orderedExVat)}`,
            ]"
            interactive
            :active="active === 'in_progress'"
            @select="emit('filter', 'in_progress')" />

        <ListTotalCard
            label="Total"
            icon="lucide:dollar-sign"
            icon-class="text-green-500"
            :count="stats.total"
            :total="formatCurrency(stats.totalIncVat)"
            :lines="[
                `excl. VAT: ${formatCurrency(stats.totalEstimated)}`,
                `VAT 20%: ${formatCurrency(stats.vatAmount)}`,
            ]" />
    </div>
</template>
