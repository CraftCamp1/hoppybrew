<script setup lang="ts">
/**
 * Search, filters and sort for the video list (#560).
 *
 * Presentational: it emits a whole new `VideoFilters` (through `withChange`,
 * so any change but the page goes back to page 1) and the page writes it to
 * the URL. Typing in the search box is debounced, so the URL and the request
 * follow the words, not every key.
 *
 * Native `<select>`s on purpose: on a phone they open the system picker,
 * which is the control a thumb already knows, and a select with an "Any"
 * option is something the Radix select cannot express (it refuses ''). On a
 * phone the less used filters fold away behind "Filters".
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { Icon } from '#components'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import type { VideoSection } from '@/composables/useVideoLibrary'
import {
  DEFAULT_FILTERS,
  DURATION_OPTIONS,
  SORT_OPTIONS,
  STATUS_OPTIONS,
  hasActiveFilters,
  withChange,
  type VideoFilters,
} from '@/composables/videoLibraryQuery'

const SEARCH_DEBOUNCE_MS = 350

const props = defineProps<{
  filters: VideoFilters
  sections: VideoSection[]
  favouriteCount: number
  watchLaterCount: number
}>()

const emit = defineEmits<{ change: [filters: VideoFilters] }>()

const search = ref(props.filters.q)
const open = ref(false)
let timer: ReturnType<typeof setTimeout> | null = null

watch(
  () => props.filters.q,
  (q) => {
    if (q !== search.value.trim()) search.value = q
  }
)

const change = (patch: Partial<VideoFilters>) => emit('change', withChange(props.filters, patch))

const onSearch = () => {
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => change({ q: search.value.trim() }), SEARCH_DEBOUNCE_MS)
}
const searchNow = () => {
  if (timer) clearTimeout(timer)
  change({ q: search.value.trim() })
}
onBeforeUnmount(() => {
  if (timer) clearTimeout(timer)
})

const extraCount = computed(
  () =>
    [props.filters.section, props.filters.status, props.filters.duration, props.filters.from, props.filters.to].filter(Boolean)
      .length
)
const active = computed(() => hasActiveFilters(props.filters))

const clearAll = () => {
  search.value = ''
  emit('change', { ...DEFAULT_FILTERS, sort: props.filters.sort })
}

const selectClass =
  'flex h-10 w-full min-w-0 rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2'
const chipClass = (on: boolean) =>
  `inline-flex h-9 items-center gap-1.5 rounded-full border px-3 text-sm transition-colors ${
    on ? 'border-primary bg-primary text-primary-foreground' : 'hover:bg-accent'
  }`
const value = (event: Event) => (event.target as HTMLInputElement | HTMLSelectElement).value
</script>

<template>
  <div class="space-y-3" data-testid="video-filter-bar">
    <form class="relative" role="search" @submit.prevent="searchNow">
      <Icon name="lucide:search" class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
      <Input
        v-model="search"
        type="search"
        class="pl-9"
        placeholder="Search titles, descriptions and tags"
        aria-label="Search videos"
        data-testid="video-search"
        @input="onSearch"
      />
    </form>

    <div class="flex flex-wrap items-center gap-2">
      <button type="button" :class="chipClass(filters.favourite)" :aria-pressed="filters.favourite" @click="change({ favourite: !filters.favourite })">
        <Icon name="lucide:heart" class="h-4 w-4" />
        Favourites <span class="tabular-nums opacity-80">{{ favouriteCount }}</span>
      </button>
      <button type="button" :class="chipClass(filters.watchLater)" :aria-pressed="filters.watchLater" @click="change({ watchLater: !filters.watchLater })">
        <Icon name="lucide:clock" class="h-4 w-4" />
        Watch later <span class="tabular-nums opacity-80">{{ watchLaterCount }}</span>
      </button>
      <button
        type="button"
        class="sm:hidden"
        :class="chipClass(open)"
        :aria-expanded="open"
        aria-controls="video-more-filters"
        @click="open = !open"
      >
        <Icon name="lucide:sliders-horizontal" class="h-4 w-4" />
        Filters<span v-if="extraCount" class="tabular-nums"> ({{ extraCount }})</span>
      </button>
      <Button v-if="active" variant="ghost" size="sm" class="h-9" @click="clearAll">
        <Icon name="lucide:x" class="mr-1 h-4 w-4" />
        Clear
      </Button>
    </div>

    <div
      id="video-more-filters"
      class="grid-cols-2 gap-2 sm:grid sm:grid-cols-3 lg:grid-cols-6"
      :class="open ? 'grid' : 'hidden'"
    >
      <label class="col-span-2 min-w-0 space-y-1 text-xs font-medium sm:col-span-1">
        <span>Section</span>
        <select :class="selectClass" :value="filters.section" data-testid="video-filter-section" @change="change({ section: value($event) })">
          <option value="">All sections</option>
          <option v-for="section in sections" :key="section.key" :value="section.key">{{ section.title }}</option>
        </select>
      </label>
      <label class="min-w-0 space-y-1 text-xs font-medium">
        <span>Status</span>
        <select :class="selectClass" :value="filters.status" data-testid="video-filter-status" @change="change({ status: value($event) as VideoFilters['status'] })">
          <option value="">Any</option>
          <option v-for="option in STATUS_OPTIONS" :key="option.value" :value="option.value">{{ option.label }}</option>
        </select>
      </label>
      <label class="min-w-0 space-y-1 text-xs font-medium">
        <span>Length</span>
        <select :class="selectClass" :value="filters.duration" data-testid="video-filter-duration" @change="change({ duration: value($event) as VideoFilters['duration'] })">
          <option value="">Any</option>
          <option v-for="option in DURATION_OPTIONS" :key="option.value" :value="option.value">{{ option.label }}</option>
        </select>
      </label>
      <label class="min-w-0 space-y-1 text-xs font-medium">
        <span>Published from</span>
        <input type="date" :class="selectClass" :value="filters.from" :max="filters.to || undefined" @change="change({ from: value($event) })" />
      </label>
      <label class="min-w-0 space-y-1 text-xs font-medium">
        <span>Published to</span>
        <input type="date" :class="selectClass" :value="filters.to" :min="filters.from || undefined" @change="change({ to: value($event) })" />
      </label>
      <label class="col-span-2 min-w-0 space-y-1 text-xs font-medium sm:col-span-1">
        <span>Sort</span>
        <select
          :class="selectClass"
          :value="filters.sort"
          data-testid="video-sort"
          @change="change({ sort: value($event) as VideoFilters['sort'] })"
        >
          <option v-for="option in SORT_OPTIONS" :key="option.value" :value="option.value">{{ option.label }}</option>
        </select>
      </label>
    </div>
  </div>
</template>
