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
import { plural } from '~/lib/plural'

definePageMeta({
  layout: 'default',
})

const {
  suppliers,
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
    empty-description="Add the shops you buy from, then scrape or import their product catalogues."
    no-matches-title="No suppliers match"
    @clear-filters="searchQuery = ''"
  >
    <template #actions>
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
      <Button @click="openAddDialog">
        <Icon name="lucide:plus" class="w-4 h-4 mr-2" />
        Add Supplier
      </Button>
    </template>

    <SupplierTable
      v-if="viewMode === 'table'" :suppliers="filteredSuppliers" :scraping="scraping"
      @products="openProductsDialog" @scrape="handleScrape" @edit="openEditDialog" @configure="openConfigDialog"
      @import="openImportDialog" @delete="openDeleteDialog" />

    <!-- Card view -->
    <SupplierCardGrid
      v-else :suppliers="filteredSuppliers" :scraping="scraping"
      @products="openProductsDialog" @scrape="handleScrape" @edit="openEditDialog" @configure="openConfigDialog"
      @import="openImportDialog" @delete="openDeleteDialog" />

    <template #dialogs>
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
