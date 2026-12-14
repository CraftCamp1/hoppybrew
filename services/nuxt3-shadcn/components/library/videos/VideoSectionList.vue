<script setup lang="ts">
/**
 * The library's sections (#560): each playlist in the channel's order, then
 * "Other uploads", with its video count, total length and "N of M watched".
 *
 * Choosing one emits `select` with its key; the page puts it in the URL. The
 * first `INITIAL` are shown and the rest fold away behind "Show all", so a
 * channel with forty playlists does not push the videos off the phone screen.
 */
import { computed, ref } from 'vue'
import { Icon } from '#components'
import { Button } from '@/components/ui/button'
import type { VideoSection } from '@/composables/useVideoLibrary'
import { formatTotalDuration } from '@/composables/videoText'

const INITIAL = 6

const props = defineProps<{
  sections: VideoSection[]
  active: string
}>()

const emit = defineEmits<{ select: [key: string] }>()

const expanded = ref(false)
const shown = computed(() => {
  if (expanded.value || props.sections.length <= INITIAL) return props.sections
  const first = props.sections.slice(0, INITIAL)
  // The section being browsed stays visible even when it is folded away.
  const active = props.sections.find((s) => s.key === props.active)
  return active && !first.includes(active) ? [...first, active] : first
})

const percent = (section: VideoSection) =>
  section.video_count ? Math.round((section.watched_count / section.video_count) * 100) : 0
</script>

<template>
  <section aria-labelledby="video-sections-heading" class="space-y-3">
    <div class="flex items-center justify-between gap-2">
      <h2 id="video-sections-heading" class="text-lg font-semibold">Sections</h2>
      <span class="text-sm text-muted-foreground">{{ sections.length }}</span>
    </div>
    <ul class="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-3">
      <li v-for="section in shown" :key="section.key" class="min-w-0">
        <button
          type="button"
          class="flex w-full min-w-0 flex-col gap-2 rounded-lg border p-3 text-left transition-colors hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          :class="section.key === active ? 'border-primary bg-accent' : ''"
          :aria-pressed="section.key === active"
          :data-testid="`video-section-${section.key}`"
          @click="emit('select', section.key === active ? '' : section.key)"
        >
          <span class="flex w-full min-w-0 items-start gap-2">
            <Icon name="lucide:list-video" class="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
            <span class="min-w-0 flex-1 break-words font-medium leading-snug">{{ section.title }}</span>
          </span>
          <span class="text-xs text-muted-foreground">
            {{ section.video_count }} video{{ section.video_count === 1 ? '' : 's' }}
            &middot; {{ formatTotalDuration(section.total_seconds) }}
          </span>
          <span class="flex w-full items-center gap-2">
            <span
              class="h-1.5 flex-1 overflow-hidden rounded-full bg-muted"
              role="progressbar"
              :aria-valuenow="percent(section)"
              aria-valuemin="0"
              aria-valuemax="100"
              :aria-label="`${section.watched_count} of ${section.video_count} watched`"
            >
              <span class="block h-full bg-primary" :style="{ width: `${percent(section)}%` }" />
            </span>
            <span class="shrink-0 text-xs tabular-nums text-muted-foreground">
              {{ section.watched_count }} of {{ section.video_count }} watched
            </span>
          </span>
        </button>
      </li>
    </ul>
    <Button
      v-if="sections.length > INITIAL"
      variant="ghost"
      size="sm"
      class="w-full sm:w-auto"
      @click="expanded = !expanded"
    >
      {{ expanded ? 'Show fewer sections' : `Show all ${sections.length} sections` }}
    </Button>
  </section>
</template>
