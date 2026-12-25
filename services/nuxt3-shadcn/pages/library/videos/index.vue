<script setup lang="ts">
/**
 * Library - Videos (#560).
 *
 * Brewing education from YouTube, organised like the channel: its playlists
 * are the sections. The David Heath Homebrew channel is the first one; an
 * admin adds the YouTube Data API key and syncs under "Library settings".
 *
 * Everything that narrows the list (search, section, status, favourites,
 * watch later, length, dates, sort, page) is in the URL; see
 * composables/useVideoBrowser.ts and composables/videoLibraryQuery.ts.
 */
import { formatDate } from '@/lib/dates'
import { computed, onMounted, ref } from 'vue'
import { Icon } from '#components'
import { Button } from '@/components/ui/button'
import ListPageHeader from '@/components/list/ListPageHeader.vue'
import VideoCard from '@/components/library/videos/VideoCard.vue'
import VideoFilterBar from '@/components/library/videos/VideoFilterBar.vue'
import VideoLibraryAdminDialog from '@/components/library/videos/VideoLibraryAdminDialog.vue'
import VideoLibraryEmpty from '@/components/library/videos/VideoLibraryEmpty.vue'
import VideoSectionList from '@/components/library/videos/VideoSectionList.vue'
import { useVideoBrowser } from '@/composables/useVideoBrowser'
import { hasActiveFilters, withChange } from '@/composables/videoLibraryQuery'
import { tx } from '@/lib/translate'

definePageMeta({
  layout: 'default',
})

const browser = useVideoBrowser()
const { filters, overview, items, total, pageCount, loadingOverview, loadingList, error } = browser
const { isAdmin, loaded, user, load: loadUser } = useCurrentUser()

// With auth off there is no signed-in user, and the admin endpoints are open.
const canAdmin = computed(() => isAdmin.value || (loaded.value && !user.value))
const settingsOpen = ref(false)

onMounted(() => {
  loadUser()
  browser.loadOverview()
})

const empty = computed(() => !loadingOverview.value && (!overview.value.configured || overview.value.total_videos === 0))
const syncing = computed(() => overview.value.sync.status === 'running')
const lastSynced = computed(() => {
  const when = overview.value.sync.finished_at
  return formatDate(when, { empty: '' })
})

const activeSection = computed(() => overview.value.sections.find((s) => s.key === filters.value.section))
const listTitle = computed(() => {
  if (filters.value.watchLater && !filters.value.section) return tx('Watch later')
  if (filters.value.favourite && !filters.value.section) return tx('Favourites')
  if (activeSection.value) return activeSection.value.title
  return hasActiveFilters(filters.value) ? tx('Matching videos') : tx('All videos')
})

const selectSection = (section: string) => {
  browser.setFilters(withChange(filters.value, { section }))
}
const goToPage = (page: number) => {
  browser.setFilters({ ...filters.value, page })
  if (typeof window !== 'undefined') {
    document.getElementById('video-list-heading')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
}
</script>

<template>
  <div class="mx-auto w-full max-w-7xl space-y-6 p-4 sm:p-6">
    <!-- The shared list-page header (#122) -->
    <ListPageHeader title="Videos" icon="lucide:play-circle">
      <template #meta>
        <p class="text-sm text-muted-foreground">
          Brewing education from YouTube, organised by playlist.
          <template v-if="lastSynced"> Updated {{ lastSynced }}.</template>
        </p>
      </template>
      <template v-if="canAdmin" #actions>
        <Button variant="outline" class="shrink-0" data-testid="video-library-settings" @click="settingsOpen = true">
          <Icon name="lucide:settings" class="mr-2 h-4 w-4" />
          Library settings
        </Button>
      </template>
    </ListPageHeader>

    <p v-if="error" class="rounded-md border border-destructive px-3 py-2 text-sm text-destructive" role="alert">{{ error }}</p>

    <p v-if="loadingOverview" class="text-sm text-muted-foreground">Loading the library...</p>

    <VideoLibraryEmpty
      v-else-if="empty"
      :configured="overview.configured"
      :is-admin="canAdmin"
      :syncing="syncing"
      @settings="settingsOpen = true"
    />

    <template v-else>
      <section v-if="overview.continue_watching.length" aria-labelledby="continue-heading" class="space-y-3">
        <h2 id="continue-heading" class="text-lg font-semibold">Continue watching</h2>
        <div class="-mx-4 flex gap-3 overflow-x-auto px-4 pb-2 sm:mx-0 sm:px-0">
          <VideoCard v-for="video in overview.continue_watching" :key="video.id" :video="video" compact />
        </div>
      </section>

      <VideoSectionList :sections="overview.sections" :active="filters.section" @select="selectSection" />

      <section aria-labelledby="video-list-heading" class="space-y-4">
        <div class="flex items-baseline justify-between gap-2">
          <h2 id="video-list-heading" class="min-w-0 break-words text-lg font-semibold">{{ listTitle }}</h2>
          <span class="shrink-0 text-sm tabular-nums text-muted-foreground" data-testid="video-total">
            {{ total }} video{{ total === 1 ? '' : 's' }}
          </span>
        </div>

        <VideoFilterBar
          :filters="filters"
          :sections="overview.sections"
          :favourite-count="overview.favourite_count"
          :watch-later-count="overview.watch_later_count"
          @change="browser.setFilters"
        />

        <div
          class="grid grid-cols-1 gap-x-4 gap-y-6 transition-opacity min-[480px]:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4"
          :class="loadingList ? 'opacity-60' : ''"
          data-testid="video-grid"
        >
          <VideoCard v-for="video in items" :key="video.id" :video="video" :section="filters.section || undefined" />
        </div>
        <p v-if="!loadingList && !items.length" class="py-8 text-center text-sm text-muted-foreground">
          No videos match. Try fewer filters.
        </p>

        <nav v-if="pageCount > 1" class="flex items-center justify-between gap-2" aria-label="Pages">
          <Button variant="outline" :disabled="filters.page <= 1" @click="goToPage(filters.page - 1)">
            <Icon name="lucide:chevron-left" class="mr-1 h-4 w-4" />
            Previous
          </Button>
          <span class="text-sm tabular-nums text-muted-foreground">Page {{ filters.page }} of {{ pageCount }}</span>
          <Button variant="outline" :disabled="filters.page >= pageCount" @click="goToPage(filters.page + 1)">
            Next
            <Icon name="lucide:chevron-right" class="ml-1 h-4 w-4" />
          </Button>
        </nav>
      </section>
    </template>

    <VideoLibraryAdminDialog v-if="canAdmin" v-model:open="settingsOpen" @synced="browser.refresh" />
  </div>
</template>
