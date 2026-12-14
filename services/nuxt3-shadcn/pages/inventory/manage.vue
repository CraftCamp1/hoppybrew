<script setup lang="ts">
/**
 * Inventory Management Page
 *
 * Ledger-based inventory management with:
 * - Inventory items with computed balances
 * - Transaction history
 * - Dashboard with low inventory alerts
 * - Cost analytics
 *
 * Split up for #66: the page wires the pieces together. The lists and the
 * filters are `useInventoryManage`, the per-item actions and their dialogs
 * `useInventoryItemActions`, the Add Inventory Item dialog
 * `useInventoryAddItem`; the plain helpers are in `inventoryManage.ts` and the
 * cards, tables and dialogs in components/inventory/manage/.
 */
import { useSupplierProducts } from '@/composables/useSupplierProducts'
import { useInventoryManage } from '@/composables/useInventoryManage'
import { useInventoryItemActions, type InventoryToast } from '@/composables/useInventoryItemActions'
import { useInventoryAddItem } from '@/composables/useInventoryAddItem'
import ListPage from '@/components/list/ListPage.vue'
import { Button } from '@/components/ui/button'
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
} from '@/components/ui/dialog'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import InventoryManageHeader from '@/components/inventory/manage/InventoryManageHeader.vue'
import InventoryDashboardStats from '@/components/inventory/manage/InventoryDashboardStats.vue'
import InventoryDashboardLists from '@/components/inventory/manage/InventoryDashboardLists.vue'
import InventoryItemsFilters from '@/components/inventory/manage/InventoryItemsFilters.vue'
import InventoryItemsTable from '@/components/inventory/manage/InventoryItemsTable.vue'
import InventoryTransactionsCard from '@/components/inventory/manage/InventoryTransactionsCard.vue'
import InventoryItemHistoryTable from '@/components/inventory/manage/InventoryItemHistoryTable.vue'
import InventoryAddItemDialog from '@/components/inventory/manage/InventoryAddItemDialog.vue'
import InventoryProductPicker from '@/components/inventory/manage/InventoryProductPicker.vue'
import InventoryCustomItemForm from '@/components/inventory/manage/InventoryCustomItemForm.vue'
import InventoryPurchaseDialog from '@/components/inventory/manage/InventoryPurchaseDialog.vue'
import InventoryUsageDialog from '@/components/inventory/manage/InventoryUsageDialog.vue'
import InventoryAdjustDialog from '@/components/inventory/manage/InventoryAdjustDialog.vue'

definePageMeta({
    layout: 'default',
})

const router = useRouter()
const route = useRoute()
const toast = useNuxtApp().$toast as InventoryToast | undefined
const inventoryLedger = useInventoryLedger()
const { searchSupplierProducts } = useSupplierProducts()
const { suppliers, fetchSuppliers } = useSupplierScraper()

const {
    loading,
    error,
    dashboard,
    transactions,
    transactionsError,
    viewMode,
    searchQuery,
    categoryFilter,
    lowStockOnly,
    applyRouteFilters,
    loadAll,
    loadDashboard,
    loadItems,
    loadTransactions,
    searchItems,
    filteredItems,
} = useInventoryManage(inventoryLedger, fetchSuppliers)

const {
    selectedItem,
    showPurchaseDialog,
    showUsageDialog,
    showAdjustDialog,
    showTransactionsDialog,
    itemTransactions,
    purchaseForm,
    usageForm,
    adjustForm,
    openPurchaseDialogForItem,
    openPurchaseDialog,
    handleRecordPurchase,
    openUsageDialog,
    handleRecordUsage,
    openAdjustDialog,
    handleAdjust,
    openTransactionsDialog,
    handleDeleteItem,
} = useInventoryItemActions({
    inventoryLedger,
    suppliers,
    toast,
    loadItems,
    loadDashboard,
})

// Load data
onMounted(async () => {
    applyRouteFilters(route.query)
    await loadAll()
})

watch(
    () => route.query,
    () => {
        applyRouteFilters(route.query)
        void loadItems()
    }
)

const {
    showAddItemDialog,
    addItemMode,
    productSearchQuery,
    productSupplierFilter,
    productSearchResults,
    productSearchLoading,
    productSearchError,
    selectedProduct,
    creatingFromProduct,
    newItemForm,
    selectProduct,
    handleCreateItem,
    handleCreateFromProduct,
} = useInventoryAddItem({
    inventoryLedger,
    searchSupplierProducts,
    fetchSuppliers,
    toast,
    loadItems,
    loadDashboard,
    openPurchaseDialogForItem,
})

// Navigate
const goToShoppingList = () => router.push('/inventory/shopping-list')
</script>

<template>
    <ListPage :loading="loading" loading-label="Loading inventory…" :error="error">
        <!-- Header -->
        <template #header>
            <InventoryManageHeader
                @count-stock="router.push('/inventory/count')"
                @shopping-list="goToShoppingList"
                @add-item="showAddItemDialog = true"
            />
        </template>

        <!-- View Tabs -->
        <Tabs v-model="viewMode" class="w-full">
            <TabsList class="grid w-full grid-cols-3 max-w-md">
                <TabsTrigger value="dashboard">
                    <Icon name="lucide:chart-column" class="w-4 h-4 mr-2" />
                    Dashboard
                </TabsTrigger>
                <TabsTrigger value="items">
                    <Icon name="lucide:package" class="w-4 h-4 mr-2" />
                    Items
                </TabsTrigger>
                <TabsTrigger value="transactions">
                    <Icon name="lucide:rotate-ccw-clock" class="w-4 h-4 mr-2" />
                    History
                </TabsTrigger>
            </TabsList>

            <!-- Dashboard Tab -->
            <TabsContent value="dashboard" class="space-y-6 mt-6">
                <InventoryDashboardStats :dashboard="dashboard" />
                <InventoryDashboardLists :dashboard="dashboard" @purchase="openPurchaseDialog" />
            </TabsContent>

            <!-- Items Tab -->
            <TabsContent value="items" class="space-y-6 mt-6">
                <InventoryItemsFilters
                    v-model:search="searchQuery"
                    v-model:category="categoryFilter"
                    v-model:low-stock-only="lowStockOnly"
                    @change="loadItems"
                    @search="searchItems"
                />
                <InventoryItemsTable
                    :items="filteredItems"
                    @add-item="showAddItemDialog = true"
                    @purchase="openPurchaseDialog"
                    @use="openUsageDialog"
                    @adjust="openAdjustDialog"
                    @history="openTransactionsDialog"
                    @delete="handleDeleteItem"
                />
            </TabsContent>

            <!-- Transactions Tab -->
            <TabsContent value="transactions" class="space-y-6 mt-6">
                <InventoryTransactionsCard
                    :transactions="transactions"
                    :error="transactionsError"
                    @refresh="loadTransactions"
                />
            </TabsContent>
        </Tabs>

        <template #dialogs>
            <!-- Add Item Dialog -->
            <InventoryAddItemDialog
                v-model:open="showAddItemDialog"
                v-model:mode="addItemMode"
                :can-create-custom="!!newItemForm.name"
                :has-product="!!selectedProduct"
                :creating-from-product="creatingFromProduct"
                @create-custom="handleCreateItem"
                @create-from-product="handleCreateFromProduct"
            >
                <template #product>
                    <InventoryProductPicker
                        v-model:query="productSearchQuery"
                        v-model:supplier="productSupplierFilter"
                        :suppliers="suppliers"
                        :results="productSearchResults"
                        :loading="productSearchLoading"
                        :error="productSearchError"
                        :selected="selectedProduct"
                        @select="selectProduct"
                    />
                </template>
                <template #custom>
                    <InventoryCustomItemForm v-model:form="newItemForm" />
                </template>
            </InventoryAddItemDialog>

            <!-- Purchase Dialog -->
            <InventoryPurchaseDialog
                v-model:open="showPurchaseDialog"
                v-model:form="purchaseForm"
                :item="selectedItem"
                :suppliers="suppliers"
                @save="handleRecordPurchase"
            />

            <!-- Usage Dialog -->
            <InventoryUsageDialog
                v-model:open="showUsageDialog"
                v-model:form="usageForm"
                :item="selectedItem"
                @save="handleRecordUsage"
            />

            <!-- Adjust Dialog -->
            <InventoryAdjustDialog
                v-model:open="showAdjustDialog"
                v-model:form="adjustForm"
                :item="selectedItem"
                @save="handleAdjust"
            />

            <!-- Item Transactions Dialog -->
            <!-- `sm:max-w-…`, not a bare `max-w-2xl`: the shared dialog's own
                 `max-w-lg` comes later in the stylesheet, so the bare class had no
                 effect and this five-column table scrolled sideways inside 512px.
                 See test/components/DialogDesktopWidth.spec.ts. -->
            <Dialog v-model:open="showTransactionsDialog">
                <DialogContent class="sm:max-w-[min(42rem,calc(100vw-2rem))]">
                    <DialogHeader>
                        <DialogTitle>Transaction History</DialogTitle>
                        <DialogDescription>
                            {{ selectedItem?.name }}
                        </DialogDescription>
                    </DialogHeader>
                    <InventoryItemHistoryTable :transactions="itemTransactions" />
                    <DialogFooter>
                        <Button variant="outline" @click="showTransactionsDialog = false">Close</Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>
        </template>
    </ListPage>
</template>
