<script setup lang="ts">
/**
 * The Product Catalog's filter bar: search, supplier, category, match status,
 * availability, sort (grid and grouped views), display currency, view mode,
 * and the clear button.
 *
 * Extracted from pages/products/index.vue (#66). Presentational: every filter
 * is a `v-model` on the page's useProductFilters state; the currency is
 * passed in (and changed through `set-currency`) rather than read from
 * useCurrency here, which would fetch the exchange rates a second time.
 *
 * Built on the shared list-page toolbar (#122).
 */
import { computed } from 'vue'
import { Button } from '@/components/ui/button'
import ListToolbar from '@/components/list/ListToolbar.vue'
import ListViewToggle from '@/components/list/ListViewToggle.vue'
import type { ListViewOption } from '@/components/list/listViewOptions'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import type { ScrapingSupplier } from '~/composables/useSupplierScraper'
import {
  PRODUCT_AVAILABILITIES,
  PRODUCT_AVAILABILITY_LABELS,
  type ProductAvailability,
  type ProductSortField,
  type ProductSortOrder,
} from '~/composables/useProductFilters'
import { withIds } from '~/lib/withIds'
import { currencyOptionLabel } from '@/composables/useCurrency'
import { tx } from '@/lib/translate'

defineProps<{
  suppliers: ScrapingSupplier[]
  categories: string[]
  matchStatuses: string[]
  displayCurrency: string
  supportedCurrencies: readonly { code: string; symbol: string }[]
  getCountryFlag: (countryCode: string) => string
  getMatchStatusLabel: (status: string) => string
}>()

const searchQuery = defineModel<string>('searchQuery', { required: true })
const selectedSupplier = defineModel<string>('selectedSupplier', { required: true })
const selectedCategory = defineModel<string>('selectedCategory', { required: true })
const selectedMatchStatus = defineModel<string>('selectedMatchStatus', { required: true })
const viewMode = defineModel<'grid' | 'table' | 'grouped'>('viewMode', { required: true })
// The server filters and sorts (#705). The table sorts from its column
// heads; the grid and the grouped view have this select instead.
const selectedAvailability = defineModel<ProductAvailability | 'all'>('selectedAvailability', { default: 'all' })
const sortBy = defineModel<ProductSortField>('sortBy', { default: 'name' })
const sortOrder = defineModel<ProductSortOrder>('sortOrder', { default: 'asc' })

const SORT_OPTIONS: { value: string; label: string }[] = [
  { value: 'name:asc', label: tx('Name A–Z') },
  { value: 'name:desc', label: tx('Name Z–A') },
  { value: 'price:asc', label: tx('Price: low to high') },
  { value: 'price:desc', label: tx('Price: high to low') },
  { value: 'supplier:asc', label: tx('Supplier') },
  { value: 'category:asc', label: tx('Category') },
]
const sortValue = computed({
  get: () => `${sortBy.value}:${sortOrder.value}`,
  set: (value: string) => {
    const [field, order] = value.split(':')
    sortBy.value = field as ProductSortField
    sortOrder.value = order === 'desc' ? 'desc' : 'asc'
  },
})

const emit = defineEmits<{
  'set-currency': [currency: string]
  'clear-filters': []
}>()

const VIEW_OPTIONS: ListViewOption<'grid' | 'table' | 'grouped'>[] = [
  { value: 'table', icon: 'lucide:list', label: tx('Table view') },
  { value: 'grid', icon: 'lucide:grid-3x3', label: tx('Grid view') },
  { value: 'grouped', icon: 'lucide:layers', label: tx('Grouped by product') },
]
</script>

<template>
  <!-- The shared list-page search/filter bar (#122) -->
  <ListToolbar v-model:search="searchQuery" placeholder="Search name, manufacturer, aliases, description...">
    <!-- Supplier filter -->
    <Select v-model="selectedSupplier">
      <SelectTrigger class="w-full sm:w-[180px]" aria-label="Supplier">
        <SelectValue placeholder="Supplier" />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="all">All Suppliers</SelectItem>
        <SelectItem v-for="supplier in withIds(suppliers)" :key="supplier.id" :value="String(supplier.id)">
          {{ getCountryFlag(supplier.country_code) }} {{ supplier.name }}
        </SelectItem>
      </SelectContent>
    </Select>

    <!-- Type: the coarse category family (malts, hops, yeast, equipment ...);
         our category tree (#711) is beside the list -->
    <Select v-model="selectedCategory">
      <SelectTrigger class="w-full sm:w-[180px]" aria-label="Type">
        <SelectValue placeholder="Type" />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="all">All types</SelectItem>
        <SelectItem v-for="category in categories" :key="category" :value="category">
          {{ category }}
        </SelectItem>
      </SelectContent>
    </Select>

    <!-- Match status filter -->
    <Select v-model="selectedMatchStatus">
      <SelectTrigger class="w-full sm:w-[180px]" aria-label="Match status">
        <SelectValue placeholder="Match Status" />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="all">All Statuses</SelectItem>
        <SelectItem v-for="status in matchStatuses" :key="status" :value="status">
          {{ getMatchStatusLabel(status) }}
        </SelectItem>
      </SelectContent>
    </Select>

    <!-- Availability: in or out of stock, or no longer listed by the shop -->
    <Select v-model="selectedAvailability">
      <SelectTrigger class="w-full sm:w-[170px]" aria-label="Availability">
        <SelectValue placeholder="Availability" />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="all">Any availability</SelectItem>
        <SelectItem v-for="value in PRODUCT_AVAILABILITIES" :key="value" :value="value">
          {{ PRODUCT_AVAILABILITY_LABELS[value] }}
        </SelectItem>
      </SelectContent>
    </Select>

    <!-- Sort, where there are no column heads to click -->
    <Select v-if="viewMode !== 'table'" v-model="sortValue">
      <SelectTrigger class="w-full sm:w-[170px]" aria-label="Sort by">
        <Icon name="lucide:arrow-up-down" class="w-4 h-4 mr-2" />
        <SelectValue placeholder="Sort" />
      </SelectTrigger>
      <SelectContent>
        <SelectItem v-for="option in SORT_OPTIONS" :key="option.value" :value="option.value">
          {{ option.label }}
        </SelectItem>
      </SelectContent>
    </Select>

    <!-- Currency selector -->
    <Select :model-value="displayCurrency" @update:model-value="(currency) => emit('set-currency', currency)">
      <SelectTrigger class="w-full sm:w-[140px]" aria-label="Display currency">
        <Icon name="lucide:coins" class="w-4 h-4 mr-2" />
        <SelectValue placeholder="Currency" />
      </SelectTrigger>
      <SelectContent>
        <SelectItem v-for="curr in supportedCurrencies" :key="curr.code" :value="curr.code">
          {{ currencyOptionLabel(curr) }}
        </SelectItem>
      </SelectContent>
    </Select>

    <template #end>
      <ListViewToggle v-model="viewMode" :options="VIEW_OPTIONS" />

      <!-- Clear filters -->
      <Button
        v-if="searchQuery || selectedSupplier !== 'all' || selectedCategory !== 'all' || selectedMatchStatus !== 'all' || selectedAvailability !== 'all'" variant="ghost" size="icon" aria-label="Clear filters"
        @click="emit('clear-filters')">
        <Icon name="lucide:x" class="w-4 h-4" />
      </Button>
    </template>
  </ListToolbar>
</template>
