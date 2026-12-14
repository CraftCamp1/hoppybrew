<script setup lang="ts">
/**
 * What the stock count shows when no row is on screen: no items at all,
 * everything counted, or nothing matching (with Add for what was searched).
 * Extracted from pages/inventory/count.vue (#66).
 */
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'

defineProps<{ noItems: boolean; allCounted: boolean; search: string }>()
const emit = defineEmits<{ add: [name: string] }>()
</script>

<template>
  <Card class="mt-4 text-center" data-testid="count-empty">
    <CardContent class="space-y-3 py-8">
      <template v-if="noItems">
        <p class="font-medium">There are no stock items yet.</p>
        <p class="text-sm text-muted-foreground">Add what is on the shelf and count it here.</p>
      </template>
      <template v-else-if="allCounted">
        <Icon name="lucide:circle-check" class="mx-auto h-8 w-8 text-green-600 dark:text-green-400" />
        <p class="font-medium">Everything is counted.</p>
      </template>
      <template v-else>
        <p class="font-medium">Nothing matches.</p>
        <p class="text-sm text-muted-foreground">Change the search or the filters, or add it as a new item.</p>
        <Button v-if="search.trim()" variant="outline" class="h-11 max-w-full whitespace-normal" @click="emit('add', search)">
          <Icon name="lucide:plus" class="mr-2 h-4 w-4 shrink-0" />
          Add “{{ search.trim() }}”
        </Button>
      </template>
    </CardContent>
  </Card>
</template>
