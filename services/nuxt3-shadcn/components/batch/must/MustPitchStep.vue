<script setup lang="ts">
/**
 * Pitch yeast: the batch's yeast, a warning while the wait after treating
 * the must is still running, and the record of the moment it went in.
 *
 * That moment is when fermentation started: the batch's
 * `fermentation_started_at` is taken from it when the batch moves on
 * (`modules/batch_service.py`).
 */
import { Button } from '@/components/ui/button'
import MustStepDone from '@/components/batch/must/MustStepDone.vue'
import type { BrewDayYeastLine } from '@/composables/brewDay'
import { formatCountdown, formatStepMoment, type BatchStepRecord } from '@/lib/batchSteps'
import { tx } from '@/lib/translate'

defineProps<{
  yeasts: readonly BrewDayYeastLine[]
  record: BatchStepRecord | null
  /** The record of treating the must, when it was treated. */
  treatRecord: BatchStepRecord | null
  /** What is left of the wait after treating, in milliseconds; 0 when over. */
  waitRemainingMs: number
  busy?: boolean
  error?: string | null
  readOnly?: boolean
}>()

defineEmits<{ done: []; undo: [] }>()
</script>

<template>
  <p class="mb-3 text-sm text-muted-foreground">
    Sprinkle or pour the yeast onto the must, fit the airlock, and note the moment: fermentation
    is counted from it.
  </p>

  <div class="mb-3" data-testid="must-yeast">
    <p class="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">Yeast</p>
    <ul class="space-y-1 text-sm">
      <li v-for="(yeast, index) in yeasts" :key="yeast.id ?? index">
        {{ yeast.name || 'Unnamed yeast' }}
        <span v-if="yeast.form || yeast.type" class="text-xs text-muted-foreground">
          · {{ [yeast.type, yeast.form].filter(Boolean).map((word) => tx(String(word))).join(', ') }}
        </span>
      </li>
      <li v-if="!yeasts.length" class="text-xs text-muted-foreground">No yeast on this batch.</li>
    </ul>
  </div>

  <!-- The Campden wait is still running: sulphite holds the pitched yeast back too -->
  <div
    v-if="!record && waitRemainingMs > 0"
    class="mb-3 flex gap-2 rounded-lg border border-warn/40 bg-warn/10 p-3 text-sm text-foreground"
    role="alert"
    data-testid="must-pitch-wait-warning"
  >
    <Icon name="lucide:alert-triangle" class="mt-0.5 h-4 w-4 shrink-0" />
    <div>
      <p class="font-medium">
        The wait after treating the must is not over: {{ formatCountdown(waitRemainingMs) }} to go<template
          v-if="formatStepMoment(treatRecord?.wait_until)"
        > (until {{ formatStepMoment(treatRecord?.wait_until) }})</template>.
      </p>
      <p>
        Sulphite still in the must holds your yeast back as well as the wild ones. Pitching now
        risks a slow or stuck start.
      </p>
    </div>
  </div>

  <MustStepDone
    v-if="record"
    label="Pitched"
    :when="formatStepMoment(record.done_at)"
    :busy="busy"
    :read-only="readOnly"
    test-id="must-pitch"
    @undo="$emit('undo')"
  />
  <Button
    v-else-if="!readOnly"
    type="button"
    class="min-h-11 w-full sm:w-auto"
    :disabled="busy"
    data-testid="must-pitch-record"
    @click="$emit('done')"
  >
    <Icon name="mdi:flask" class="mr-2 h-4 w-4" />
    {{ busy ? 'Saving...' : waitRemainingMs > 0 ? 'Yeast pitched anyway' : 'Yeast pitched' }}
  </Button>
  <p v-if="record" class="mt-2 text-xs text-muted-foreground">
    Start Fermentation below when the airlock is on: the batch counts its days from this moment.
  </p>
  <p v-if="error" class="mt-1 text-sm text-destructive" role="alert" data-testid="must-pitch-error">
    {{ error }}
  </p>
</template>
