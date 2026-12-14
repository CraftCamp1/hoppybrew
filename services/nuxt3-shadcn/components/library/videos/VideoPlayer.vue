<script setup lang="ts">
/**
 * The embedded player for one video (#560), on the privacy-enhanced
 * `youtube-nocookie.com` host, resuming where the user stopped and saving
 * progress as it plays (see composables/useYouTubePlayer.ts for when).
 *
 * The parent re-creates this per video (`:key`), so a player always belongs
 * to exactly one video. `seekTo` is exposed for the chapter list.
 */
import { ref } from 'vue'
import { Icon } from '#components'
import { useVideoLibrary, type VideoState } from '@/composables/useVideoLibrary'
import { useYouTubePlayer } from '@/composables/useYouTubePlayer'

const props = defineProps<{
  videoId: number
  youtubeId: string
  title: string
  startSeconds: number
}>()

const emit = defineEmits<{ state: [state: VideoState] }>()

const library = useVideoLibrary()
const target = ref<HTMLElement | null>(null)

const { failed, seekTo } = useYouTubePlayer(target, {
  videoId: props.youtubeId,
  startSeconds: props.startSeconds,
  save: (body, options) => {
    library
      .saveProgress(props.videoId, body, options)
      .then((state) => emit('state', state))
      // Progress is best effort: a missed save is caught up by the next one.
      .catch((): undefined => undefined)
  },
})

defineExpose({ seekTo })
</script>

<template>
  <div class="relative aspect-video w-full overflow-hidden rounded-lg bg-black" data-testid="video-player">
    <div v-if="failed" class="flex h-full w-full flex-col items-center justify-center gap-2 p-4 text-center text-sm text-white">
      <p>{{ failed }}</p>
      <a
        :href="`https://www.youtube.com/watch?v=${encodeURIComponent(youtubeId)}`"
        target="_blank"
        rel="noopener noreferrer"
        class="inline-flex items-center gap-1 underline"
      >
        Watch on YouTube <Icon name="lucide:external-link" class="h-3.5 w-3.5" />
      </a>
    </div>
    <!-- The IFrame API replaces this element with the player's iframe. -->
    <div v-else ref="target" class="h-full w-full" :title="title" />
  </div>
</template>
