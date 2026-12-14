<script setup lang="ts">
/**
 * The Product Catalog's overview cards: malts, hops, yeasts, matched, total.
 * Each card is also a shortcut to a filter.
 *
 * Extracted from pages/products/index.vue (#66). Presentational: the counts
 * come from the server (`GET /supplier-products/stats`, #705), so they are
 * the whole catalogue's (or the selected supplier's), not the first page's;
 * a click is an emit the page turns into a filter.
 *
 * A card counts what its filter lists (#528): the server counts categories
 * by family, as the category filter takes them, so a "malt" product is in
 * the Malts count and in the list the card opens.
 *
 * The tiles are the shared list-page stat tiles (#122).
 */
import { computed } from 'vue'
import ListStatCard from '@/components/list/ListStatCard.vue'
import { PRODUCT_MALT_CATEGORY } from '@/composables/productCatalog'
import type { ProductCatalogStats } from '~/composables/useSupplierProducts'

const props = defineProps<{
  /** Null until the counts arrive. */
  stats: ProductCatalogStats | null
}>()

const counts = computed(() => {
  const categories = props.stats?.categories ?? {}
  return {
    malts: categories[PRODUCT_MALT_CATEGORY] ?? 0,
    hops: categories.hop ?? 0,
    yeasts: categories.yeast ?? 0,
    matched: props.stats?.matched ?? 0,
    total: props.stats?.total ?? 0,
  }
})

const emit = defineEmits<{
  'filter-category': [category: string]
  'filter-match-status': [status: string]
  'clear-filters': []
}>()
</script>

<template>
  <div class="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
    <ListStatCard label="Malts" :value="counts.malts" icon="lucide:wheat" interactive
      tone="bg-amber-100 text-amber-600 dark:bg-amber-900/30 dark:text-amber-400"
      @select="emit('filter-category', PRODUCT_MALT_CATEGORY)" />
    <ListStatCard label="Hops" :value="counts.hops" icon="lucide:hop" interactive
      tone="bg-green-100 text-green-600 dark:bg-green-900/30 dark:text-green-400"
      @select="emit('filter-category', 'hop')" />
    <ListStatCard label="Yeasts" :value="counts.yeasts" icon="lucide:circle-dot" interactive
      tone="bg-purple-100 text-purple-600 dark:bg-purple-900/30 dark:text-purple-400"
      @select="emit('filter-category', 'yeast')" />
    <ListStatCard label="Matched" :value="counts.matched" icon="lucide:check-circle" interactive
      tone="bg-green-100 text-green-600 dark:bg-green-900/30 dark:text-green-400"
      @select="emit('filter-match-status', 'matched')" />
    <ListStatCard label="Total Products" :value="counts.total" icon="lucide:database" interactive
      @select="emit('clear-filters')" />
  </div>
</template>
