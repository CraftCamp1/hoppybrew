<script setup lang="ts">
/**
 * Styles Page - Enhanced with Style Guidelines Cross-Reference
 *
 * The page is called "Styles" since it holds cider and perry styles too; its
 * address stays /beer-styles.
 *
 * Features:
 * - Cross-reference styles from multiple sources (BJCP, BA, WBC)
 * - An All / Beer / Cider filter and a type badge, once the list holds both
 * - Visual SRM/EBC color bars with accurate beer colors
 * - OG/FG/IBU/ABV parameter visualizations
 * - Toggle between EBC (European) and SRM (American) color units
 * - CSV import/export functionality
 * - Search and filter by source, category, parameters
 * - Three views of the list: cards, a table and a chart of the ranges by
 *   family with your own and the shared recipes on it (`StyleChart`)
 * - "Find by taste" (`?view=taste`): from a taste to the styles that have it
 *
 * Split into components (components/beer-styles/) and composables (#66):
 * `useBeerStyleBrowser` (styles, sources, filters), `useBeerStyleSelection`
 * (bulk selection and CSV export), `useBeerStyleImport` (the CSV import
 * dialog) and `useBeerStyleRefresh` (the scraper refresh, #46).
 *
 * With no styles at all (every fresh install starts with none) the empty
 * state says where they come from and offers writers "Load styles", the same
 * refresh as the actions menu's "Refresh from Source" (`BeerStylesLoadPanel`).
 */
import BeerStyleGrid from '@/components/beer-styles/BeerStyleGrid.vue'
import BeerStyleImportDialog from '@/components/beer-styles/BeerStyleImportDialog.vue'
import BeerStyleRefreshStatus from '@/components/beer-styles/BeerStyleRefreshStatus.vue'
import BeerStyleSourceStats from '@/components/beer-styles/BeerStyleSourceStats.vue'
import BeerStyleTable from '@/components/beer-styles/BeerStyleTable.vue'
import BeerStylesBulkBar from '@/components/beer-styles/BeerStylesBulkBar.vue'
import BeerStylesFilters from '@/components/beer-styles/BeerStylesFilters.vue'
import BeerStylesHeader from '@/components/beer-styles/BeerStylesHeader.vue'
import BeerStylesLoadPanel from '@/components/beer-styles/BeerStylesLoadPanel.vue'
import StylesTabs from '@/components/beer-styles/StylesTabs.vue'
import StyleChart from '@/components/beer-styles/chart/StyleChart.vue'
import StyleTasteFinder from '@/components/beer-styles/taste/StyleTasteFinder.vue'
import ListPage from '@/components/list/ListPage.vue'
import { useBeerStyleBrowser } from '@/composables/useBeerStyleBrowser'
import { useBeerStyleImport } from '@/composables/useBeerStyleImport'
import { useBeerStyleRefresh } from '@/composables/useBeerStyleRefresh'
import { useBeerStyleSelection } from '@/composables/useBeerStyleSelection'
import { useStyleRecipes } from '@/composables/useStyleRecipes'
import { TASTE_VIEW } from '@/composables/useStyleTaste'

definePageMeta({
  layout: 'default',
})

const router = useRouter()
const route = useRoute()
// Colour unit (EBC/SRM) is a global app-wide preference set on the Settings
// page — read it here so this page follows the user's choice.
const { preferences: userPrefs } = useUserPreferences()
const colorUnit = computed(() => userPrefs.value.colorUnit)
const viewMode = useViewMode<'grid' | 'table' | 'chart'>('beer-styles', 'grid', ['grid', 'table', 'chart'])
// In the address and not remembered, because it is a way through the page.
const tasteView = computed(() => route.query.view === TASTE_VIEW)

const {
  loading,
  error,
  beerStyles,
  guidelineSources,
  searchQuery,
  selectedSource,
  selectedCategory,
  sortBy,
  sortOrder,
  selectedBeverage,
  showBeverage,
  beverageOptions,
  fetchBeerStyles,
  fetchGuidelineSources,
  uniqueCategories,
  filteredStyles,
  toggleSort,
  clearFilters,
  filterBySource,
  getSourceName,
} = useBeerStyleBrowser()

const { selectedStyles, selectAll, exporting, toggleSelectAll, toggleStyleSelection, isStyleSelected, clearSelection, exportToCsv, exportSelectedToCsv } = useBeerStyleSelection(
  filteredStyles,
  getSourceName
)

const { showImportDialog, importFile, importing, importError, handleImportClick, handleFileSelect, handleImportConfirm, closeImportDialog } = useBeerStyleImport(fetchBeerStyles)

const { refreshRun, refreshSummary, refreshInProgress, fetchRefreshStatus, startRefreshPoll, triggerRefresh } = useBeerStyleRefresh(async () => {
  // A first load also brings the guideline sources the filters and badges use.
  await Promise.all([fetchBeerStyles(), fetchGuidelineSources()])
})

// Loading styles is a write (the API refuses a viewer): only a brewer or an
// admin is offered the button. `/auth/me` first, so a viewer never sees it
// flash; with auth off nobody is read-only.
const { loaded: userLoaded, readOnly, load: loadCurrentUser } = useCurrentUser()
const canLoadStyles = computed(() => userLoaded.value && !readOnly.value)
const noStyles = computed(() => beerStyles.value.length === 0)

// The chart and "Find by taste" show recipes with the styles. Only they ask
// for them: the shared ones make the server contact the collection.
const { recipes: styleRecipes, ownState, sharedState, load: loadStyleRecipes } = useStyleRecipes()
watch(
  () => !noStyles.value && (tasteView.value || viewMode.value === 'chart'),
  (needed) => {
    if (needed) loadStyleRecipes()
  },
  { immediate: true }
)

onMounted(async () => {
  await Promise.all([fetchBeerStyles(), fetchGuidelineSources(), loadCurrentUser()])
  // The refresh status is a writer's (the API answers a viewer 403, which
  // the browser logs in red): a viewer is never asked about it (2.1.1).
  if (readOnly.value) return
  await fetchRefreshStatus()
  if (refreshInProgress.value) startRefreshPoll()
})

// Navigate to style detail page
const goToStyle = (styleId: number) => {
  router.push(`/beer-styles/${styleId}`)
}

</script>

<template>
  <ListPage
    :loading="loading"
    loading-label="Loading styles…"
    :error="error"
    :empty="noStyles"
    :no-matches="!tasteView && filteredStyles.length === 0"
    empty-icon="lucide:beer"
    empty-title="No styles yet"
    empty-description="HoppyBrew starts with an empty style list. It loads the styles when you ask for them."
    no-matches-title="No styles found"
    no-matches-description="Try adjusting your filters."
    @clear-filters="clearFilters"
  >
    <template #header>
      <BeerStylesHeader
        :shown-count="filteredStyles.length"
        :total-count="beerStyles.length"
        :source-count="guidelineSources.length"
        :loading="loading"
        :exporting="exporting"
        :refresh-in-progress="refreshInProgress"
        @import="handleImportClick"
        @export="exportToCsv"
        @refresh="triggerRefresh"
      />
    </template>

    <!-- Scraper refresh status (#46) -->
    <template #notices>
      <!-- With no styles the load panel below reports the run instead. -->
      <BeerStyleRefreshStatus
        v-if="refreshRun && !noStyles"
        :run="refreshRun"
        :summary="refreshSummary"
        :can-retry="canLoadStyles && !refreshInProgress"
        @retry="triggerRefresh"
      />
    </template>

    <!-- Stats overview - compact info bar (wraps on mobile, like the calendar legend) -->
    <template #stats>
      <template v-if="!noStyles">
        <StylesTabs :taste="tasteView" />
        <BeerStyleSourceStats v-if="!tasteView" :styles="beerStyles" :sources="guidelineSources" />
      </template>
    </template>

    <template #toolbar>
      <BeerStylesFilters
        v-if="!tasteView"
        v-model:search="searchQuery"
        v-model:beverage="selectedBeverage"
        v-model:source="selectedSource"
        v-model:category="selectedCategory"
        v-model:sort-by="sortBy"
        v-model:view-mode="viewMode"
        :sources="guidelineSources"
        :categories="uniqueCategories"
        :beverage-options="beverageOptions"
        :show-beverage="showBeverage"
        @clear="clearFilters"
      />
    </template>

    <template #empty-action>
      <BeerStylesLoadPanel
        :can-load="canLoadStyles"
        :in-progress="refreshInProgress"
        :run="refreshRun"
        @load="triggerRefresh"
      />
    </template>

    <!-- Bulk Actions Bar -->
    <BeerStylesBulkBar v-if="!tasteView && selectedStyles.size > 0" :count="selectedStyles.size" @export="exportSelectedToCsv" @clear="clearSelection" />

    <StyleTasteFinder v-if="tasteView" :styles="beerStyles" :recipes="styleRecipes" :own-state="ownState" :shared-state="sharedState" />

    <!-- Grid View -->
    <BeerStyleGrid
      v-else-if="viewMode === 'grid'"
      :styles="filteredStyles"
      :sources="guidelineSources"
      :color-unit="colorUnit"
      :is-selected="isStyleSelected"
      :show-beverage="showBeverage"
      @open="goToStyle"
      @filter-source="filterBySource"
    />

    <!-- Chart View -->
    <StyleChart
      v-else-if="viewMode === 'chart'"
      :styles="filteredStyles"
      :all-styles="beerStyles"
      :sources="guidelineSources"
      :source-chosen="selectedSource !== 'all'"
      :recipes="styleRecipes"
      :own-state="ownState"
      :shared-state="sharedState"
      :color-unit="colorUnit"
      @open="goToStyle"
    />

    <!-- Table View -->
    <BeerStyleTable
      v-else
      :styles="filteredStyles"
      :sources="guidelineSources"
      :color-unit="colorUnit"
      :sort-by="sortBy"
      :sort-order="sortOrder"
      :select-all="selectAll"
      :is-selected="isStyleSelected"
      :show-beverage="showBeverage"
      @open="goToStyle"
      @filter-source="filterBySource"
      @sort="toggleSort"
      @toggle-all="toggleSelectAll"
      @toggle="toggleStyleSelection"
    />

    <!-- Import CSV Dialog -->
    <template #dialogs>
      <BeerStyleImportDialog
        :open="showImportDialog"
        :file="importFile"
        :importing="importing"
        :error="importError"
        @close="closeImportDialog"
        @file-select="handleFileSelect"
        @confirm="handleImportConfirm"
      />
    </template>
  </ListPage>
</template>
