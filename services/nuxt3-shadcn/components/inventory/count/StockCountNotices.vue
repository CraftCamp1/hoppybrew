<script setup lang="ts">
/**
 * The notes above the stock count's list: a viewer cannot save, items of a
 * resumed count that are gone, and a browser that will not keep the draft.
 * Extracted from pages/inventory/count.vue (#66).
 */
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'

defineProps<{ readOnly: boolean; dropped: number; draftStored: boolean }>()
</script>

<template>
  <Alert v-if="readOnly" class="mb-3" data-testid="count-read-only">
    <Icon name="lucide:triangle-alert" class="h-4 w-4" />
    <AlertTitle>Read-only account</AlertTitle>
    <AlertDescription>You can look at the list, but a viewer cannot save a stock count.</AlertDescription>
  </Alert>
  <Alert v-if="dropped > 0" class="mb-3" data-testid="count-dropped">
    <Icon name="lucide:triangle-alert" class="h-4 w-4" />
    <AlertDescription>{{ dropped === 1 ? '1 counted item is no longer in the inventory and was left out of this count.' : `${dropped} counted items are no longer in the inventory and were left out of this count.` }}</AlertDescription>
  </Alert>
  <Alert v-if="!draftStored" class="mb-3" variant="destructive">
    <Icon name="lucide:triangle-alert" class="h-4 w-4" />
    <AlertDescription>This browser will not keep the count if the page closes. Save before you leave.</AlertDescription>
  </Alert>
</template>
