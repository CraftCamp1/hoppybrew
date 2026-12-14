<script setup lang="ts">
import { plural } from '~/lib/plural'
/**
 * The compact info bar under the beer-style list's header: how many styles
 * each guideline source has (wraps on mobile, like the calendar legend).
 * Extracted from pages/beer-styles/index.vue (#66).
 */
import { styleSourceColorFor } from '@/composables/beerStyleList'
import type { BeerStyle, StyleGuidelineSource } from '~/types/beer-style'

defineProps<{ styles: BeerStyle[]; sources: StyleGuidelineSource[] }>()
</script>

<template>
  <div class="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-muted-foreground">
    <span class="font-medium text-foreground">{{ plural(styles.length, 'style') }}:</span>
    <span v-for="source in sources" :key="source.id" class="flex items-center gap-1.5">
      <span class="w-2.5 h-2.5 rounded-full flex-shrink-0" :class="styleSourceColorFor(sources, source.id)"></span>
      {{ source.abbreviation || source.name?.substring(0, 4) }}
      ({{ styles.filter((s) => s.guideline_source_id === source.id).length }})
    </span>
  </div>
</template>
