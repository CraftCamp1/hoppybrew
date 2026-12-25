<script setup lang="ts">
/**
 * Supplier Management Page
 *
 * Admin interface for managing ingredient suppliers and web scraping:
 * - View/Add/Edit suppliers
 * - Configure scrapers
 * - View scraped products
 * - Match products to library items
 *
 * Split into components (components/suppliers/) and composables (#66):
 * `useSuppliersPage` holds the list, the dialogs and the actions, with
 * `useSupplierConfigDialog` (Configure Scraper) and `useSupplierCsvImport`
 * (Import CSV); the pure helpers are in `supplierPage.ts`.
 */
import SupplierAddDialog from '@/components/suppliers/SupplierAddDialog.vue'
import SupplierCardGrid from '@/components/suppliers/SupplierCardGrid.vue'
import SupplierDeleteDialog from '@/components/suppliers/SupplierDeleteDialog.vue'
import SupplierEditDialog from '@/components/suppliers/SupplierEditDialog.vue'
import SupplierImportDialog from '@/components/suppliers/SupplierImportDialog.vue'
import SupplierProductsDialog from '@/components/suppliers/SupplierProductsDialog.vue'
import MatchAllDialog from '@/components/suppliers/MatchAllDialog.vue'
import SupplierScraperConfigDialog from '@/components/suppliers/SupplierScraperConfigDialog.vue'
import SupplierStatsCards from '@/components/suppliers/SupplierStatsCards.vue'
import SupplierTable from '@/components/suppliers/SupplierTable.vue'
import { useSuppliersPage } from '@/composables/useSuppliersPage'
import ListPage from '@/components/list/ListPage.vue'
import ListToolbar from '@/components/list/ListToolbar.vue'
import ListViewToggle from '@/components/list/ListViewToggle.vue'
import FindShopsDialog from '@/components/suppliers/FindShopsDialog.vue'
import { plural } from '~/lib/plural'
import { deliversTo } from '~/lib/shops'

definePageMeta({
  layout: 'default',
})

const {
  suppliers,
  home,
  createSupplier,
  products,
  scraperLogs,
  loading,
  error,
  stats,
  showAddDialog,
  showEditDialog,
  showDeleteDialog,
  deleteImpact,
  deleteImpactLoading,
  deactivating,
  showProductsDialog,
  productsError,
  showConfigDialog,
  showImportDialog,
  selectedSupplier,
  viewMode,
  scraping,
  matching,
  showMatchAllDialog,
  matchAllSupplier,
  importing,
  importResult,
  importError,
  scraperConfig,
  configExists,
  newSupplier,
  currencyOptions,
  openAddDialog,
  openEditDialog,
  openDeleteDialog,
  openProductsDialog,
  openConfigDialog,
  handleSaveConfig,
  openImportDialog,
  handleImportCsv,
  handleAddSupplier,
  handleUpdateSupplier,
  handleDeleteSupplier,
  handleDeactivateSupplier,
  handleScrape,
  handleMatchAll,
  runMatchAll,
} = useSuppliersPage()

// The search box of the list-page toolbar (#122): name or website.
const searchQuery = ref('')
const filteredSuppliers = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  if (!q) return suppliers.value
  return suppliers.value.filter(
    (s) => s.name?.toLowerCase().includes(q) || s.website_url?.toLowerCase().includes(q)
  )
})

/** The shops that deliver to the brewer, and the rest. Without a country they are one list. */
const groups = computed(() => ({
  near: filteredSuppliers.value.filter((shop) => deliversTo(shop, home.value)),
  far: filteredSuppliers.value.filter((shop) => !deliversTo(shop, home.value)),
}))
const showFindShops = ref(false)
</script>

<template>
  <ListPage
    title="Supplier Management"
    icon="lucide:truck"
    description="Manage ingredient suppliers and import product catalogs"
    :count="`${filteredSuppliers.length} of ${plural(suppliers.length, 'supplier')}`"
    :loading="loading && !suppliers.length"
    loading-label="Loading suppliers…"
    :error="error"
    :empty="suppliers.length === 0"
    :no-matches="filteredSuppliers.length === 0"
    empty-icon="lucide:truck"
    empty-title="No suppliers yet"
    empty-description="Find the shops that deliver to you, or add the ones you know."
    no-matches-title="No suppliers match"
    @clear-filters="searchQuery = ''"
  >
    <template #actions>
      <Button variant="outline" data-testid="find-shops" @click="showFindShops = true">
        <Icon name="lucide:map-pin" class="w-4 h-4 mr-2" />
        Find shops
      </Button>
      <Button @click="openAddDialog">
        <Icon name="lucide:plus" class="w-4 h-4 mr-2" />
        Add Supplier
      </Button>
    </template>

    <!-- Stats Overview -->
    <template #stats>
      <SupplierStatsCards :stats="stats" />
    </template>

    <template #toolbar>
      <ListToolbar v-model:search="searchQuery" placeholder="Search suppliers by name or website...">
        <template #end>
          <ListViewToggle v-model="viewMode" />
        </template>
      </ListToolbar>
    </template>

    <template #empty-action>
      <div class="flex flex-wrap justify-center gap-2">
        <Button @click="showFindShops = true">
          <Icon name="lucide:map-pin" class="w-4 h-4 mr-2" />
          Find shops
        </Button>
        <Button variant="outline" @click="openAddDialog">
          <Icon name="lucide:plus" class="w-4 h-4 mr-2" />
          Add Supplier
        </Button>
      </div>
    </template>

    <template v-for="(shops, group) in groups" :key="group">
      <component
        :is="group === 'far' ? 'details' : 'div'" v-if="shops.length" :open="group === 'far' && (!groups.near.length || !!searchQuery.trim()) || undefined"
        class="group" :data-testid="`suppliers-${group}`">
        <summary v-if="group === 'far'" class="flex min-h-10 cursor-pointer list-none items-center gap-2 py-2 text-sm font-medium [&::-webkit-details-marker]:hidden">
          <Icon name="lucide:chevron-right" class="h-4 w-4 transition-transform group-open:rotate-90" />
          Other shops ({{ shops.length }})
        </summary>
        <component
          :is="viewMode === 'table' ? SupplierTable : SupplierCardGrid" :suppliers="shops" :scraping="scraping"
          @products="openProductsDialog" @scrape="handleScrape" @edit="openEditDialog" @configure="openConfigDialog"
          @import="openImportDialog" @delete="openDeleteDialog" />
      </component>
    </template>

    <template #dialogs>
      <FindShopsDialog v-model:open="showFindShops" :suppliers="suppliers" :add="createSupplier" />

      <SupplierAddDialog
        v-model:open="showAddDialog" :form="newSupplier" :currency-options="currencyOptions"
        @save="handleAddSupplier" />

      <SupplierEditDialog
        v-model:open="showEditDialog" :supplier="selectedSupplier"
        :currency-options="currencyOptions" @save="handleUpdateSupplier" />

      <SupplierDeleteDialog
        v-model:open="showDeleteDialog" :name="selectedSupplier?.name" :impact="deleteImpact"
        :loading="deleteImpactLoading" :deactivating="deactivating"
        @confirm="handleDeleteSupplier" @deactivate="handleDeactivateSupplier" />

      <SupplierProductsDialog
        v-model:open="showProductsDialog" :supplier="selectedSupplier" :products="products"
        :scraper-logs="scraperLogs" :scraping="scraping" :matching="matching" :error="productsError"
        @scrape="handleScrape($event)" @match-all="handleMatchAll" />

      <MatchAllDialog
        v-model:open="showMatchAllDialog" :supplier-name="matchAllSupplier?.name" :matching="matching"
        @confirm="runMatchAll" />

      <SupplierScraperConfigDialog
        v-model:open="showConfigDialog" :config="scraperConfig"
        :config-exists="configExists" :supplier-name="selectedSupplier?.name" :loading="loading"
        @save="handleSaveConfig" />

      <SupplierImportDialog
        v-model:open="showImportDialog" :supplier-name="selectedSupplier?.name"
        :importing="importing" :import-error="importError" :import-result="importResult"
        @file-change="handleImportCsv" />
    </template>
  </ListPage>
</template>
