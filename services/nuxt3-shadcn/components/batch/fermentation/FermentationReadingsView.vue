<script setup lang="ts">
/**
 * The tracker's Readings view: a line per fermenter, then every reading in a
 * table where bad ones are fixed.
 *
 * Extracted from FermentationTracker.vue (#66). The table's events pass
 * straight through to the tracker.
 */
import { plural } from '~/lib/plural'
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
  /** `conditioning`: the conditioning page's list (see the table). */
  layout?: 'fermentation' | 'conditioning'
  /** Look, not change. */
  readOnly?: boolean
  /** Conditioning: one line saying which readings these are. */
  note?: string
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
      <p v-if="note" class="text-sm text-muted-foreground" data-testid="readings-note">{{ note }}</p>
      <p
        v-if="readings.length === 0"
        class="py-4 text-center text-muted-foreground"
        data-testid="readings-empty"
      >
        {{
          layout === 'conditioning'
            ? 'No readings yet. Add the temperature (and for kegs the regulator pressure) to follow the carbonation.'
            : 'No readings recorded yet. Add your first reading to start tracking!'
        }}
      </p>
      <template v-else>
        <ul
          v-if="layout !== 'conditioning'"
          class="flex flex-wrap gap-x-6 gap-y-1 text-sm"
          data-testid="readings-summary"
        >
          <li v-for="row in summary" :key="row.key" class="flex flex-wrap items-center gap-x-2">
            <span
              class="inline-block h-2.5 w-2.5 rounded-full"
              :style="{ backgroundColor: colors[row.key] ?? 'hsl(var(--neutral))' }"
              aria-hidden="true"
            ></span>
            <span class="font-medium">{{ row.name }}</span>
            <span class="text-muted-foreground">
              {{ plural(row.count, 'reading') }}, last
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
          :layout="layout"
          :read-only="readOnly"
          @edit="emit('edit', $event)"
          @changed="emit('changed')"
          @hide-with-note="emit('hide-with-note', $event)"
        />
      </template>
    </CardContent>
  </Card>
</template>
