<script setup lang="ts">
/** A trip in a few lines. Counted here from what was written down, not by the AI. */
import { computed } from 'vue'
import { Icon } from '#components'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { formatDate, formatShortDate } from '@/lib/dates'
import { flavourName } from '@/lib/flavours'
import { DISLIKED_TO, LIKED_FROM, summarise, type JournalEntry } from '@/lib/journal/entries'
import { plural } from '@/lib/plural'
import { tx } from '@/lib/translate'

const props = defineProps<{
  entries: readonly JournalEntry[]
  /** There is an AI chat to ask for a recipe. */
  ai?: boolean
}>()
defineEmits<{ open: [id: string]; recipe: [] }>()

const FAVOURITES = 5
const FLAVOURS = 6

const trip = computed(() => summarise(props.entries))
const line = computed(() => {
  const { drinks, breweries, from, to } = trip.value
  return [
    plural(drinks, 'drink'),
    breweries ? plural(breweries, 'brewery', 'breweries') : null,
    from && to ? (from === to ? formatDate(from) : tx('{0} to {1}', [formatShortDate(from), formatDate(to)])) : null,
  ].filter(Boolean).join(' · ')
})
const flavours = computed(() => [
  { title: tx('In the ones you liked'), drinks: trip.value.liked, counts: trip.value.likedFlavours },
  { title: tx('In the ones you did not like'), drinks: trip.value.disliked, counts: trip.value.dislikedFlavours },
].filter(({ counts }) => counts.length))
</script>

<template>
  <Card data-testid="journal-trip">
    <CardContent class="space-y-4 p-4">
      <p class="text-sm text-muted-foreground" data-testid="journal-trip-line">{{ line }}</p>

      <div v-if="trip.favourites.length" class="space-y-1">
        <h2 class="text-sm font-semibold">{{ trip.liked === 1 ? 'Your favourite' : `Your ${trip.liked} favourites` }}</h2>
        <ul>
          <li v-for="entry in trip.favourites.slice(0, FAVOURITES)" :key="entry.id">
            <button
              type="button"
              class="flex min-h-9 w-full items-center gap-2 rounded-md text-left text-sm hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:min-h-11"
              @click="$emit('open', entry.id)"
            >
              <Icon name="lucide:thumbs-up" class="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
              <span class="min-w-0 flex-1 truncate">{{ entry.drink_name || 'No name yet' }}<span v-if="entry.brewery" class="text-muted-foreground"> · {{ entry.brewery }}</span></span>
              <span v-if="entry.rating !== null" class="shrink-0 font-semibold tabular-nums">{{ entry.rating }}</span>
            </button>
          </li>
        </ul>
      </div>
      <p v-else class="text-sm text-muted-foreground">Say for a drink if you would have it again, and your favourites are listed here.</p>

      <div v-if="flavours.length" class="grid gap-4 sm:grid-cols-2">
        <div v-for="group in flavours" :key="group.title" class="space-y-2">
          <h2 class="text-sm font-semibold">{{ group.title }}</h2>
          <ul class="flex flex-wrap gap-2">
            <li v-for="flavour in group.counts.slice(0, FLAVOURS)" :key="flavour.key" class="rounded-full border bg-background px-3 py-1 text-sm">
              {{ flavourName(flavour.key) }}
              <span class="tabular-nums text-muted-foreground" :title="`In ${flavour.count} of ${group.drinks}`">{{ flavour.count }}×</span>
            </li>
          </ul>
        </div>
      </div>
      <p v-if="trip.liked || trip.disliked" class="text-xs text-muted-foreground">
        Liked: you would drink it again. Without that answer, a rating of {{ LIKED_FROM }} or more. Not liked: you would not, or {{ DISLIKED_TO }} or less.
      </p>
      <Button v-if="ai && trip.liked" type="button" variant="outline" class="h-auto min-h-11 w-full whitespace-normal sm:w-auto" data-testid="journal-trip-recipe" @click="$emit('recipe')">
        <Icon name="lucide:message-circle" class="mr-2 h-4 w-4 shrink-0" aria-hidden="true" />
        Ask the AI for a recipe like the ones you liked
      </Button>
    </CardContent>
  </Card>
</template>
