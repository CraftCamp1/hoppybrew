<script setup lang="ts">
/**
 * Manage Inventory's title and its three buttons.
 *
 * Extracted from pages/inventory/manage.vue (#66); the buttons are events, so
 * the page keeps the routing. Laid out by the shared list-page header (#122).
 */
import { Button } from '@/components/ui/button'
import ListPageHeader from '@/components/list/ListPageHeader.vue'

const emit = defineEmits<{
  'count-stock': []
  'shopping-list': []
  'add-item': []
}>()
</script>

<template>
  <ListPageHeader
    title="Inventory Management"
    icon="lucide:package"
    description="Track inventory with transaction-based ledger"
  >
    <template #actions>
      <Button variant="outline" data-testid="count-stock" @click="emit('count-stock')">
        <Icon name="lucide:clipboard-check" class="w-4 h-4 mr-2" />
        Count stock
      </Button>
      <Button variant="outline" @click="emit('shopping-list')">
        <Icon name="lucide:shopping-cart" class="w-4 h-4 mr-2" />
        Shopping List
      </Button>
      <Button @click="emit('add-item')">
        <Icon name="lucide:plus" class="w-4 h-4 mr-2" />
        Add Inventory Item
      </Button>
    </template>
  </ListPageHeader>
</template>
