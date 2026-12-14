<script setup lang="ts">
/**
 * The one "nothing here" panel of the list pages (#122): an icon in a soft
 * circle, a title, a line of help and an optional action. Used both for an
 * empty collection ("No recipes yet") and for filters that hide everything
 * ("No recipes match").
 */
import { Card } from '@/components/ui/card'

withDefaults(
  defineProps<{
    title: string
    description?: string
    icon?: string
  }>(),
  { description: undefined, icon: 'lucide:inbox' }
)
</script>

<template>
  <Card class="px-6 py-12 text-center">
    <div class="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-muted">
      <Icon :name="icon" class="h-7 w-7 text-muted-foreground" aria-hidden="true" />
    </div>
    <h2 class="text-lg font-semibold">{{ title }}</h2>
    <p v-if="description" class="mx-auto mt-1 max-w-md text-sm text-muted-foreground">
      {{ description }}
    </p>
    <div v-if="$slots.default" class="mt-6 flex flex-wrap justify-center gap-2">
      <slot />
    </div>
  </Card>
</template>
