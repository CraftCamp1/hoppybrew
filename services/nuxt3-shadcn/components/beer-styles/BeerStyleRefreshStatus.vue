<script setup lang="ts">
/**
 * The scraper refresh's status line (#46) under the style list's
 * header. Extracted from pages/beer-styles/index.vue (#66).
 *
 * One sentence since 2.1.1 ("Styles updated 15 Dec, 168 styles"), with what
 * the run changed as its tooltip. It used to open with the run's status as a
 * bare lowercase pill ("success").
 *
 * A failed run offers "Try again" to someone who may start one. A refresh
 * can fail and still leave styles in the list (the cider styles need no
 * internet, the beer styles do), and then the empty state's "Load styles"
 * button is no longer there to press.
 */
import { computed } from 'vue'
import { beerStyleRefreshSentence, type BeerStyleRefreshRun } from '@/composables/beerStyleList'

const props = withDefaults(
  defineProps<{
    run: BeerStyleRefreshRun
    summary: string
    /** May this user start a refresh now (a writer, and none is running)? */
    canRetry?: boolean
  }>(),
  { canRetry: false }
)
const emit = defineEmits<{ retry: [] }>()

const sentence = computed(() => beerStyleRefreshSentence(props.run))
const icon = computed(() =>
  props.run.status === 'success'
    ? 'lucide:circle-check'
    : props.run.status === 'failed'
      ? 'lucide:alert-circle'
      : 'lucide:loader-2'
)
</script>

<template>
  <p
    class="flex items-center gap-1.5 text-xs text-muted-foreground"
    :class="{ 'text-red-600 dark:text-red-400': run.status === 'failed' }"
    :title="run.status === 'success' ? summary : undefined"
    data-testid="beer-style-refresh-status"
  >
    <Icon
      :name="icon"
      class="h-3.5 w-3.5 shrink-0"
      :class="{
        'text-green-600': run.status === 'success',
        'animate-spin': run.status === 'running' || run.status === 'queued',
      }"
      aria-hidden="true"
    />
    <span>{{ sentence }}</span>
    <button
      v-if="run.status === 'failed' && canRetry"
      type="button"
      class="shrink-0 font-medium underline underline-offset-2 hover:no-underline pointer-coarse:min-h-10 pointer-coarse:px-2"
      data-testid="beer-style-refresh-retry"
      @click="emit('retry')"
    >
      Try again
    </button>
  </p>
</template>
