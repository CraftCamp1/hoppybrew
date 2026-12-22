<script setup lang="ts">
/**
 * Prepare must: what goes into the fermenter, the warning a juice with
 * preservatives earns, and the two measurements taken before anything else
 * goes in -- the volume and the OG.
 *
 * The measurements are the batch's own columns (`fermenter_volume_l`,
 * `measured_og`), asked for with the brew day's own prompt
 * (BrewDayVolumePrompt.vue), so the fermentation page, the as-brewed figures
 * and "Where it went" read them as they do a beer's. The step's record says
 * the must was ready, and when.
 */
import { computed } from 'vue'
import { Button } from '@/components/ui/button'
import BrewDayVolumePrompt from '@/components/batch/BrewDayVolumePrompt.vue'
import MustStepDone from '@/components/batch/must/MustStepDone.vue'
import type { BrewDayState, BrewDayWorkflowBatch } from '@/composables/brewDay'
import { formatStepMoment, type BatchStepRecord } from '@/lib/batchSteps'
import {
  PRESERVATIVE_WARNING,
  isLitres,
  juicesWithPreservatives,
  mustAmount,
  type BatchMustRow,
} from '@/lib/must'

const props = defineProps<{
  batch: BrewDayWorkflowBatch
  state: BrewDayState
  /** The batch's juice, sugar and sweetener rows. */
  rows: readonly BatchMustRow[]
  record: BatchStepRecord | null
  busy?: boolean
  error?: string | null
  readOnly?: boolean
}>()

defineEmits<{ done: []; undo: [] }>()

const preservativeJuices = computed(() => juicesWithPreservatives(props.rows))

/** "SG 1.050" for a juice, "100% sugar" for what is weighed; '' when unknown. */
const strengthOf = (row: BatchMustRow) => {
  if (isLitres(row)) return row.potential ? `SG ${row.potential.toFixed(3)}` : ''
  return row.yield_ ? `${row.yield_}% sugar` : ''
}
</script>

<template>
  <p class="mb-3 text-sm text-muted-foreground">
    Get the juice into a sanitised fermenter and stir in the sugar, dissolved in a little warm
    juice first. Then measure, before anything else goes in.
  </p>

  <!-- What goes in: the batch's own juice and sugar rows -->
  <div class="mb-3" data-testid="must-bill">
    <p class="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">
      Juice and sugars
    </p>
    <ul class="space-y-1 text-sm">
      <li
        v-for="(row, index) in rows"
        :key="row.id ?? index"
        class="flex flex-wrap items-baseline justify-between gap-x-3"
      >
        <span>
          {{ row.name || 'Unnamed' }}
          <span v-if="strengthOf(row)" class="text-xs text-muted-foreground"> · {{ strengthOf(row) }}</span>
          <span v-if="row.pasteurised" class="text-xs text-muted-foreground"> · pasteurised</span>
          <span v-if="row.not_fermentable" class="text-xs text-muted-foreground"> · not fermented</span>
        </span>
        <span class="font-medium tabular-nums">{{ mustAmount(row) }}</span>
      </li>
      <li v-if="!rows.length" class="text-xs text-muted-foreground">
        No juice or sugar on this batch. Add it on the recipe before the batch is made.
      </li>
    </ul>
  </div>

  <!-- A juice with a preservative may never start: said before it is poured -->
  <div
    v-if="preservativeJuices.length"
    class="mb-3 flex gap-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950/30 dark:text-amber-200"
    role="alert"
    data-testid="must-preservative-warning"
  >
    <Icon name="lucide:alert-triangle" class="mt-0.5 h-4 w-4 shrink-0" />
    <div>
      <p class="font-medium">
        {{ preservativeJuices.map((juice) => juice.name || 'A juice').join(', ') }}
      </p>
      <p>{{ PRESERVATIVE_WARNING }}</p>
    </div>
  </div>

  <div class="space-y-2.5">
    <BrewDayVolumePrompt
      :batch="batch"
      :state="state"
      volume-key="fermenter_volume_l"
      label="Must in the fermenter"
      hint="What is in the fermenter once the juice and the sugar are in, read off its scale."
    />
    <BrewDayVolumePrompt
      :batch="batch"
      :state="state"
      volume-key="measured_og"
      label="Measured OG"
      hint="The must's gravity with the sugar dissolved and before the yeast, as a specific gravity (1.050)."
    />
  </div>

  <div class="mt-3">
    <MustStepDone
      v-if="record"
      label="Must ready"
      :when="formatStepMoment(record.done_at)"
      :busy="busy"
      :read-only="readOnly"
      test-id="must-prepare"
      @undo="$emit('undo')"
    />
    <Button
      v-else-if="!readOnly"
      type="button"
      class="min-h-11 w-full sm:w-auto"
      :disabled="busy"
      data-testid="must-prepare-record"
      @click="$emit('done')"
    >
      <Icon name="mdi:check" class="mr-2 h-4 w-4" />
      {{ busy ? 'Saving...' : 'Must is ready' }}
    </Button>
    <p v-if="error" class="mt-1 text-sm text-destructive" role="alert" data-testid="must-prepare-error">
      {{ error }}
    </p>
  </div>
</template>
