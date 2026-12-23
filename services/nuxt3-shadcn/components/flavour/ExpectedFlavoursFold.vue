<script setup lang="ts">
/**
 * "Expected flavours" as one folded row, for the pages that have no view
 * switch: Planning, the completed batch and the recipe. The slot is only
 * made, and its code only fetched, once it is opened.
 */
import { ref, useId } from 'vue'
import { Icon } from '#components'
import { Card } from '@/components/ui/card'

defineProps<{ hint: string }>()

const open = ref(false)
const id = useId()
</script>

<template>
  <Card data-testid="expected-flavours-fold">
    <h2>
      <button
        type="button"
        class="flex min-h-14 w-full items-center gap-3 rounded-lg px-4 py-3 text-left sm:px-6 hover:bg-muted/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        :aria-expanded="open"
        :aria-controls="id"
        @click="open = !open"
      >
        <Icon name="lucide:chart-pie" class="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
        <span class="min-w-0 flex-1">
          <span class="block font-semibold">Expected flavours</span>
          <span class="block text-sm text-muted-foreground">{{ hint }}</span>
        </span>
        <Icon name="lucide:chevron-down" class="h-4 w-4 shrink-0 transition-transform" :class="open ? 'rotate-180' : ''" aria-hidden="true" />
      </button>
    </h2>
    <div :id="id">
      <div v-if="open" class="border-t p-4 sm:p-6"><slot /></div>
    </div>
  </Card>
</template>
