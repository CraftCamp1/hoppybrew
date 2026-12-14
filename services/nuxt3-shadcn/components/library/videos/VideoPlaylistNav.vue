<script setup lang="ts">
/**
 * Where this video sits in its playlist, and the previous and next one (#560).
 * The links keep the playlist in `?section=`, so stepping through a playlist
 * stays in it even when a video is in several.
 */
import { computed } from 'vue'
import { Icon, NuxtLink } from '#components'
import type { PlaylistContext } from '@/composables/useVideoLibrary'

const props = defineProps<{ playlist: PlaylistContext }>()

const link = (id: number) => `/library/videos/${id}?section=${props.playlist.playlist_id}`
const sectionLink = computed(() => `/library/videos?section=${props.playlist.playlist_id}`)
</script>

<template>
  <nav class="space-y-2 rounded-lg border p-3" aria-label="Playlist" data-testid="video-playlist-nav">
    <p class="flex min-w-0 flex-wrap items-baseline gap-x-2 text-sm">
      <NuxtLink :to="sectionLink" class="min-w-0 break-words font-medium underline-offset-2 hover:underline pointer-coarse:py-2.5">
        {{ playlist.title }}
      </NuxtLink>
      <span class="tabular-nums text-muted-foreground">{{ playlist.index + 1 }} of {{ playlist.size }}</span>
    </p>
    <div class="grid grid-cols-2 gap-2">
      <NuxtLink
        v-if="playlist.previous"
        :to="link(playlist.previous.id)"
        class="flex min-w-0 items-center gap-1 rounded-md border px-2 py-2 pointer-coarse:min-h-10 text-sm hover:bg-accent"
        data-testid="video-previous"
      >
        <Icon name="lucide:chevron-left" class="h-4 w-4 shrink-0" />
        <span class="min-w-0 truncate">{{ playlist.previous.title }}</span>
      </NuxtLink>
      <span v-else />
      <NuxtLink
        v-if="playlist.next"
        :to="link(playlist.next.id)"
        class="flex min-w-0 items-center justify-end gap-1 rounded-md border px-2 py-2 pointer-coarse:min-h-10 text-right text-sm hover:bg-accent"
        data-testid="video-next"
      >
        <span class="min-w-0 truncate">{{ playlist.next.title }}</span>
        <Icon name="lucide:chevron-right" class="h-4 w-4 shrink-0" />
      </NuxtLink>
    </div>
  </nav>
</template>
