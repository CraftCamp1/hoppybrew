<script setup lang="ts">
/**
 * Product View Page
 *
 * View a supplier product's details and price history
 *
 * Split into components (components/products/detail/) and composables (#66):
 * `useProductDetail` holds the product, its price history, listings at other
 * suppliers, linked inventory, the Add to Shopping List dialog and the
 * actions, with `useProductAliases` for the alias editor; the pure helpers
 * are in `productDetail.ts`.
 *
 * Under the details, side by side from `md`: what goes with the product
 * (#712, `useProductGoesWith`) and the same product at other shops.
 */
import ProductAddToListDialog from '@/components/products/detail/ProductAddToListDialog.vue'
import ProductComparisonsCard from '@/components/products/detail/ProductComparisonsCard.vue'
import ProductDetailHeader from '@/components/products/detail/ProductDetailHeader.vue'
import ProductGoesWithCard from '@/components/products/detail/ProductGoesWithCard.vue'
import ProductInfoCard from '@/components/products/detail/ProductInfoCard.vue'
import ProductInventoryCard from '@/components/products/detail/ProductInventoryCard.vue'
import ProductPriceHistoryCard from '@/components/products/detail/ProductPriceHistoryCard.vue'
import ProductSummaryCard from '@/components/products/detail/ProductSummaryCard.vue'
import ProductSupplierCard from '@/components/products/detail/ProductSupplierCard.vue'
import ProductTimestampsCard from '@/components/products/detail/ProductTimestampsCard.vue'
import { useProductDetail } from '@/composables/useProductDetail'
import { useProductGoesWith } from '@/composables/useProductGoesWith'

definePageMeta({
    layout: 'default',
})

const route = useRoute()
const productId = parseInt(route.params.id as string)

const {
    loading,
    error,
    product,
    supplier,
    priceHistory,
    priceChange,
    linkedStockItems,
    inventoryLoading,
    inventoryError,
    inventorySummary,
    comparisonLoading,
    comparisonError,
    similarProducts,
    getSupplierName,
    editableAliases,
    newAlias,
    savingAliases,
    addAliasFromInput,
    removeAlias,
    showAddDialog,
    addingToList,
    shoppingListQuantity,
    shoppingListPriority,
    shoppingListReason,
    openAddToListDialog,
    handleAddToShoppingList,
    canAct,
    deleting,
    detailsNeedRefresh,
    refreshingDetails,
    refreshDetails,
    handleEdit,
    handleDelete,
    handleBack,
} = useProductDetail(productId)

// What goes with it (#712): a suggestion, loaded beside the product.
const { items: goesWith, loading: goesWithLoading, error: goesWithError, load: loadGoesWith } = useProductGoesWith()
onMounted(() => {
    if (Number.isFinite(productId)) loadGoesWith(productId)
})
</script>

<template>
    <div class="w-full py-6 max-w-4xl">
        <!-- Header -->
        <ProductDetailHeader
            :ready="canAct && !deleting" :refreshing="refreshingDetails" @back="handleBack"
            @add-to-list="openAddToListDialog" @refresh-details="refreshDetails" @edit="handleEdit"
            @delete="handleDelete" />

        <!-- Loading state -->
        <div v-if="loading" class="flex items-center justify-center py-12">
            <Icon name="lucide:loader-2" class="w-8 h-8 animate-spin text-muted-foreground" />
        </div>

        <!-- Error state -->
        <Alert v-else-if="error" variant="destructive" class="mb-6">
            <Icon name="lucide:alert-circle" class="w-4 h-4" />
            <AlertTitle>Error</AlertTitle>
            <AlertDescription>{{ error }}</AlertDescription>
        </Alert>

        <!-- Content -->
        <div v-else-if="product" class="space-y-6">
            <!-- Details are refreshed on request only, never on a view (#681) -->
            <p
                v-if="detailsNeedRefresh" data-testid="details-missing"
                class="flex items-start gap-2 rounded-md border border-dashed px-3 py-2 text-sm text-muted-foreground">
                <Icon name="lucide:info" class="w-4 h-4 mt-0.5 shrink-0" />
                <span>
                    Some details are missing or untranslated. Refresh details reads them from the
                    supplier's page.
                </span>
            </p>
            <!-- Main Info Card -->
            <ProductSummaryCard :product="product" :price-change="priceChange" />

            <!-- Inventory Summary -->
            <ProductInventoryCard
                :items="linkedStockItems" :loading="inventoryLoading" :error="inventoryError"
                :summary="inventorySummary" />

            <!-- Details Grid -->
            <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
                <!-- Product Info -->
                <ProductInfoCard
                    v-model:new-alias="newAlias" :product="product" :aliases="editableAliases"
                    :saving-aliases="savingAliases" @add-alias="addAliasFromInput" @remove-alias="removeAlias" />

                <!-- Supplier Info -->
                <ProductSupplierCard :product="product" :supplier="supplier" />
            </div>

            <!-- Goes with (#712), and the same product at other shops -->
            <div
                class="grid grid-cols-1 gap-6 items-start"
                :class="{ 'md:grid-cols-2': goesWith.length || goesWithLoading || goesWithError }">
                <ProductGoesWithCard
                    :items="goesWith" :loading="goesWithLoading" :error="goesWithError"
                    :supplier-name="getSupplierName" />
                <ProductComparisonsCard
                    :loading="comparisonLoading" :error="comparisonError" :matches="similarProducts"
                    :supplier-name="getSupplierName" />
            </div>

            <!-- Price History -->
            <ProductPriceHistoryCard :price-history="priceHistory" />

            <!-- Product Description -->
            <Card v-if="product.description">
                <CardHeader>
                    <CardTitle class="flex items-center gap-2">
                        <Icon name="lucide:file-text" class="w-5 h-5" />
                        Product Description
                    </CardTitle>
                </CardHeader>
                <CardContent>
                    <p class="text-muted-foreground whitespace-pre-line">{{ product.description }}</p>
                </CardContent>
            </Card>

            <!-- Timestamps -->
            <ProductTimestampsCard :product="product" />
        </div>

        <!-- Add to Shopping List Dialog -->
        <ProductAddToListDialog
            v-model:open="showAddDialog" v-model:quantity="shoppingListQuantity"
            v-model:priority="shoppingListPriority" v-model:reason="shoppingListReason" :product-name="product?.name"
            :adding="addingToList" @add="handleAddToShoppingList" />
    </div>
</template>
