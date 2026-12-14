<script setup lang="ts">
/**
 * A video's chapters and description (#560), rendered without `v-html`.
 *
 * The description is somebody else's text: it is split into text, links and
 * timestamps (composables/videoText.ts) and each piece is rendered as text, an
 * `http(s)` link that opens in a new tab, or a button that seeks the player.
 * Long descriptions fold to a few lines with "Show more".
 */
import { computed, ref } from 'vue'
import { Icon } from '#components'
import { describeSegments, formatDuration, parseChapters } from '@/composables/videoText'

const FOLD_AT = 320

const props = defineProps<{
  description: string | null
  tags: string[]
}>()

const emit = defineEmits<{ seek: [seconds: number] }>()

const chapters = computed(() => parseChapters(props.description))
const segments = computed(() => describeSegments(props.description))
const long = computed(() => (props.description?.length ?? 0) > FOLD_AT)
const expanded = ref(false)
</script>

<template>
  <div class="space-y-4">
    <section v-if="chapters.length" aria-labelledby="chapters-heading" class="space-y-2">
      <h2 id="chapters-heading" class="font-semibold">Chapters</h2>
      <ol class="divide-y rounded-lg border" data-testid="video-chapters">
        <li v-for="chapter in chapters" :key="chapter.seconds">
          <button
            type="button"
            class="flex w-full min-w-0 items-center gap-3 px-3 py-2 pointer-coarse:min-h-10 text-left text-sm hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            @click="emit('seek', chapter.seconds)"
          >
            <span class="w-14 shrink-0 font-mono text-xs tabular-nums text-primary">{{ formatDuration(chapter.seconds) }}</span>
            <span class="min-w-0 flex-1 break-words">{{ chapter.label }}</span>
          </button>
        </li>
      </ol>
    </section>

    <section v-if="segments.length" aria-labelledby="description-heading" class="space-y-2">
      <h2 id="description-heading" class="font-semibold">Description</h2>
      <div
        class="whitespace-pre-line break-words text-sm leading-relaxed"
        :class="long && !expanded ? 'line-clamp-6' : ''"
        data-testid="video-description"
      >
        <template v-for="(segment, index) in segments" :key="index">
          <a
            v-if="segment.kind === 'link'"
            :href="segment.href"
            target="_blank"
            rel="noopener noreferrer nofollow"
            class="break-all text-primary underline"
          >{{ segment.text }}</a>
          <button
            v-else-if="segment.kind === 'time'"
            type="button"
            class="font-mono text-primary underline"
            @click="emit('seek', segment.seconds)"
          >{{ segment.text }}</button>
          <template v-else>{{ segment.text }}</template>
        </template>
      </div>
      <button v-if="long" type="button" class="text-sm font-medium text-primary pointer-coarse:min-h-10" @click="expanded = !expanded">
        {{ expanded ? 'Show less' : 'Show more' }}
      </button>
    </section>

    <div v-if="tags.length" class="flex flex-wrap gap-1.5">
      <Icon name="lucide:bookmark" class="h-4 w-4 text-muted-foreground" />
      <span v-for="tag in tags" :key="tag" class="rounded-full bg-muted px-2 py-0.5 text-xs">{{ tag }}</span>
    </div>
  </div>
</template>
