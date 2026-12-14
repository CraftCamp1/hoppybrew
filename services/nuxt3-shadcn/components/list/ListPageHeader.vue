<script setup lang="ts">
/**
 * The title row of a list page (#122): icon and title, an optional line of
 * description, the "N of M things" count, and the page's own actions on the
 * right. Stacks on a phone, actions under the title.
 */
defineProps<{
  title: string
  /** An iconify name, drawn in the primary colour before the title. */
  icon?: string
  description?: string
  /** Pre-worded, e.g. "4 of 12 recipes"; the page knows its own nouns. */
  count?: string
}>()
</script>

<template>
  <header
    class="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between"
    data-testid="list-page-header"
  >
    <div class="min-w-0">
      <h1 class="flex items-center gap-2 text-2xl font-bold tracking-tight">
        <Icon v-if="icon" :name="icon" class="h-6 w-6 shrink-0 text-primary" aria-hidden="true" />
        <span class="min-w-0 break-words">{{ title }}</span>
      </h1>
      <p v-if="description" class="text-muted-foreground">{{ description }}</p>
      <p v-if="count" class="text-sm text-muted-foreground" data-testid="list-page-count">
        {{ count }}
      </p>
      <slot name="meta" />
    </div>
    <div
      v-if="$slots.actions"
      class="flex flex-wrap items-center gap-2 sm:justify-end"
      data-testid="list-page-actions"
    >
      <slot name="actions" />
    </div>
  </header>
</template>
