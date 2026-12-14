<script setup lang="ts">
/**
 * The tracker's Stats view: per fermenter, the numbers the four big cards
 * used to show above the chart. Taken from chart-data, so a reading the
 * iSpindel sent lying flat, or one hidden from the chart, never counts as the
 * latest.
 *
 * Extracted from FermentationTracker.vue (#66).
 */
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import type { SourceLatest } from '@/composables/useFermentationSeries'
import { fixedOrDash, formatReadingTime } from '@/composables/fermentationTracker'

defineProps<{
  sources: SourceLatest[]
  colors: Record<string, string>
  /** Readings per fermenter (`readingSummary`'s count), by source key. */
  readingCountOf: (key: string) => number
}>()
</script>

<template>
  <div data-testid="stats-view">
    <p v-if="sources.length === 0" class="py-8 text-center text-muted-foreground">
      No readings yet.
    </p>
    <div v-else class="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
      <Card v-for="s in sources" :key="s.key" :data-testid="`stats-${s.key}`">
        <CardHeader class="pb-2">
          <CardTitle class="flex items-center gap-2 text-base">
            <span
              class="inline-block h-3 w-3 rounded-full"
              :style="{ backgroundColor: colors[s.key] }"
              aria-hidden="true"
            ></span>
            {{ s.name }}
          </CardTitle>
          <CardDescription v-if="s.time">Latest {{ formatReadingTime(s.time) }}</CardDescription>
        </CardHeader>
        <CardContent>
          <dl class="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
            <div data-stat="gravity">
              <dt class="text-muted-foreground">Gravity</dt>
              <dd class="text-lg font-semibold tabular-nums">{{ fixedOrDash(s.gravity, 3) }}</dd>
            </div>
            <div data-stat="temperature">
              <dt class="text-muted-foreground">Temperature</dt>
              <dd class="text-lg font-semibold tabular-nums">{{ fixedOrDash(s.temperature, 1) }} °C</dd>
            </div>
            <div data-stat="abv">
              <dt class="text-muted-foreground">Est. ABV</dt>
              <dd class="text-lg font-semibold tabular-nums">{{ fixedOrDash(s.abv, 1) }}%</dd>
            </div>
            <div data-stat="attenuation">
              <dt class="text-muted-foreground">Attenuation</dt>
              <dd class="text-lg font-semibold tabular-nums">{{ fixedOrDash(s.attenuation, 0) }}%</dd>
            </div>
            <div data-stat="ph">
              <dt class="text-muted-foreground">pH</dt>
              <dd class="font-medium tabular-nums">{{ fixedOrDash(s.ph, 2) }}</dd>
            </div>
            <div>
              <dt class="text-muted-foreground">Readings</dt>
              <dd class="font-medium tabular-nums">{{ readingCountOf(s.key) }}</dd>
            </div>
          </dl>
        </CardContent>
      </Card>
    </div>
  </div>
</template>
