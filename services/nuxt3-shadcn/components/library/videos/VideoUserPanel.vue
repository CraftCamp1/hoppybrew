<script setup lang="ts">
/**
 * The signed-in user's own state for a video (#560): favourite, watch later,
 * mark watched or unwatched, a 1-5 rating and private notes. Nobody else sees
 * any of it. Each change is saved at once; notes are saved with their button.
 */
import { computed, ref, watch } from 'vue'
import { Icon } from '#components'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { useVideoLibrary, type VideoState, type VideoStateChange } from '@/composables/useVideoLibrary'
import { tx } from '@/lib/translate'

const props = defineProps<{ videoId: number; state: VideoState }>()
const emit = defineEmits<{ state: [state: VideoState] }>()

const library = useVideoLibrary()
const busy = ref(false)
const error = ref<string | null>(null)
const notes = ref(props.state.notes ?? '')
const notesSaved = computed(() => notes.value.trim() === (props.state.notes ?? '').trim())

// Another tab or a reload may bring newer notes; take them unless the user is
// in the middle of editing.
watch(
  () => props.state.notes,
  (value, old) => {
    if (notes.value.trim() === (old ?? '').trim()) notes.value = value ?? ''
  }
)

const change = async (patch: VideoStateChange) => {
  busy.value = true
  error.value = null
  try {
    emit('state', await library.updateVideoState(props.videoId, patch))
    return true
  } catch (e) {
    error.value = e instanceof Error ? e.message : tx('Could not save.')
    return false
  } finally {
    busy.value = false
  }
}

const watched = computed(() => props.state.status === 'watched')
const rate = (stars: number) => change({ rating: props.state.rating === stars ? null : stars })
const saveNotes = async () => {
  await change({ notes: notes.value })
}

const toggleClass = (on: boolean) =>
  `inline-flex h-10 items-center justify-center gap-2 rounded-md border px-3 text-sm font-medium transition-colors disabled:opacity-50 ${
    on ? 'border-primary bg-primary text-primary-foreground' : 'hover:bg-accent'
  }`
</script>

<template>
  <section class="space-y-4" aria-label="Your notes and progress" data-testid="video-user-panel">
    <div class="grid grid-cols-1 gap-2 min-[420px]:grid-cols-3 lg:grid-cols-1">
      <button
        type="button"
        :class="toggleClass(state.favourite)"
        :aria-pressed="state.favourite"
        :disabled="busy"
        @click="change({ favourite: !state.favourite })"
      >
        <Icon name="lucide:heart" class="h-4 w-4" :class="state.favourite ? '[&_*]:fill-current' : ''" />
        Favourite
      </button>
      <button
        type="button"
        :class="toggleClass(state.watch_later)"
        :aria-pressed="state.watch_later"
        :disabled="busy"
        @click="change({ watch_later: !state.watch_later })"
      >
        <Icon name="lucide:clock" class="h-4 w-4" />
        Watch later
      </button>
      <button
        type="button"
        :class="toggleClass(watched)"
        :aria-pressed="watched"
        :disabled="busy"
        data-testid="video-mark-watched"
        @click="change({ status: watched ? 'unwatched' : 'watched' })"
      >
        <Icon :name="watched ? 'lucide:circle-check' : 'lucide:check'" class="h-4 w-4" />
        {{ watched ? 'Watched' : 'Mark watched' }}
      </button>
    </div>

    <div class="flex flex-wrap items-center gap-2">
      <span id="video-rating-label" class="text-sm font-medium">Your rating</span>
      <div class="flex" role="group" aria-labelledby="video-rating-label">
        <button
          v-for="stars in 5"
          :key="stars"
          type="button"
          class="rounded p-1.5 pointer-coarse:min-h-10 pointer-coarse:min-w-10 text-primary hover:bg-accent disabled:opacity-50"
          :aria-label="`${stars} star${stars === 1 ? '' : 's'}`"
          :aria-pressed="state.rating === stars"
          :disabled="busy"
          @click="rate(stars)"
        >
          <Icon name="lucide:star" class="h-5 w-5" :class="(state.rating ?? 0) >= stars ? '[&_*]:fill-current' : ''" />
        </button>
      </div>
    </div>

    <div class="space-y-2">
      <label for="video-notes" class="text-sm font-medium">Private notes</label>
      <Textarea
        id="video-notes"
        v-model="notes"
        rows="4"
        maxlength="20000"
        placeholder="What to remember from this video"
      />
      <Button class="w-full sm:w-auto" :disabled="busy || notesSaved" @click="saveNotes">
        {{ notesSaved ? 'Notes saved' : 'Save notes' }}
      </Button>
    </div>

    <p v-if="error" class="text-sm text-destructive" role="alert">{{ error }}</p>
  </section>
</template>
