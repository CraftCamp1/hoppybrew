<script setup lang="ts">
/**
 * The scraper refresh's status line (#46) under the beer-style list's
 * header. Extracted from pages/beer-styles/index.vue (#66).
 *
 * One sentence since 2.1.1 ("Styles updated 15 Dec, 168 styles"), with what
 * the run changed as its tooltip. It used to open with the run's status as a
 * bare lowercase pill ("success").
 */
import { computed } from 'vue'
import { beerStyleRefreshSentence, type BeerStyleRefreshRun } from '@/composables/beerStyleList'

const props = defineProps<{ run: BeerStyleRefreshRun; summary: string }>()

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
  </p>
</template>
