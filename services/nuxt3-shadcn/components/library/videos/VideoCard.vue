<script setup lang="ts">
/**
 * One video in a grid or a row (#560): thumbnail with its length, how far the
 * signed-in user got, and whether they watched or starred it.
 *
 * Links to the video page; `section` rides along so that page's
 * previous/next follow the playlist the user was browsing.
 */
import { computed } from 'vue'
import { Icon, NuxtLink } from '#components'
import type { VideoCard } from '@/composables/useVideoLibrary'
import { formatDuration, formatPublished, formatViews } from '@/composables/videoText'

const props = defineProps<{
  video: VideoCard
  section?: string
  /** A narrow card for the horizontal "Continue watching" row. */
  compact?: boolean
}>()

const to = computed(() => {
  const base = `/library/videos/${props.video.id}`
  return props.section ? `${base}?section=${encodeURIComponent(props.section)}` : base
})

const progress = computed(() => {
  const { status, position_seconds } = props.video.state
  const duration = props.video.duration_seconds
  if (status === 'watched') return 100
  if (status !== 'in_progress' || !duration) return 0
  return Math.min(100, Math.max(2, Math.round((position_seconds / duration) * 100)))
})

const meta = computed(() =>
  [formatPublished(props.video.published_at), formatViews(props.video.view_count)].filter(Boolean).join(' · ')
)
</script>

<template>
  <NuxtLink
    :to="to"
    class="group block min-w-0 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    :class="compact ? 'w-60 shrink-0 sm:w-64' : ''"
    :data-testid="`video-card-${video.id}`"
  >
    <div class="relative aspect-video overflow-hidden rounded-lg bg-muted">
      <img
        v-if="video.thumbnail_url"
        :src="video.thumbnail_url"
        alt=""
        loading="lazy"
        referrerpolicy="no-referrer"
        class="h-full w-full object-cover transition-transform group-hover:scale-[1.02]"
        :class="video.is_available ? '' : 'grayscale opacity-60'"
      />
      <div v-else class="flex h-full w-full items-center justify-center text-muted-foreground">
        <Icon name="lucide:play-circle" class="h-10 w-10" />
      </div>
      <span
        v-if="video.duration_seconds"
        class="absolute bottom-1.5 right-1.5 rounded bg-black/80 px-1.5 py-0.5 text-xs font-medium text-white"
      >
        {{ formatDuration(video.duration_seconds) }}
      </span>
      <span
        v-if="video.state.status === 'watched'"
        class="absolute left-1.5 top-1.5 inline-flex items-center gap-1 rounded bg-black/80 px-1.5 py-0.5 text-xs font-medium text-white"
      >
        <Icon name="lucide:circle-check" class="h-3.5 w-3.5" />
        Watched
      </span>
      <span
        v-if="video.state.favourite"
        class="absolute right-1.5 top-1.5 rounded-full bg-black/70 p-1 text-white"
        aria-label="Favourite"
      >
        <Icon name="lucide:heart" class="h-3.5 w-3.5 [&_*]:fill-current" />
      </span>
      <div
        v-if="progress"
        class="absolute inset-x-0 bottom-0 h-1 bg-white/40"
        role="progressbar"
        :aria-valuenow="progress"
        aria-valuemin="0"
        aria-valuemax="100"
        :aria-label="`${progress}% watched`"
      >
        <div class="h-full bg-primary" :style="{ width: `${progress}%` }" />
      </div>
    </div>
    <div class="mt-2 min-w-0">
      <h3 class="line-clamp-2 break-words text-sm font-medium leading-snug group-hover:underline">
        {{ video.title }}
      </h3>
      <p v-if="!video.is_available" class="mt-0.5 text-xs text-destructive">No longer on YouTube</p>
      <p v-else-if="meta" class="mt-0.5 truncate text-xs text-muted-foreground">{{ meta }}</p>
    </div>
  </NuxtLink>
</template>
