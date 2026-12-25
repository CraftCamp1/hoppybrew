<script setup lang="ts">
/**
 * One video (#560): the embedded player (resuming where the user stopped),
 * the playlist's previous and next, the user's own state (favourite, watch
 * later, watched, rating, notes), chapters and the description.
 *
 * `?section=<playlist id>` says which playlist the user came from, for a
 * video that is in several.
 */
import { computed, ref, shallowRef, watch } from 'vue'
import { Icon, NuxtLink } from '#components'
import VideoDescription from '@/components/library/videos/VideoDescription.vue'
import VideoPlayer from '@/components/library/videos/VideoPlayer.vue'
import VideoPlaylistNav from '@/components/library/videos/VideoPlaylistNav.vue'
import VideoUserPanel from '@/components/library/videos/VideoUserPanel.vue'
import { ApiError } from '@/composables/useApi'
import { useVideoLibrary, type VideoDetail, type VideoState } from '@/composables/useVideoLibrary'
import { resumePosition } from '@/composables/useYouTubePlayer'
import { formatDuration, formatPublished, formatViews } from '@/composables/videoText'
import { tx } from '@/lib/translate'

definePageMeta({
  layout: 'default',
})

const route = useRoute()
const library = useVideoLibrary()

const video = shallowRef<VideoDetail | null>(null)
const loading = ref(true)
const error = ref<string | null>(null)
const player = ref<InstanceType<typeof VideoPlayer> | null>(null)
// Fixed when the video loads: a progress save must not restart the player.
const start = ref(0)

const section = computed(() => {
  const value = route.query.section
  return typeof value === 'string' ? value : undefined
})

const load = async () => {
  loading.value = true
  error.value = null
  try {
    const detail = await library.getVideo(String(route.params.id), section.value)
    video.value = detail
    start.value = resumePosition(detail.state.position_seconds, detail.duration_seconds)
  } catch (e) {
    video.value = null
    error.value = e instanceof ApiError && e.status === 404 ? tx('There is no such video in the library.') : e instanceof Error ? e.message : tx('Could not load the video.')
  } finally {
    loading.value = false
  }
}

watch(() => [route.params.id, section.value], load, { immediate: true })

const setState = (state: VideoState) => {
  if (video.value) video.value = { ...video.value, state }
}

const seek = (seconds: number) => {
  player.value?.seekTo(seconds)
  if (typeof window !== 'undefined') {
    document.querySelector('[data-testid="video-player"]')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
}

const meta = computed(() => {
  if (!video.value) return ''
  return [
    video.value.channel_title,
    formatPublished(video.value.published_at),
    formatViews(video.value.view_count),
    formatDuration(video.value.duration_seconds),
  ]
    .filter(Boolean)
    .join(' · ')
})
const backLink = computed(() => (section.value ? `/library/videos?section=${encodeURIComponent(section.value)}` : '/library/videos'))
</script>

<template>
  <div class="mx-auto w-full max-w-6xl space-y-4 p-4 sm:p-6">
    <NuxtLink :to="backLink" class="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground pointer-coarse:min-h-10">
      <Icon name="lucide:chevron-left" class="h-4 w-4" />
      Videos
    </NuxtLink>

    <p v-if="loading && !video" class="text-sm text-muted-foreground">Loading...</p>
    <p v-else-if="error" class="rounded-md border border-destructive px-3 py-2 text-sm text-destructive" role="alert">{{ error }}</p>

    <!-- Phone: player, your panel, then the description. Wide: the panel is a side column. -->
    <div v-if="video" class="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <div class="min-w-0 space-y-4 lg:col-start-1">
        <VideoPlayer
          v-if="video.is_available"
          :key="video.id"
          ref="player"
          :video-id="video.id"
          :youtube-id="video.youtube_video_id"
          :title="video.title"
          :start-seconds="start"
          @state="setState"
        />
        <p v-else class="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">
          This video is no longer on YouTube. Your notes and rating are kept.
        </p>

        <div class="min-w-0 space-y-1">
          <h1 class="break-words text-xl font-bold sm:text-2xl">{{ video.title }}</h1>
          <p class="text-sm text-muted-foreground">{{ meta }}</p>
        </div>
      </div>

      <aside class="min-w-0 space-y-4 lg:col-start-2 lg:row-span-2 lg:row-start-1">
        <VideoPlaylistNav v-if="video.playlist" :playlist="video.playlist" />
        <VideoUserPanel :video-id="video.id" :state="video.state" @state="setState" />
      </aside>

      <VideoDescription class="min-w-0 lg:col-start-1" :description="video.description" :tags="video.tags" @seek="seek" />
    </div>
  </div>
</template>
