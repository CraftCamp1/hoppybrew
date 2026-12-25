<script setup lang="ts">
/**
 * The search-and-filter bar of a list page (#122).
 *
 * A search box (left out when the page has no `search` model bound), then the
 * page's filters (default slot), then trailing controls such as sort order and
 * the view toggle (`end` slot). On a phone the search takes the full width and
 * the filters sit two to a row, so a select never squeezes down to "All…".
 * Pages give their selects `w-full sm:w-[…]`.
 */
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { tx } from '@/lib/translate'

const props = withDefaults(
  defineProps<{
    placeholder?: string
    /** Accessible name of the search box; defaults to the placeholder. */
    searchLabel?: string
    /** Hide the search box (a page that only filters). */
    searchable?: boolean
  }>(),
  { placeholder: tx('Search…'), searchLabel: undefined, searchable: true }
)
const search = defineModel<string>('search', { default: '' })
</script>

<template>
  <Card data-testid="list-toolbar">
    <CardContent class="p-4">
      <div class="flex flex-col gap-3 md:flex-row md:flex-wrap md:items-center">
        <div v-if="props.searchable" class="relative w-full md:min-w-[200px] md:flex-1">
          <Icon
            name="lucide:search"
            class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            v-model="search"
            type="search"
            :placeholder="props.placeholder"
            :aria-label="props.searchLabel || props.placeholder"
            class="pl-10"
            data-testid="list-search"
          />
        </div>
        <div
          v-if="$slots.default"
          class="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap sm:items-center"
          data-testid="list-filters"
        >
          <slot />
        </div>
        <div v-if="$slots.end" class="flex flex-wrap items-center gap-2 md:ml-auto">
          <slot name="end" />
        </div>
      </div>
    </CardContent>
  </Card>
</template>
