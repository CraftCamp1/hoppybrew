<script setup lang="ts">
/**
 * The category tree on a phone (#711): a button that says where you are
 * ("Kegging › Couplers"), opening the tree in a sheet from the bottom. A
 * choice closes the sheet; the cross beside the button goes back to all.
 *
 * Hidden from `xl` up, where the page shows the tree beside the list (from
 * `lg` it squeezed the list, #787).
 */
import { computed, ref } from 'vue'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import ProductCategoryTree from '@/components/products/ProductCategoryTree.vue'
import type { ProductTaxonomy } from '~/composables/useSupplierProducts'
import { categoryLabel, indexTaxonomy, subcategoryLabel } from '~/composables/productTaxonomy'
import { tx } from '@/lib/translate'

const props = defineProps<{
  taxonomy?: ProductTaxonomy | null
  group: string
  subcategory: string
}>()

const emit = defineEmits<{
  select: [group: string, subcategory: string]
}>()

const open = ref(false)

const where = computed(() => {
  if (props.group === 'all') return tx('All categories')
  const index = indexTaxonomy(props.taxonomy)
  const top = categoryLabel(index, props.group)
  return props.subcategory === 'all' ? top : `${top} › ${subcategoryLabel(index, props.subcategory)}`
})

function choose(group: string, subcategory: string) {
  emit('select', group, subcategory)
  open.value = false
}
</script>

<template>
  <div class="flex items-center gap-2 xl:hidden" data-testid="product-category-sheet">
    <Button variant="outline" class="min-w-0 flex-1 justify-start sm:flex-none" @click="open = true">
      <Icon name="lucide:list-tree" class="mr-2 h-4 w-4 shrink-0" aria-hidden="true" />
      <span class="truncate" data-testid="product-category-where">{{ where }}</span>
    </Button>
    <Button
      v-if="group !== 'all'" variant="ghost" size="icon" aria-label="Show all categories"
      @click="emit('select', 'all', 'all')">
      <Icon name="lucide:x" class="h-4 w-4" />
    </Button>

    <Dialog :open="open" @update:open="(value) => (open = value)">
      <DialogContent class="sm:max-h-[85vh] sm:max-w-md sm:overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Categories</DialogTitle>
          <DialogDescription>How many products each has under the other filters.</DialogDescription>
        </DialogHeader>
        <ProductCategoryTree
          :taxonomy="taxonomy" :group="group" :subcategory="subcategory"
          @select="choose" />
      </DialogContent>
    </Dialog>
  </div>
</template>
