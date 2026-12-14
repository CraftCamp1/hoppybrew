/**
 * The beer-style list (#66): the styles and guideline sources, the search,
 * source, category and sort filters, and the guideline-source lookups.
 *
 * Extracted from pages/beer-styles/index.vue. Data access goes through
 * `useBeerStyles`; nothing here fetches directly.
 */
import { computed, ref } from 'vue'
import type { BeerStyle, StyleGuidelineSource } from '~/types/beer-style'
import { errorMessage } from '@/lib/errors'
import { refusedAs } from '@/composables/useApi'
import { useBeerStyles } from '@/composables/useBeerStyles'
import {
  beerStyleCategories,
  filterBeerStyles,
  styleSourceAbbrFor,
  styleSourceColorFor,
  styleSourceNameFor,
  type BeerStyleSortKey,
  type BeerStyleSortOrder,
} from '@/composables/beerStyleList'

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
      beerStyles.value = await fetchAllStyles().catch(refusedAs('Failed to fetch beer styles'))
    } catch (e) {
      error.value = errorMessage(e, 'Failed to load beer styles')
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

  // Unique categories from the styles
  const uniqueCategories = computed(() => beerStyleCategories(beerStyles.value))

  // Filtered and sorted styles
  const filteredStyles = computed(() =>
    filterBeerStyles(beerStyles.value, {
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
