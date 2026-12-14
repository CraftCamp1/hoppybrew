<script setup lang="ts">
/**
 * Previous / next through the Product Catalog's pages (#705).
 *
 * The server pages the catalogue (about 8,000 products), so the table, the
 * grid and the grouped view each show one page and this bar under it says
 * which part of the whole that is. Presentational: the page owns `page`
 * (counted from 0) and reloads when it changes. Big buttons, one row, so it
 * works with a thumb on a phone.
 */
import { computed } from 'vue'
import { Button } from '@/components/ui/button'

const props = defineProps<{
  /** The page shown, counted from 0. */
  page: number
  pageSize: number
  /** Everything the filters leave, on all pages. */
  total: number
  loading?: boolean
  /** What one item is called: "product", "group". */
  noun?: string
}>()

const emit = defineEmits<{ 'update:page': [page: number] }>()

const pageCount = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)))
const first = computed(() => (props.total === 0 ? 0 : props.page * props.pageSize + 1))
const last = computed(() => Math.min(props.total, (props.page + 1) * props.pageSize))
const nouns = computed(() => {
  const one = props.noun ?? 'product'
  return props.total === 1 ? one : `${one}s`
})

const go = (page: number) => {
  const target = Math.min(Math.max(page, 0), pageCount.value - 1)
  if (target !== props.page) emit('update:page', target)
}
</script>

<template>
  <nav
    v-if="total > pageSize"
    class="flex items-center justify-between gap-2 pt-4"
    aria-label="Pages"
    data-testid="product-pager"
  >
    <Button
      variant="outline"
      :disabled="loading || page <= 0"
      aria-label="Previous page"
      @click="go(page - 1)"
    >
      <Icon name="lucide:chevron-left" class="w-4 h-4 sm:mr-1" />
      <span class="hidden sm:inline">Previous</span>
    </Button>
    <p class="text-sm text-muted-foreground text-center" aria-live="polite" data-testid="product-pager-range">
      {{ first }}–{{ last }} of {{ total }} {{ nouns }}
      <span class="hidden sm:inline">· page {{ page + 1 }} of {{ pageCount }}</span>
    </p>
    <Button
      variant="outline"
      :disabled="loading || page >= pageCount - 1"
      aria-label="Next page"
      @click="go(page + 1)"
    >
      <span class="hidden sm:inline">Next</span>
      <Icon name="lucide:chevron-right" class="w-4 h-4 sm:ml-1" />
    </Button>
  </nav>
</template>
