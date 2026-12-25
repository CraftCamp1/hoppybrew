<script setup lang="ts">
/**
 * What brewers gave a shared recipe: the average, how the scores are spread,
 * and their notes. The notes are other people's text, shown as plain text.
 */
import { computed, ref } from 'vue'
import RateRecipeDialog from '@/components/recipe/shared/RateRecipeDialog.vue'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { formatDate } from '@/lib/dates'
import { plural } from '@/lib/plural'
import { ratingFormUrl } from '@/lib/sharedRecipe'
import type { SharedRatingDetail } from '@/types/sharedRecipe'

const props = defineProps<{
  rating?: SharedRatingDetail | null
  /** The recipe's page in the collection. */
  url: string
  name: string
}>()

const open = ref(false)
const canRate = computed(() => !!ratingFormUrl(props.url, { score: 5 }))
const spread = computed(() => {
  const scores = props.rating?.scores
  if (!scores || scores.length !== 5) return []
  const most = Math.max(...scores, 1)
  return scores.map((count, i) => ({ score: i + 1, count, width: `${(count / most) * 100}%` })).reverse()
})
</script>

<template>
  <Card v-if="rating || canRate" data-testid="shared-recipe-ratings">
    <CardHeader class="flex-row flex-wrap items-center justify-between gap-3 space-y-0">
      <CardTitle class="flex items-center gap-2">
        <Icon name="lucide:star" class="h-5 w-5 text-malt" aria-hidden="true" />
        Ratings
      </CardTitle>
      <Button v-if="canRate" variant="outline" size="sm" class="px-4 pointer-coarse:h-10" data-testid="rate-it" @click="open = true">
        Rate it
      </Button>
    </CardHeader>
    <CardContent class="space-y-5">
      <p v-if="!rating" class="text-sm text-muted-foreground">
        Nobody has rated this one yet. Brewed it? Be the first.
      </p>
      <div v-else class="flex flex-wrap items-center gap-x-8 gap-y-4">
        <div>
          <p class="text-3xl font-bold">
            {{ rating.average.toFixed(1) }}<span class="text-base font-normal text-muted-foreground"> of 5</span>
          </p>
          <p class="text-sm text-muted-foreground">from {{ plural(rating.count, 'brewer') }}</p>
        </div>
        <ul v-if="spread.length" class="min-w-48 max-w-sm flex-1 space-y-1 text-xs" data-testid="rating-spread">
          <li v-for="row in spread" :key="row.score" class="flex items-center gap-2">
            <span class="w-3 text-right" aria-hidden="true">{{ row.score }}</span>
            <span class="h-2 flex-1 overflow-hidden rounded-full bg-muted" aria-hidden="true">
              <span class="block h-full rounded-full bg-primary" :style="{ width: row.width }" />
            </span>
            <span class="w-6 text-muted-foreground" aria-hidden="true">{{ row.count }}</span>
            <span class="sr-only">{{ row.score }} of 5: {{ row.count }}</span>
          </li>
        </ul>
      </div>
      <ul v-if="rating?.notes.length" class="divide-y divide-border border-t border-border">
        <li v-for="(row, i) in rating.notes" :key="i" class="space-y-1 pt-3 [&:not(:last-child)]:pb-3" data-testid="rating-note">
          <p class="max-w-prose whitespace-pre-line break-words text-sm">{{ row.note }}</p>
          <p class="text-xs text-muted-foreground">{{ row.by }}, {{ row.score }} of 5, {{ formatDate(row.date) }}</p>
        </li>
      </ul>
    </CardContent>
    <RateRecipeDialog v-model:open="open" :url="url" :name="name" />
  </Card>
</template>
