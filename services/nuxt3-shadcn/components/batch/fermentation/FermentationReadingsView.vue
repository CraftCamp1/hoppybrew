<script setup lang="ts">
/**
 * The tracker's Readings view: a line per fermenter, then every reading in a
 * table where bad ones are fixed.
 *
 * Extracted from FermentationTracker.vue (#66). The table's events pass
 * straight through to the tracker.
 */
import { Card, CardContent } from '@/components/ui/card'
import FermentationReadingsTable from '@/components/batch/FermentationReadingsTable.vue'
import { formatReadingTime, type ReadingSummaryRow } from '@/composables/fermentationTracker'
import type { FermentationReading } from '@/composables/useFermentationReadings'

defineProps<{
  batchId: number | string
  readings: FermentationReading[]
  summary: ReadingSummaryRow[]
  excludedReadingCount: number
  deviceNames: Record<string, string>
  colors: Record<string, string>
  flatIds: number[]
}>()

const emit = defineEmits<{
  edit: [reading: FermentationReading]
  changed: []
  'hide-with-note': [
    request: {
      selection: Record<string, unknown>
      draft: { startsAt: number; endsAt: number | null; deviceId: number | null }
    },
  ]
}>()
</script>

<template>
  <Card>
    <CardContent class="space-y-3 p-3 sm:p-4">
      <p
        v-if="readings.length === 0"
        class="py-4 text-center text-muted-foreground"
      >
        No readings recorded yet. Add your first reading to start tracking!
      </p>
      <template v-else>
        <ul class="flex flex-wrap gap-x-6 gap-y-1 text-sm" data-testid="readings-summary">
          <li v-for="row in summary" :key="row.key" class="flex flex-wrap items-center gap-x-2">
            <span
              class="inline-block h-2.5 w-2.5 rounded-full"
              :style="{ backgroundColor: colors[row.key] ?? '#94a3b8' }"
              aria-hidden="true"
            ></span>
            <span class="font-medium">{{ row.name }}</span>
            <span class="text-muted-foreground">
              {{ row.count }} {{ row.count === 1 ? 'reading' : 'readings' }}, last
              {{ formatReadingTime(row.last) }}
            </span>
          </li>
          <li v-if="excludedReadingCount > 0" class="text-muted-foreground">
            {{ excludedReadingCount }} hidden from the chart
          </li>
        </ul>
        <FermentationReadingsTable
          :batch-id="batchId"
          :readings="readings"
          :device-names="deviceNames"
          :colors="colors"
          :flat-ids="flatIds"
          @edit="emit('edit', $event)"
          @changed="emit('changed')"
          @hide-with-note="emit('hide-with-note', $event)"
        />
      </template>
    </CardContent>
  </Card>
</template>
