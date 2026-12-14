<script setup lang="ts">
/**
 * The floating bar shown while styles are selected: Export Selected and
 * Clear. Extracted from pages/beer-styles/index.vue (#66).
 */
import { Button } from '@/components/ui/button'

defineProps<{ count: number }>()
const emit = defineEmits<{ export: []; clear: [] }>()
</script>

<template>
  <div class="fixed bottom-6 left-1/2 -translate-x-1/2 z-50 bg-background border rounded-lg shadow-lg p-4 flex items-center gap-4">
    <span class="text-sm font-medium">{{ count }} selected</span>
    <Button variant="outline" size="sm" @click="emit('export')">
      <Icon name="lucide:download" class="w-4 h-4 mr-2" />
      Export Selected
    </Button>
    <Button variant="ghost" size="sm" @click="emit('clear')">
      <Icon name="lucide:x" class="w-4 h-4 mr-2" />
      Clear
    </Button>
  </div>
</template>
