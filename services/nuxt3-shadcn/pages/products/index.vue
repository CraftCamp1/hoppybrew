<script setup lang="ts">
/**
 * Product Catalog Page
 *
 * Comprehensive view of all supplier products with library-style design:
 * - Browse products from all suppliers
 * - Advanced filtering (supplier, category, price, match status)
 * - Price comparison across suppliers
 * - CRUD operations with separate pages
 * - CSV import/export with supplier selection
 * - Bulk select and delete
 * - Add selected products to shopping list
 *
 * The sections are components under components/products/ and the logic is in
 * composables (#66); this page wires the pieces together and loads on mount.
 *
 * The server filters, sorts and pages the catalogue (#705): about 8,000
 * products once the shops are scraped (#690). The page shows one page of 50
 * (48 groups in the grouped view), the filtered total in the header, and the
 * whole catalogue's counts in the cards (`useProductCatalog`). It used to
 * load the first 1,000 and filter those, and said "1000 of 1000". The
 * filters, sort and page are kept in the URL, so Back returns to them.
 *
 * Our own category tree (#711) sits beside the list on a wide screen (a
 * sheet on a phone), with the tags as chips over the list; both plug into
 * the same server filters and take their counts from the stats. The grouped
 * view is cut into the tree's sections. In every view the product's name and
 * picture open it; the price does not.
 */
import type { SupplierProduct } from '~/composables/useSupplierScraper'
import { PRODUCT_MATCH_STATUSES, supplierNameFor } from '~/composables/productCatalog'
import {
    PRODUCT_GROUP_PAGE_SIZE,
    PRODUCT_PAGE_SIZE,
    useProductFilters,
} from '~/composables/useProductFilters'
import { useProductCatalog } from '~/composables/useProductCatalog'
import { useGroupedProducts } from '~/composables/useGroupedProducts'
import { useProductImageRefresh } from '~/composables/useProductImageRefresh'
import type { CatalogToast } from '~/composables/useProductImageRefresh'
import { useProductSelection } from '~/composables/useProductSelection'
import { useProductCsvExport, useProductCsvImport } from '~/composables/useProductCsv'
import { useProductShoppingList } from '~/composables/useProductShoppingList'
import ProductCatalogHeader from '~/components/products/ProductCatalogHeader.vue'
import ListPage from '~/components/list/ListPage.vue'
import ProductStatsCards from '~/components/products/ProductStatsCards.vue'
import ProductFilters from '~/components/products/ProductFilters.vue'
import ProductBulkActionsBar from '~/components/products/ProductBulkActionsBar.vue'
import ProductGroupedView from '~/components/products/ProductGroupedView.vue'
import ProductTable from '~/components/products/ProductTable.vue'
import ProductGrid from '~/components/products/ProductGrid.vue'
import ProductPager from '~/components/products/ProductPager.vue'
import ProductCategoryTree from '~/components/products/ProductCategoryTree.vue'
import ProductCategorySheet from '~/components/products/ProductCategorySheet.vue'
import ProductTagChips from '~/components/products/ProductTagChips.vue'
import ProductImportDialog from '~/components/products/ProductImportDialog.vue'
import ProductShoppingListDialog from '~/components/products/ProductShoppingListDialog.vue'
import MatchAllDialog from '~/components/suppliers/MatchAllDialog.vue'
import { matchAllSummary } from '~/composables/supplierPage'
import { errorMessage } from '~/lib/errors'
import { plural } from '~/lib/plural'
import { tx } from '@/lib/translate'

definePageMeta({
    layout: 'default',
})

const router = useRouter()
const route = useRoute()
const toast = useNuxtApp().$toast as CatalogToast | undefined

// A viewer reads the catalogue and the API refuses every change (#767): no
// edit, delete, import, matching, image or add buttons, as on the shopping
// list and the stock count. Export stays: it only reads.
const { user, load: loadUser } = useCurrentUser()
const readOnly = computed(() => user.value?.role === 'viewer')

const {
    suppliers,
    fetchSuppliers,
    deleteProduct,
    matchAllProducts,
    getMatchStatusColor,
    getMatchStatusLabel,
    getCountryFlag,
    importCsv,
} = useSupplierScraper()

// Currency conversion
const {
    displayCurrency,
    setDisplayCurrency,
    formatPrice,
    formatPriceWithOriginal,
    supportedCurrencies
} = useCurrency()

// What the table and grid print a product with.
const formatters = computed(() => ({
    displayCurrency: displayCurrency.value,
    formatPrice,
    formatPriceWithOriginal,
    getCountryFlag,
    getMatchStatusColor,
    getMatchStatusLabel,
}))

// View mode
const viewMode = useViewMode<'grid' | 'table' | 'grouped'>(
    'products', 'table', ['grid', 'table', 'grouped']
)

// Filters, sort and page. Before anything that watches them (#364).
const {
    searchQuery,
    selectedSupplier,
    selectedCategory,
    selectedMatchStatus,
    selectedAvailability,
    selectedGroup,
    selectedSubcategory,
    selectedTags,
    sortBy,
    sortOrder,
    page,
    pageSize,
    productFilterQuery,
    productStatsQuery,
    productListQuery,
    routeQuery,
    applyRouteQuery,
    clearFilters,
    toggleSort,
    selectCategory,
    toggleTag,
} = useProductFilters()

// One page of products, the filtered total and the catalogue's counts (#705).
const {
    products,
    total,
    loading,
    loaded,
    error,
    stats,
    load: loadProducts,
    loadStats,
    loadAll,
} = useProductCatalog()

// Grouped-by-product (size variants) view (#134), paged by group (#705).
const { groupedProducts, groupedTotal, groupedLoading, groupedError, fetchGrouped } = useGroupedProducts()

// The category filter offers the families the catalogue has (the selected
// one too, from a link, even when it has no products).
const categories = computed(() => {
    const families = Object.keys(stats.value?.categories ?? {})
    const selected = selectedCategory.value
    if (selected !== 'all' && !families.includes(selected)) families.push(selected)
    return families.sort()
})

// UI State
const matching = ref(false)
const hasInitialized = ref(false)

/**
 * The counts under the current filters: the cards, and the category tree
 * and tags (#711). Asked again only when the filters they count under
 * change (not for a new page or sort), or after a change to the catalogue.
 */
let statsKey: string | null = null
const refreshStats = async (force = false) => {
    const query = productStatsQuery()
    const key = JSON.stringify(query)
    if (!force && key === statsKey) return
    statsKey = key
    await loadStats(query)
}

/**
 * Load what the view shows under the current filters, sort and page, and
 * keep the page's URL in step, so a link or Back returns to it. The one way
 * the list reloads, so a reload keeps the filters (#528).
 */
const refreshProducts = async () => {
    pageSize.value = viewMode.value === 'grouped' ? PRODUCT_GROUP_PAGE_SIZE : PRODUCT_PAGE_SIZE
    const query = routeQuery()
    if (JSON.stringify(query) !== JSON.stringify(route.query ?? {})) {
        router.replace({ query })
    }
    if (viewMode.value === 'grouped') await fetchGrouped(productListQuery())
    else await loadProducts(productListQuery())
}

// After a change to the catalogue: the page and the cards.
const refreshAll = async () => {
    await Promise.all([refreshProducts(), refreshStats(true)])
}

// Several filters can change in one go (Clear filters, a card): one load.
let reloadQueued = false
const queueReload = () => {
    if (!hasInitialized.value || reloadQueued) return
    reloadQueued = true
    nextTick(async () => {
        reloadQueued = false
        await Promise.all([refreshProducts(), refreshStats()])
    })
}

// A new filter or sort starts at the first page. (Not the URL's own
// choices on the first load: a link to page 3 stays on page 3.)
watch([
    selectedSupplier, selectedCategory, selectedMatchStatus, selectedAvailability,
    selectedGroup, selectedSubcategory, selectedTags, sortBy, sortOrder,
], () => {
    if (!hasInitialized.value) return
    page.value = 0
    queueReload()
})
watch(viewMode, () => {
    if (!hasInitialized.value) return
    page.value = 0
    queueReload()
})
watch(page, () => {
    queueReload()
    if (hasInitialized.value && typeof window !== 'undefined') window.scrollTo?.({ top: 0 })
})

// Typing waits for a pause, so a phone does not ask for every letter.
const SEARCH_DELAY_MS = 300
let searchTimer: ReturnType<typeof setTimeout> | undefined
watch(searchQuery, () => {
    if (!hasInitialized.value) return
    clearTimeout(searchTimer)
    searchTimer = setTimeout(() => {
        page.value = 0
        queueReload()
    }, SEARCH_DELAY_MS)
})
onBeforeUnmount(() => clearTimeout(searchTimer))

// Backfill product images for the list, a batch at a time (#123 fix #2).
const { refreshingImages, handleRefreshImages } = useProductImageRefresh({
    selectedSupplier,
    refreshProducts,
    toast,
})

// Load data
onMounted(async () => {
    // The filters a link brings (`supplier`, `category`, `q`/`search` from
    // batch planning) and what this page writes to its URL.
    applyRouteQuery(route.query ?? {})
    await Promise.all([loadUser(), fetchSuppliers(), refreshProducts(), refreshStats(true)])
    hasInitialized.value = true
})

// Get supplier name by ID
const getSupplierName = (supplierId: number) => supplierNameFor(suppliers.value, supplierId)

// Navigation
const handleCreate = () => {
    router.push('/products/new')
}

const handleEdit = (product: SupplierProduct) => {
    router.push(`/products/${product.id}/edit`)
}

// A refused delete is a toast with the server's sentence; the catalog stays
// (#600: it was swapped for the page-wide alert, and blanked while it ran).
const handleDelete = async (product: SupplierProduct) => {
    if (product.id == null) return
    if (!confirm(tx('Are you sure you want to delete "{0}"?', [product.name]))) return
    try {
        await deleteProduct(product.id)
    } catch (e) {
        toast?.error(errorMessage(e, tx('Failed to delete the product')))
        return
    }
    await refreshAll()
}

// Match All asks for its threshold first (#607), for the filtered supplier.
const matchAllSupplierId = ref<number | null>(null)
const showMatchAllDialog = ref(false)
const matchAllSupplierName = computed(() =>
    matchAllSupplierId.value === null ? undefined : supplierNameFor(suppliers.value, matchAllSupplierId.value))

const handleMatchAll = () => {
    if (selectedSupplier.value === 'all') {
        toast?.error(tx('Select a supplier first'))
        return
    }
    const supplierId = Number(selectedSupplier.value)
    if (Number.isNaN(supplierId)) {
        toast?.error(tx('Invalid supplier'))
        return
    }
    matchAllSupplierId.value = supplierId
    showMatchAllDialog.value = true
}

const runMatchAll = async (threshold: number) => {
    const supplierId = matchAllSupplierId.value
    if (supplierId === null) return
    // What it did, or why it was refused, is a toast (#600: it said nothing,
    // and a refusal swapped the catalog for the page-wide alert).
    matching.value = true
    try {
        toast?.success(matchAllSummary(await matchAllProducts(supplierId, threshold)))
    } catch (e) {
        toast?.error(errorMessage(e, tx('Failed to match the products')))
        return
    } finally {
        matching.value = false
    }
    await refreshAll()
}

// Bulk selection; cleared whenever the filtered list changes.
const {
    selectedProducts,
    selectAll,
    toggleSelectAll,
    toggleProductSelection,
    clearSelection,
} = useProductSelection(products)

// CSV export (every page under the filters) and import
const { exporting, exportToCsv, exportSelectedToCsv } = useProductCsvExport({
    filteredProducts: products,
    selectedProducts,
    supplierName: getSupplierName,
    loadAll: () => loadAll(productFilterQuery()),
    onError: (message) => toast?.error(message),
})
const {
    showImportDialog,
    importSupplierId,
    importFile,
    importing,
    importError,
    handleImportClick,
    handleFileSelect,
    handleImportConfirm,
    closeImportDialog,
} = useProductCsvImport({
    importCsv,
    reloadProducts: refreshAll,
})

// Shopping list dialog
const {
    showShoppingListDialog,
    shoppingListQuantity,
    shoppingListPriority,
    shoppingListReason,
    addingToShoppingList,
    openShoppingListDialog,
    handleAddToShoppingList,
    closeShoppingListDialog,
} = useProductShoppingList({ selectedProducts, clearSelection, toast })

const handleBulkDelete = async () => {
    if (selectedProducts.value.size === 0) return

    const ids = Array.from(selectedProducts.value)
    if (!confirm(tx('Are you sure you want to delete {0}?', [plural(ids.length, 'selected product')]))) return

    // Each product is its own request: say how many went and why the others
    // did not (#600: a refusal swapped the catalog for the page-wide alert).
    const results = await Promise.allSettled(ids.map(id => deleteProduct(id)))
    const refused = results.flatMap(r => (r.status === 'rejected' ? [errorMessage(r.reason, tx('Failed'))] : []))
    const deleted = ids.length - refused.length
    if (deleted > 0) toast?.success(tx('Deleted {0}', [plural(deleted, 'product')]))
    if (refused.length > 0) {
        toast?.error(tx('{0} not deleted: {1}', [plural(refused.length, 'product'), [...new Set(refused)].join('; ')]))
    }

    clearSelection()
    await refreshAll()
}

// The list fills the screen only on the first load; later pages keep the
// list (dimmed) while the next one comes.
const firstLoad = computed(() => !loaded.value && loading.value)
// "No products yet" is for an empty catalogue, not a supplier without any.
const catalogueEmpty = computed(() =>
    stats.value !== null && stats.value.total === 0 && selectedSupplier.value === 'all')
</script>

<template>
    <ListPage
        :loading="viewMode !== 'grouped' && firstLoad"
        loading-label="Loading products…"
        :error="viewMode !== 'grouped' ? error : null"
        :empty="viewMode !== 'grouped' && loaded && catalogueEmpty"
        :no-matches="viewMode !== 'grouped' && loaded && total === 0"
        empty-icon="lucide:package-x"
        empty-title="No products yet"
        empty-description="Start by adding products or scraping suppliers."
        no-matches-title="No products found"
        no-matches-description="Try adjusting your filters."
        @clear-filters="clearFilters"
    >
        <!-- Header -->
        <template #header>
            <ProductCatalogHeader
                :shown-count="viewMode === 'grouped' ? groupedTotal : total"
                :total-count="stats?.total ?? total"
                :grouped="viewMode === 'grouped'"
                :loading="loading"
                :exporting="exporting"
                :matching="matching"
                :refreshing-images="refreshingImages"
                :read-only="readOnly"
                @import="handleImportClick"
                @export="exportToCsv"
                @match-all="handleMatchAll"
                @refresh-images="handleRefreshImages"
                @create="handleCreate"
            />
        </template>

        <!-- Stats overview -->
        <template #stats>
            <ProductStatsCards
                :stats="stats"
                @filter-category="(category) => (selectedCategory = category)"
                @filter-match-status="(status) => (selectedMatchStatus = status)"
                @clear-filters="clearFilters"
            />
        </template>

        <!-- Filters -->
        <template #toolbar>
            <ProductFilters
                v-model:search-query="searchQuery"
                v-model:selected-supplier="selectedSupplier"
                v-model:selected-category="selectedCategory"
                v-model:selected-match-status="selectedMatchStatus"
                v-model:selected-availability="selectedAvailability"
                v-model:sort-by="sortBy"
                v-model:sort-order="sortOrder"
                v-model:view-mode="viewMode"
                :suppliers="suppliers"
                :categories="categories"
                :match-statuses="PRODUCT_MATCH_STATUSES"
                :display-currency="displayCurrency"
                :supported-currencies="supportedCurrencies"
                :get-country-flag="getCountryFlag"
                :get-match-status-label="getMatchStatusLabel"
                @set-currency="setDisplayCurrency"
                @clear-filters="clearFilters"
            />
        </template>

        <template v-if="!readOnly" #empty-action>
            <Button @click="handleCreate">
                <Icon name="lucide:plus" class="w-4 h-4 mr-2" />
                Add First Product
            </Button>
        </template>

        <!-- Our category tree (#711): beside the list from xl, a sheet below (#787) -->
        <div class="xl:flex xl:items-start xl:gap-6">
            <aside
                class="hidden xl:block xl:sticky xl:top-4 xl:w-56 2xl:w-60 shrink-0 xl:max-h-[calc(100vh-2rem)] xl:overflow-y-auto xl:pr-1"
                data-testid="product-category-aside"
            >
                <h2 class="px-2 pb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Categories</h2>
                <ProductCategoryTree
                    :taxonomy="stats?.taxonomy"
                    :group="selectedGroup"
                    :subcategory="selectedSubcategory"
                    @select="selectCategory"
                />
            </aside>
            <div class="min-w-0 flex-1 space-y-4">
                <ProductCategorySheet
                    :taxonomy="stats?.taxonomy"
                    :group="selectedGroup"
                    :subcategory="selectedSubcategory"
                    @select="selectCategory"
                />
                <ProductTagChips
                    :tags="stats?.taxonomy?.tags"
                    :selected="selectedTags"
                    @toggle="toggleTag"
                    @clear="selectedTags = []"
                />

                <!-- Bulk Actions Bar -->
                <ProductBulkActionsBar
                    v-if="selectedProducts.size > 0"
                    :count="selectedProducts.size"
                    :read-only="readOnly"
                    @add-to-shopping-list="openShoppingListDialog"
                    @export-selected="exportSelectedToCsv"
                    @delete-selected="handleBulkDelete"
                    @clear="clearSelection"
                />

                <div
                    :class="{ 'opacity-60 transition-opacity': viewMode === 'grouped' ? groupedLoading : loading }"
                    :aria-busy="viewMode === 'grouped' ? groupedLoading : loading"
                >
                <!-- Grouped (size variants) View (#134) -->
                <ProductGroupedView
                    v-if="viewMode === 'grouped'"
                    :grouped-products="groupedProducts"
                    :loading="groupedLoading && groupedProducts.length === 0"
                    :error="groupedError"
                    :formatters="formatters"
                    :taxonomy="stats?.taxonomy"
                    :suppliers="suppliers"
                />

                <!-- Table View -->
                <ProductTable
                    v-else-if="viewMode === 'table'"
                    :products="products"
                    :suppliers="suppliers"
                    :sort-by="sortBy"
                    :sort-order="sortOrder"
                    :select-all="selectAll"
                    :selected-products="selectedProducts"
                    :formatters="formatters"
                    :read-only="readOnly"
                    @toggle-select-all="toggleSelectAll"
                    @toggle-sort="toggleSort"
                    @toggle-select="toggleProductSelection"
                    @edit="handleEdit"
                    @delete="handleDelete"
                />

                <!-- Grid View -->
                <ProductGrid
                    v-else
                    :products="products"
                    :suppliers="suppliers"
                    :selected-products="selectedProducts"
                    :formatters="formatters"
                    :read-only="readOnly"
                    @toggle-select="toggleProductSelection"
                    @edit="handleEdit"
                    @delete="handleDelete"
                />
                </div>

                <!-- The server pages the catalogue (#705) -->
                <ProductPager
                    v-model:page="page"
                    :page-size="pageSize"
                    :total="viewMode === 'grouped' ? groupedTotal : total"
                    :loading="viewMode === 'grouped' ? groupedLoading : loading"
                    :noun="viewMode === 'grouped' ? 'group' : 'product'"
                />
            </div>
        </div>

        <template #dialogs>
            <!-- Import CSV Dialog -->
            <ProductImportDialog
                v-model:supplier-id="importSupplierId"
                :open="showImportDialog"
                :suppliers="suppliers"
                :file="importFile"
                :importing="importing"
                :error="importError"
                :get-country-flag="getCountryFlag"
                @close="closeImportDialog"
                @file-select="handleFileSelect"
                @confirm="handleImportConfirm"
            />

            <!-- Add to Shopping List Dialog -->
            <ProductShoppingListDialog
                v-model:quantity="shoppingListQuantity"
                v-model:priority="shoppingListPriority"
                v-model:reason="shoppingListReason"
                :open="showShoppingListDialog"
                :selected-products="selectedProducts"
                :products="products"
                :adding="addingToShoppingList"
                @close="closeShoppingListDialog"
                @confirm="handleAddToShoppingList"
            />

            <MatchAllDialog
                v-model:open="showMatchAllDialog"
                :supplier-name="matchAllSupplierName"
                :matching="matching"
                @confirm="runMatchAll"
            />
        </template>
    </ListPage>
</template>
