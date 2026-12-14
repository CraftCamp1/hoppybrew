<script setup lang="ts">
/**
 * The scraper refresh's status line (#46) under the beer-style list's
 * header. Extracted from pages/beer-styles/index.vue (#66).
 */
import { Badge } from '@/components/ui/badge'
import { formatBeerStyleRefreshTime, type BeerStyleRefreshRun } from '@/composables/beerStyleList'

defineProps<{ run: BeerStyleRefreshRun; summary: string }>()
</script>

<template>
  <div class="flex items-center gap-2 text-xs">
    <Badge
      :class="{
        'bg-green-600 text-white': run.status === 'success',
        'bg-red-600 text-white': run.status === 'failed',
        'bg-amber-500 text-black': run.status === 'running' || run.status === 'queued',
      }"
    >
      {{ run.status }}
    </Badge>
    <span class="text-muted-foreground">
      <template v-if="run.status === 'success'">
        {{ summary }} ·
        {{ formatBeerStyleRefreshTime(run.finished_at) }}
      </template>
      <template v-else-if="run.status === 'failed'">
        {{ run.error_message || 'Refresh failed' }} ·
        {{ formatBeerStyleRefreshTime(run.finished_at) }}
      </template>
      <template v-else> Refresh started {{ formatBeerStyleRefreshTime(run.started_at) }}… </template>
    </span>
  </div>
</template>
