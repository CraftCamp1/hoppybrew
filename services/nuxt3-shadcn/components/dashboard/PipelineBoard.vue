<script setup lang="ts">
/**
 * The batches in progress, by phase, with litres per phase.
 *
 * Only ongoing phases -- the owner's rule (7 Dec 2026): finished and archived
 * batches belong on the Batches page, not on the control room. The backend
 * already leaves them out; this component never sees them.
 */
import { computed } from 'vue'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import type { PipelineLane } from '@/composables/useDashboardSummary'
import { batchNumberSuffix } from '@/composables/useBatchLabel'

const props = defineProps<{ lanes: PipelineLane[] }>()

const total = computed(() => props.lanes.reduce((sum, lane) => sum + lane.batches.length, 0))
const litres = computed(() => props.lanes.reduce((sum, lane) => sum + (lane.litres || 0), 0))
const fmtLitres = (value: number) => `${Number.isInteger(value) ? value : value.toFixed(1)} L`
</script>

<template>
  <Card data-testid="pipeline">
    <CardHeader class="pb-2">
      <CardTitle class="flex items-center gap-ha-sm text-ha-lg">
        <Icon name="mdi:timeline" class="h-5 w-5" /> In progress
      </CardTitle>
      <CardDescription>
        <template v-if="total">{{ total }} batch{{ total === 1 ? '' : 'es' }} · {{ fmtLitres(litres) }}</template>
        <template v-else>Nothing in progress</template>
      </CardDescription>
    </CardHeader>
    <CardContent>
      <div class="grid gap-2 sm:grid-cols-5">
        <section
          v-for="lane in lanes"
          :key="lane.status"
          class="rounded-md border p-2"
          :class="lane.batches.length ? '' : 'opacity-60'"
          :data-testid="`lane-${lane.status}`"
        >
          <header class="mb-1 flex items-baseline justify-between gap-1">
            <h3 class="text-xs font-medium uppercase tracking-wide text-muted-foreground">{{ lane.label }}</h3>
            <span class="text-xs tabular-nums text-muted-foreground">{{ lane.batches.length ? fmtLitres(lane.litres) : '—' }}</span>
          </header>
          <!-- grid-cols-1 is minmax(0, 1fr): an implicit `auto` column grew to
               the batch name, so `truncate` never cut it and a long name ran
               over the next lane (#180). -->
          <ul class="grid grid-cols-1 gap-1">
            <li v-for="batch in lane.batches" :key="batch.id">
              <NuxtLink
                :to="`/batches/${batch.id}`"
                class="block truncate rounded px-1 py-0.5 pointer-coarse:py-2.5 text-sm hover:bg-muted/50"
                :title="batch.name"
              >
                {{ batch.name }}<span v-if="batchNumberSuffix(batch.name, batch.batch_number)" class="text-muted-foreground">{{ batchNumberSuffix(batch.name, batch.batch_number) }}</span>
              </NuxtLink>
            </li>
          </ul>
        </section>
      </div>
    </CardContent>
  </Card>
</template>
