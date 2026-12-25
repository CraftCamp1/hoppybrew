<script setup lang="ts">
/**
 * The shared scaffold of the list/index pages (#122).
 *
 * One layout for every collection page: the header (title, count, primary
 * action), optional notices and stats, the search/filter bar, and then exactly
 * one of
 *
 *   loading  ->  a spinner announced to screen readers
 *   error    ->  a destructive alert
 *   empty    ->  "No <things> yet" with the page's first-item action
 *   no match ->  "No <things> match" with a Clear filters button
 *   results  ->  the default slot (table, cards, grid)
 *
 * so the pages stop re-implementing (and drifting on) the same four states.
 * The page keeps its own data, filtering and markup for the results; this
 * component only decides which state shows and how it looks.
 *
 * Slots: `header` (replaces the default header), `actions` (header buttons), `notices` (banners under the header),
 * `stats` (shown once loaded), `toolbar` (usually a `ListToolbar`),
 * `error-action` (e.g. Try Again, inside the error), `empty-action`, default
 * (the results), `dialogs` (always rendered).
 */
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import ListEmptyState from './ListEmptyState.vue'
import ListPageHeader from './ListPageHeader.vue'
import { tx } from '@/lib/translate'

withDefaults(
  defineProps<{
    /** Not needed when the `header` slot is used. */
    title?: string
    icon?: string
    description?: string
    count?: string
    loading?: boolean
    loadingLabel?: string
    /** A message shows the error state instead of the results. */
    error?: string | null
    /** The collection has nothing in it at all. */
    empty?: boolean
    /** There is something, but the filters hide all of it. */
    noMatches?: boolean
    emptyIcon?: string
    emptyTitle?: string
    emptyDescription?: string
    noMatchesTitle?: string
    noMatchesDescription?: string
  }>(),
  {
    title: '',
    icon: undefined,
    description: undefined,
    count: undefined,
    loading: false,
    loadingLabel: tx('Loading…'),
    error: null,
    empty: false,
    noMatches: false,
    emptyIcon: 'lucide:inbox',
    emptyTitle: tx('Nothing here yet'),
    emptyDescription: undefined,
    noMatchesTitle: tx('Nothing matches'),
    noMatchesDescription: tx('Try a different search or clear the filters.'),
  }
)
const emit = defineEmits<{ 'clear-filters': [] }>()
</script>

<template>
  <div class="w-full space-y-6 py-6" data-testid="list-page">
    <!-- A page whose header is its own component (built on ListPageHeader)
         passes it in the `header` slot instead of title/count/actions. -->
    <slot name="header">
      <ListPageHeader :title="title" :icon="icon" :description="description" :count="count">
        <template v-if="$slots.meta" #meta><slot name="meta" /></template>
        <template v-if="$slots.actions" #actions><slot name="actions" /></template>
      </ListPageHeader>
    </slot>

    <slot name="notices" />

    <slot v-if="!loading && !error" name="stats" />

    <slot name="toolbar" />

    <div
      v-if="loading"
      role="status"
      aria-live="polite"
      class="flex items-center justify-center py-12"
      data-testid="list-loading"
    >
      <Icon name="lucide:loader-2" class="h-8 w-8 animate-spin text-muted-foreground" aria-hidden="true" />
      <span class="sr-only">{{ loadingLabel }}</span>
    </div>

    <Alert v-else-if="error" variant="destructive" data-testid="list-error">
      <Icon name="lucide:alert-circle" class="h-4 w-4" aria-hidden="true" />
      <AlertTitle>Error</AlertTitle>
      <AlertDescription>{{ error }}</AlertDescription>
      <div v-if="$slots['error-action']" class="mt-3">
        <slot name="error-action" />
      </div>
    </Alert>

    <ListEmptyState
      v-else-if="empty"
      :icon="emptyIcon"
      :title="emptyTitle"
      :description="emptyDescription"
      data-testid="list-empty"
    >
      <template v-if="$slots['empty-action']" #default>
        <slot name="empty-action" />
      </template>
    </ListEmptyState>

    <ListEmptyState
      v-else-if="noMatches"
      icon="lucide:search-x"
      :title="noMatchesTitle"
      :description="noMatchesDescription"
      data-testid="list-no-matches"
    >
      <Button variant="outline" data-testid="list-clear-filters" @click="emit('clear-filters')">
        Clear filters
      </Button>
    </ListEmptyState>

    <slot v-else />

    <slot name="dialogs" />
  </div>
</template>
