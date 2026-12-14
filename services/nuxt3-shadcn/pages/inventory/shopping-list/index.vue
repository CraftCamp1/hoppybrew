<script setup lang="ts">
/**
 * Shopping List Page
 *
 * Manage wanted items with full order workflow:
 * - wanted → ordered → shipped → received
 * - Price comparison across suppliers
 * - Grouped by category or supplier
 * - Priority management
 *
 * Split up for #66: the page wires the pieces together. The list, its
 * filters and totals are `useShoppingList`, the bulk selection
 * `useShoppingListSelection`, the dialogs and what they send
 * `useShoppingListActions`; the plain rules are in `shoppingList.ts` and the
 * cards, table and dialogs in components/inventory/shopping-list/. Laid out
 * by the shared list-page scaffold (#122), which shows the loading, error,
 * empty and no-match states.
 */
import type { WantedItem } from '~/composables/useInventoryLedger'
import { useShoppingList } from '@/composables/useShoppingList'
import { useShoppingListSelection } from '@/composables/useShoppingListSelection'
import { useShoppingListActions, type ShoppingListToast } from '@/composables/useShoppingListActions'
import { wantedItemName } from '@/composables/shoppingList'
import { orderPath } from '@/composables/orderList'
import { plural } from '~/lib/plural'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import ListPage from '@/components/list/ListPage.vue'
import ShoppingListHeader from '@/components/inventory/shopping-list/ShoppingListHeader.vue'
import ShoppingListStats from '@/components/inventory/shopping-list/ShoppingListStats.vue'
import ShoppingListFilters from '@/components/inventory/shopping-list/ShoppingListFilters.vue'
import ShoppingListGroupTable from '@/components/inventory/shopping-list/ShoppingListGroupTable.vue'
import ShoppingListCardGrid from '@/components/inventory/shopping-list/ShoppingListCardGrid.vue'
import ShoppingListBulkBar from '@/components/inventory/shopping-list/ShoppingListBulkBar.vue'
import ShoppingListAddDialog from '@/components/inventory/shopping-list/ShoppingListAddDialog.vue'
import ShoppingListOrderDialog from '@/components/inventory/shopping-list/ShoppingListOrderDialog.vue'
import ShoppingListShipDialog from '@/components/inventory/shopping-list/ShoppingListShipDialog.vue'
import ShoppingListReceiveDialog from '@/components/inventory/shopping-list/ShoppingListReceiveDialog.vue'
import ShoppingListBulkOrderDialog from '@/components/inventory/shopping-list/ShoppingListBulkOrderDialog.vue'

definePageMeta({
    layout: 'default',
})

const router = useRouter()
const toast = useNuxtApp().$toast as ShoppingListToast | undefined
const inventoryLedger = useInventoryLedger()
const { suppliers, fetchSuppliers } = useSupplierScraper()
const { buildUrl } = useApiConfig()
const { user, load: loadUser } = useCurrentUser()

// A viewer reads the list and the API refuses every change (#581): no write
// buttons, and a note saying so, as on the stock count. The suppliers list is
// a writer's too; it only feeds the order dialogs, so a viewer does not ask.
const readOnly = computed(() => user.value?.role === 'viewer')

const {
    loading,
    error,
    items,
    searchQuery,
    statusFilter,
    priorityFilter,
    groupBy,
    loadItems,
    loadAll,
    filterByStatus,
    hasActiveFilters,
    clearFilters,
    filteredItems,
    groupedItems,
    stats,
    getItemImage,
    getItemLineCost,
    isOrderCollapsed,
    toggleOrderCollapse,
} = useShoppingList({
    inventoryLedger,
    fetchSuppliers: () => (readOnly.value ? Promise.resolve([]) : fetchSuppliers()),
    buildUrl,
})

// Table ⇄ cards view (mirrors the recipes page pattern). Grouping is a
// table-mode feature; card mode shows a flat grid of item cards.
const viewMode = useViewMode<'table' | 'cards'>('shopping-list', 'table', ['table', 'cards'])

const {
    selectedItemIds,
    isSelected,
    toggleItem,
    isGroupAllSelected,
    isGroupIndeterminate,
    toggleGroup,
    clearSelection,
    deselect,
    selectedItems,
    selectedWantedItems,
} = useShoppingListSelection(items)

const {
    showAddDialog,
    showOrderDialog,
    showShipDialog,
    showReceiveDialog,
    showBulkOrderDialog,
    selectedItem,
    newItem,
    orderForm,
    shipForm,
    receiveForm,
    bulkOrderForm,
    bulkOrderFailures,
    handleAddItem,
    openOrderDialog,
    handleMarkOrdered,
    openShipDialog,
    handleMarkShipped,
    openReceiveDialog,
    handleReceiveOrder,
    handleDelete,
    openBulkOrderDialog,
    handleBulkOrder,
} = useShoppingListActions({
    inventoryLedger,
    toast,
    loadItems,
    selectedWantedItems,
    clearSelection,
    deselect,
    confirm: (message) => confirm(message),
    // The row's own linked product (#722.1), for Receive's pack size.
    productFor: (item) => item.linked_product ?? undefined,
})

const selectedItemName = computed(() => (selectedItem.value ? wantedItemName(selectedItem.value) : ''))

onMounted(async () => {
    // Who is signed in first (cached after the sidebar's call), so a viewer
    // does not ask for the suppliers.
    await loadUser()
    await loadAll()
})

const go = (path: string) => router.push(path)
const viewItem = (item: WantedItem) => go(`/inventory/shopping-list/${item.id}`)
// The order is its supplier and its reference (#701, #715.4).
const openOrder = (orderRef: string, supplierId: number | null) => go(orderPath(orderRef, supplierId))
const openProduct = (productId: number) => go(`/products/${productId}`)
</script>

<template>
    <ListPage
        :loading="loading"
        loading-label="Loading the shopping list…"
        :error="error"
        :empty="filteredItems.length === 0 && !hasActiveFilters"
        :no-matches="filteredItems.length === 0"
        empty-icon="lucide:shopping-cart"
        empty-title="No items in shopping list"
        :empty-description="readOnly ? 'Nothing is wanted or on order right now' : 'Add items you need to purchase'"
        no-matches-title="No items match your search or filters"
        no-matches-description="Change the search or the filters, or clear them to see the whole list"
        @clear-filters="clearFilters">
        <template #header>
            <ShoppingListHeader :read-only="readOnly" :count="plural(filteredItems.length, 'item')" @go="go" @add="showAddDialog = true" />
        </template>

        <template #notices>
            <Alert v-if="readOnly" data-testid="shopping-list-read-only">
                <Icon name="lucide:triangle-alert" class="h-4 w-4" />
                <AlertTitle>Read-only account</AlertTitle>
                <AlertDescription>
                    You can look at the shopping list, but a viewer cannot add, order, receive or remove items.
                </AlertDescription>
            </Alert>
        </template>

        <template #stats>
            <ShoppingListStats :stats="stats" :active="statusFilter" @filter="filterByStatus" />
        </template>

        <template #toolbar>
            <ShoppingListFilters
                v-model:search="searchQuery"
                v-model:status="statusFilter"
                v-model:priority="priorityFilter"
                v-model:group-by="groupBy"
                v-model:view-mode="viewMode"
                @reload="loadItems" />
        </template>

        <template v-if="!readOnly" #empty-action>
            <Button @click="showAddDialog = true">
                <Icon name="lucide:plus" class="w-4 h-4 mr-2" />
                Add First Item
            </Button>
        </template>

        <!-- Grouped table view -->
        <div v-if="viewMode === 'table'" class="space-y-6">
            <ShoppingListGroupTable
                v-for="(groupItems, groupName) in groupedItems" :key="groupName"
                :group-name="String(groupName)"
                :group-items="groupItems"
                :group-by="groupBy"
                :all-selected="isGroupAllSelected(groupItems)"
                :indeterminate="isGroupIndeterminate(groupItems)"
                :is-selected="isSelected"
                :is-order-collapsed="isOrderCollapsed"
                :get-item-image="getItemImage"
                :get-item-line-cost="getItemLineCost"
                :read-only="readOnly"
                @toggle-group="(e) => toggleGroup(groupItems, e)"
                @toggle-item="toggleItem"
                @toggle-order="toggleOrderCollapse"
                @open-order="openOrder"
                @open="viewItem"
                @open-product="openProduct"
                @order="openOrderDialog"
                @ship="openShipDialog"
                @receive="openReceiveDialog"
                @delete="handleDelete" />
        </div>

        <!-- Card view: flat grid of item cards (grouping is a table-mode feature) -->
        <ShoppingListCardGrid
            v-else
            :items="filteredItems"
            :is-selected="isSelected"
            :get-item-image="getItemImage"
            :get-item-line-cost="getItemLineCost"
            :read-only="readOnly"
            @toggle-item="toggleItem"
            @open="viewItem"
            @order="openOrderDialog"
            @ship="openShipDialog"
            @receive="openReceiveDialog"
            @delete="handleDelete" />

        <template #dialogs>
            <!-- Floating bulk action bar -->
            <ShoppingListBulkBar
                v-if="!readOnly"
                :count="selectedItemIds.length"
                :wanted-count="selectedWantedItems.length"
                @order="openBulkOrderDialog"
                @clear="clearSelection" />

            <ShoppingListAddDialog v-model:open="showAddDialog" v-model:form="newItem" @save="handleAddItem" />
            <ShoppingListOrderDialog
                v-model:open="showOrderDialog" v-model:form="orderForm"
                :item-name="selectedItemName" :suppliers="suppliers" @save="handleMarkOrdered" />
            <ShoppingListShipDialog
                v-model:open="showShipDialog" v-model:form="shipForm"
                :item-name="selectedItemName" @save="handleMarkShipped" />
            <ShoppingListReceiveDialog
                v-model:open="showReceiveDialog" v-model:form="receiveForm"
                :item="selectedItem" @save="handleReceiveOrder" />
            <ShoppingListBulkOrderDialog
                v-model:open="showBulkOrderDialog" v-model:form="bulkOrderForm"
                :selected-count="selectedItems.length" :wanted-items="selectedWantedItems"
                :suppliers="suppliers" :get-item-image="getItemImage" :failures="bulkOrderFailures"
                @save="handleBulkOrder" />
        </template>
    </ListPage>
</template>
