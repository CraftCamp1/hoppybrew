<script setup lang="ts">
/** An average of 1 to 5 as a star and a number, with how many gave it. */
import { computed } from 'vue'
import { plural } from '@/lib/plural'
import type { SharedRating } from '@/types/sharedRecipe'

const props = defineProps<{ rating: SharedRating }>()
const average = computed(() => props.rating.average.toFixed(1))
</script>

<template>
  <span class="inline-flex items-center gap-1 text-sm" data-testid="shared-rating">
    <Icon name="lucide:star" class="h-4 w-4 text-amber-500" aria-hidden="true" />
    <span class="sr-only">Rated {{ average }} of 5 by {{ plural(rating.count, 'brewer') }}</span>
    <span class="font-semibold" aria-hidden="true">{{ average }}</span>
    <span class="text-muted-foreground" aria-hidden="true">({{ rating.count }})</span>
  </span>
</template>
