<script setup lang="ts">
/**
 * The product view's header: Back, the title, and Add to List / Edit /
 * Delete. Extracted from pages/products/[id]/index.vue (#66).
 *
 * `ready` is false until the product has loaded: Add to List and Delete need
 * it, and Delete used to ask about "undefined" and send the DELETE (#591).
 *
 * Refresh details re-reads the product's page at the supplier. It is only
 * ever sent from here: opening the page sent it on every view (#681).
 */
import { Button } from '@/components/ui/button'

defineProps<{ ready: boolean; refreshing?: boolean }>()
const emit = defineEmits<{
  back: []
  'add-to-list': []
  'refresh-details': []
  edit: []
  delete: []
}>()
</script>

<template>
  <header class="flex flex-col gap-4 sm:flex-row sm:items-center justify-between mb-6">
    <div class="flex items-center gap-3">
      <Button variant="ghost" size="icon" @click="emit('back')">
        <Icon name="lucide:arrow-left" class="w-5 h-5" />
      </Button>
      <div>
        <h1 class="text-2xl font-bold tracking-tight">Product Details</h1>
        <p class="text-muted-foreground">View product information</p>
      </div>
    </div>
    <div class="flex flex-wrap gap-2">
      <Button variant="default" :disabled="!ready" @click="emit('add-to-list')">
        <Icon name="lucide:shopping-cart" class="w-4 h-4 mr-2" />
        Add to List
      </Button>
      <Button
        variant="outline" :disabled="!ready || refreshing"
        title="Read the image, description and package size again from the supplier's page"
        @click="emit('refresh-details')">
        <Icon name="lucide:refresh-cw" :class="['w-4 h-4 mr-2', refreshing && 'animate-spin']" />
        Refresh details
      </Button>
      <Button variant="outline" @click="emit('edit')">
        <Icon name="lucide:pencil" class="w-4 h-4 mr-2" />
        Edit
      </Button>
      <Button variant="destructive" :disabled="!ready" @click="emit('delete')">
        <Icon name="lucide:trash-2" class="w-4 h-4 mr-2" />
        Delete
      </Button>
    </div>
  </header>
</template>
