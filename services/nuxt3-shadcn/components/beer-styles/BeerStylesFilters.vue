<script setup lang="ts">
/**
 * The style list's filter card: search, beverage (while the list holds more
 * than one), source, category, sort, the grid/table/chart switch and Clear. Extracted from pages/beer-styles/index.vue
 * (#66); each control is a `v-model` on the page's state. Built on the shared
 * list-page toolbar (#122).
 */
import { Button } from '@/components/ui/button'
import ListToolbar from '@/components/list/ListToolbar.vue'
import ListViewToggle from '@/components/list/ListViewToggle.vue'
import { STYLE_VIEWS } from '@/components/list/listViewOptions'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import type { BeerStyleSortKey } from '@/composables/beerStyleList'
import type { BeverageTypeChoice, BeverageTypeOption } from '@/composables/useBeverageTypeFilter'
import type { StyleGuidelineSource } from '~/types/beer-style'

withDefaults(
  defineProps<{
    sources: StyleGuidelineSource[]
    categories: string[]
    /** The drinks the list holds; the filter shows only with more than one. */
    beverageOptions?: BeverageTypeOption[]
    showBeverage?: boolean
  }>(),
  { beverageOptions: () => [], showBeverage: false }
)
const search = defineModel<string>('search', { required: true })
const beverage = defineModel<BeverageTypeChoice>('beverage', { default: 'all' })
const source = defineModel<number | string | 'all'>('source', { required: true })
const category = defineModel<string | 'all'>('category', { required: true })
const sortBy = defineModel<BeerStyleSortKey>('sortBy', { required: true })
const viewMode = defineModel<'grid' | 'table' | 'chart'>('viewMode', { required: true })
const emit = defineEmits<{ clear: [] }>()
</script>

<template>
  <!-- The shared list-page search/filter bar (#122) -->
  <ListToolbar v-model:search="search" placeholder="Search styles...">
    <!-- Beverage filter: only while the list holds more than one beverage,
         the same control as on the recipe and batch lists -->
    <Select v-if="showBeverage" v-model="beverage">
      <SelectTrigger class="w-full sm:w-[140px]" aria-label="Beverage" data-testid="beverage-type-filter">
        <SelectValue placeholder="Beverage" />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="all">All beverages</SelectItem>
        <SelectItem v-for="option in beverageOptions" :key="option.value" :value="option.value">
          {{ option.label }}
        </SelectItem>
      </SelectContent>
    </Select>

    <!-- Source filter -->
    <Select v-model="source">
      <SelectTrigger class="w-full sm:w-[150px]" aria-label="Source">
        <SelectValue placeholder="Source" />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="all">All Sources</SelectItem>
        <SelectItem v-for="s in sources" :key="s.id" :value="s.id">
          {{ s.abbreviation || s.name }}
        </SelectItem>
      </SelectContent>
    </Select>

    <!-- Category filter -->
    <Select v-model="category">
      <SelectTrigger class="w-full sm:w-[160px]" aria-label="Category">
        <SelectValue placeholder="Category" />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="all">All Categories</SelectItem>
        <SelectItem v-for="cat in categories" :key="cat" :value="cat">
          {{ cat }}
        </SelectItem>
      </SelectContent>
    </Select>

    <!-- Sort by -->
    <Select v-model="sortBy">
      <SelectTrigger class="w-full sm:w-[120px]" aria-label="Sort by">
        <SelectValue placeholder="Sort" />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="name">Name</SelectItem>
        <SelectItem value="abv">ABV</SelectItem>
        <SelectItem value="ibu">IBU</SelectItem>
        <SelectItem value="color">Color</SelectItem>
      </SelectContent>
    </Select>

    <template #end>
      <ListViewToggle v-model="viewMode" :options="STYLE_VIEWS" />

      <!-- Clear filters -->
      <Button v-if="search || source !== 'all' || category !== 'all' || beverage !== 'all'" variant="ghost" size="sm" @click="emit('clear')">
        <Icon name="lucide:x" class="w-4 h-4 mr-1" />
        Clear
      </Button>
    </template>
  </ListToolbar>
</template>
