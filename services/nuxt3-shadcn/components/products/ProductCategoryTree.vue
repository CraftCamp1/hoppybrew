<script setup lang="ts">
/**
 * Our product category tree (#711), like a shop's: the top categories with
 * how many products each has under the other filters, and the chosen one
 * open to its subcategories. Choosing is an emit; the page keeps the choice.
 *
 * On a wide screen (from `xl`) the page shows it beside the list; below
 * that it is inside ProductCategorySheet.
 */
import { computed } from 'vue'
import type { ProductTaxonomy, ProductTaxonomyCategory } from '~/composables/useSupplierProducts'
import { humanizeTaxonomyKey } from '~/composables/productTaxonomy'

const props = defineProps<{
  taxonomy?: ProductTaxonomy | null
  /** 'all', or the chosen top category's key. */
  group: string
  /** 'all', or the chosen subcategory's key. */
  subcategory: string
}>()

const emit = defineEmits<{
  select: [group: string, subcategory: string]
}>()

/**
 * The tree's categories, with the chosen one kept even when the other
 * filters leave it empty (it is then shown with 0, so it can be left).
 */
const categories = computed<ProductTaxonomyCategory[]>(() => {
  const list = [...(props.taxonomy?.categories ?? [])]
  if (props.group !== 'all' && !list.some((c) => c.key === props.group)) {
    list.push({ key: props.group, label: humanizeTaxonomyKey(props.group), count: 0, subcategories: [] })
  }
  return list
})

/**
 * "All products": every product the list shows with no category chosen
 * (#787), counted by the server. Not the categories' sum, which leaves out
 * products that have none yet; that is only for an older server.
 */
const allCount = computed(() =>
  props.taxonomy?.total ?? (props.taxonomy?.categories ?? []).reduce((sum, c) => sum + c.count, 0))

const row = 'flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm transition-colors hover:bg-muted pointer-coarse:min-h-10'
const activeRow = 'bg-primary/10 font-medium text-primary hover:bg-primary/15'
</script>

<template>
  <nav aria-label="Product categories" data-testid="product-category-tree">
    <button
      type="button" :class="[row, group === 'all' && activeRow]"
      :aria-current="group === 'all' ? 'true' : undefined" @click="emit('select', 'all', 'all')">
      <Icon name="lucide:layout-grid" class="h-4 w-4 shrink-0" aria-hidden="true" />
      <span class="min-w-0 flex-1 truncate">All products</span>
      <span class="text-xs tabular-nums text-muted-foreground">{{ allCount }}</span>
    </button>
    <ul class="mt-1 space-y-0.5">
      <li v-for="c in categories" :key="c.key" :data-category="c.key">
        <button
          type="button" :class="[row, group === c.key && subcategory === 'all' && activeRow]"
          :aria-expanded="group === c.key" :aria-current="group === c.key && subcategory === 'all' ? 'true' : undefined"
          @click="emit('select', c.key, 'all')">
          <Icon
            :name="group === c.key ? 'lucide:chevron-down' : 'lucide:chevron-right'"
            class="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
          <span class="min-w-0 flex-1 truncate">{{ c.label }}</span>
          <span class="text-xs tabular-nums text-muted-foreground">{{ c.count }}</span>
        </button>
        <ul v-if="group === c.key && c.subcategories.length" class="mb-1 ml-4 space-y-0.5 border-l pl-2">
          <li v-for="s in c.subcategories" :key="s.key" :data-subcategory="s.key">
            <button
              type="button" :class="[row, subcategory === s.key && activeRow]"
              :aria-current="subcategory === s.key ? 'true' : undefined" @click="emit('select', c.key, s.key)">
              <span class="min-w-0 flex-1 truncate">{{ s.label }}</span>
              <span class="text-xs tabular-nums text-muted-foreground">{{ s.count }}</span>
            </button>
          </li>
        </ul>
      </li>
    </ul>
  </nav>
</template>
