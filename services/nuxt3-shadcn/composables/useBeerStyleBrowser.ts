/**
 * The style list (#66): the styles and guideline sources, the beverage,
 * search, source, category and sort filters, and the guideline-source lookups.
 *
 * The beverage filter is the recipe and batch lists' (`useBeverageTypeFilter`):
 * shown only while the list holds styles of more than one drink, remembered
 * in this browser, and applied before every other filter, so the category
 * list offers the chosen drink's categories only.
 *
 * Extracted from pages/beer-styles/index.vue. Data access goes through
 * `useBeerStyles`; nothing here fetches directly.
 */
import { computed, ref } from 'vue'
import type { BeerStyle, StyleGuidelineSource } from '~/types/beer-style'
import { errorMessage } from '@/lib/errors'
import { refusedAs } from '@/composables/useApi'
import { useBeerStyles } from '@/composables/useBeerStyles'
import { useBeverageTypeFilter } from '@/composables/useBeverageTypeFilter'
import {
  beerStyleCategories,
  filterBeerStyles,
  styleSourceAbbrFor,
  styleSourceColorFor,
  styleSourceNameFor,
  type BeerStyleSortKey,
  type BeerStyleSortOrder,
} from '@/composables/beerStyleList'
import { tx } from '@/lib/translate'

export function useBeerStyleBrowser() {
  const { fetchAllStyles, fetchGuidelineSources: requestGuidelineSources } = useBeerStyles()

  const loading = ref(false)
  const error = ref('')
  const beerStyles = ref<BeerStyle[]>([])
  const guidelineSources = ref<StyleGuidelineSource[]>([])
  const searchQuery = ref('')
  const selectedSource = ref<number | string | 'all'>('all')
  const selectedCategory = ref<string | 'all'>('all')
  const sortBy = ref<BeerStyleSortKey>('name')
  const sortOrder = ref<BeerStyleSortOrder>('asc')

  async function fetchBeerStyles() {
    try {
      loading.value = true
      beerStyles.value = await fetchAllStyles().catch(refusedAs(tx('Failed to fetch styles')))
    } catch (e) {
      error.value = errorMessage(e, tx('Failed to load styles'))
    } finally {
      loading.value = false
    }
  }

  async function fetchGuidelineSources() {
    try {
      guidelineSources.value = await requestGuidelineSources()
    } catch (e) {
      console.error('Failed to fetch guideline sources:', e)
    }
  }

  // All / Beer / Cider, while the list holds more than one of them.
  const beverageFilter = useBeverageTypeFilter<BeerStyle>('beer-styles', () => beerStyles.value)
  const stylesOfBeverage = computed(() => beverageFilter.apply(beerStyles.value))

  // Unique categories from the styles of the chosen drink
  const uniqueCategories = computed(() => beerStyleCategories(stylesOfBeverage.value))

  // Filtered and sorted styles
  const filteredStyles = computed(() =>
    filterBeerStyles(stylesOfBeverage.value, {
      search: searchQuery.value,
      source: selectedSource.value,
      category: selectedCategory.value,
      sortBy: sortBy.value,
      sortOrder: sortOrder.value,
    })
  )

  // A header click sorts by that column; a second click flips the order.
  const toggleSort = (field: BeerStyleSortKey) => {
    if (sortBy.value === field) {
      sortOrder.value = sortOrder.value === 'asc' ? 'desc' : 'asc'
    } else {
      sortBy.value = field
      sortOrder.value = 'asc'
    }
  }

  const clearFilters = () => {
    beverageFilter.clear()
    searchQuery.value = ''
    selectedSource.value = 'all'
    selectedCategory.value = 'all'
    sortBy.value = 'name'
    sortOrder.value = 'asc'
  }

  // A source badge's click filters by that source.
  const filterBySource = (sourceId: number | null | undefined) => {
    if (sourceId) {
      selectedSource.value = sourceId
    }
  }

  const getSourceName = (sourceId: number | null | undefined) =>
    styleSourceNameFor(guidelineSources.value, sourceId)
  const getSourceAbbr = (sourceId: number | null | undefined) =>
    styleSourceAbbrFor(guidelineSources.value, sourceId)
  const getSourceColor = (sourceId: number | null | undefined) =>
    styleSourceColorFor(guidelineSources.value, sourceId)

  return {
    loading,
    error,
    beerStyles,
    guidelineSources,
    searchQuery,
    selectedSource,
    selectedCategory,
    sortBy,
    sortOrder,
    selectedBeverage: beverageFilter.selected,
    showBeverage: beverageFilter.visible,
    beverageOptions: beverageFilter.options,
    fetchBeerStyles,
    fetchGuidelineSources,
    uniqueCategories,
    filteredStyles,
    toggleSort,
    clearFilters,
    filterBySource,
    getSourceName,
    getSourceAbbr,
    getSourceColor,
  }
}
