<script setup lang="ts">
/** One answer on the way: a large link, marked when it is the chosen one. */
import type { tasteLink } from '@/composables/useStyleTaste'

defineProps<{ to: ReturnType<typeof tasteLink>; chosen: boolean }>()
</script>

<template>
  <NuxtLink
    :to="to"
    class="flex min-h-14 rounded-lg border p-3 text-card-foreground transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    :class="chosen ? 'border-primary bg-primary/10' : 'bg-card hover:bg-accent'"
    :aria-current="chosen ? 'true' : undefined"
  >
    <slot />
  </NuxtLink>
</template>
