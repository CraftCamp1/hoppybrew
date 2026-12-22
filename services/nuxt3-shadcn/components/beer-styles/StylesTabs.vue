<script setup lang="ts">
/** The two ways into the Styles page: the whole list, or the questions of "Find by taste". */
import { tasteLink } from '@/composables/useStyleTaste'

defineProps<{ taste: boolean }>()
const TAB = 'inline-flex min-h-10 items-center gap-2 border-b-2 px-3 text-sm font-medium transition-colors'
const NOW = 'border-primary text-foreground'
const OTHER = 'border-transparent text-muted-foreground hover:text-foreground'
</script>

<template>
  <nav class="flex gap-1 border-b" aria-label="Styles" data-testid="styles-tabs">
    <NuxtLink to="/beer-styles" :class="[TAB, taste ? OTHER : NOW]" :aria-current="taste ? undefined : 'page'">
      <Icon name="lucide:list" class="h-4 w-4" aria-hidden="true" />
      All styles
    </NuxtLink>
    <NuxtLink :to="tasteLink()" :class="[TAB, taste ? NOW : OTHER]" :aria-current="taste ? 'page' : undefined">
      <Icon name="lucide:compass" class="h-4 w-4" aria-hidden="true" />
      Find by taste
    </NuxtLink>
  </nav>
</template>
