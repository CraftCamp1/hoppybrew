<script setup lang="ts">
/**
 * The floating bar the Product Catalog shows while products are selected.
 *
 * Extracted from pages/products/index.vue (#66). Presentational: each button
 * is an emit; the page decides whether to show the bar.
 */
import { Button } from '@/components/ui/button'

defineProps<{
  /** How many products are selected. */
  count: number
  /** A viewer: only export is offered; the API refuses the rest (#767). */
  readOnly?: boolean
}>()

const emit = defineEmits<{
  'add-to-shopping-list': []
  'export-selected': []
  'delete-selected': []
  clear: []
}>()
</script>

<template>
  <div
    class="fixed bottom-6 left-1/2 -translate-x-1/2 z-50 bg-background border rounded-lg shadow-lg p-4 flex items-center gap-4">
    <span class="text-sm font-medium">{{ count }} selected</span>
    <Button v-if="!readOnly" variant="default" size="sm" @click="emit('add-to-shopping-list')">
      <Icon name="lucide:shopping-cart" class="w-4 h-4 mr-2" />
      Add to Shopping List
    </Button>
    <Button variant="outline" size="sm" @click="emit('export-selected')">
      <Icon name="lucide:download" class="w-4 h-4 mr-2" />
      Export Selected
    </Button>
    <Button v-if="!readOnly" variant="destructive" size="sm" @click="emit('delete-selected')">
      <Icon name="lucide:trash-2" class="w-4 h-4 mr-2" />
      Delete Selected
    </Button>
    <Button variant="ghost" size="sm" @click="emit('clear')">
      <Icon name="lucide:x" class="w-4 h-4 mr-2" />
      Clear
    </Button>
  </div>
</template>
