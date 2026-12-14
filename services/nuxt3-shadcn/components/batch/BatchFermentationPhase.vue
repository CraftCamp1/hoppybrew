<template>
  <div class="space-y-6">
    <!-- Trend first (owner, 7 Dec 2026): the tracker is the page -- the chart
         with the plan drawn behind it, a one-line status strip, and the plan's
         own cards (with the pitch time) in its Plan view. -->
    <FermentationTracker
      :batch-id="batch.id"
      :plan="plan"
      :started-at="batch.fermentation_started_at ?? null"
      :saving-pitch="savingPitch"
      :as-brewed="batch.as_brewed ?? null"
      :notes-revision="notesRevision"
      @update-pitch-time="updatePitchTime"
    />

    <!-- Moving the batch on: a row of buttons, not a card (owner, 7 Dec 2026 --
         the chart is the page, and a full card for two buttons pushed it down). -->
    <div
      class="flex flex-wrap items-center justify-end gap-2"
      data-testid="progress-batch"
    >
      <span class="mr-auto text-xs text-muted-foreground">
        Next stage: both buttons move this batch into conditioning.
      </span>
      <Button
        size="sm"
        variant="default"
        title="Move this batch into conditioning"
        @click="$emit('start-conditioning')"
      >
        <Icon name="mdi:snowflake" class="mr-2 h-4 w-4" />
        Start Conditioning
      </Button>
      <!--
        "Package Beer" used to jump straight to the packaging status, which
        the workflow does not allow from fermenting and which left no audit
        row (#399). A batch reaches packaging from conditioning, through the
        packaging sheet (T7b2), so what this button can honestly do today is
        start conditioning -- and that is what "Start Conditioning" above
        already does. Kept as a second route to the same place because it is
        the button a brewer standing at the fermenter with bottles in hand
        reaches for, with the label saying what actually happens.
      -->
      <Button
        size="sm"
        variant="outline"
        title="Packaging is recorded once the beer has conditioned; this starts conditioning"
        @click="packageBeer"
      >
        <Icon name="mdi:bottle-wine" class="mr-2 h-4 w-4" />
        Ready to Package
      </Button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Button } from '@/components/ui/button'
import { Icon } from '#components'
import { onMounted, ref, watch } from 'vue'
import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import type { FermentationPlan } from '@/composables/useFermentationSeries'
import type { Batch } from '@/composables/useBatches'
import { useFermentationReadings } from '@/composables/useFermentationReadings'

const props = defineProps<{
  batch: Batch
  /** Bumped by the page when it saved a note from the header menu (#550). */
  notesRevision?: number
}>()

const { getFermentationPlan } = useFermentationReadings()

// The plan is computed by the server from the profile and the pitch time, so
// it is refetched whenever the batch is reloaded (the page replaces the batch
// object after every save, including a failed one -- which is also what
// re-enables the Save button).
const plan = ref<FermentationPlan | null>(null)
const savingPitch = ref(false)

const fetchPlan = async () => {
  try {
    // A refused request (ApiError) and no answer at all both land below.
    const body = await getFermentationPlan<FermentationPlan | null>(props.batch.id)
    // Anything but a plan object (an old server, a stubbed test) means none.
    plan.value = body && typeof body === 'object' && Array.isArray(body.steps) ? body : null
  } catch (err) {
    // Readings without a plan are still the point of this page.
    console.error('Error fetching fermentation plan:', err)
    plan.value = null
  }
}

onMounted(fetchPlan)
watch(
  () => props.batch,
  () => {
    savingPitch.value = false
    fetchPlan()
  }
)

const emit = defineEmits<{
  'start-conditioning': []
  // Used for one thing only: a corrected pitch time (`updatePitchTime`). It
  // must never carry `status` again -- see `packageBeer`.
  'update-batch': [data: Partial<Batch>]
}>()

/** A corrected pitch time goes through the batch update like any field. */
const updatePitchTime = (value: string | null) => {
  savingPitch.value = true
  emit('update-batch', { fermentation_started_at: value })
}

/**
 * Move the batch on through the validated status endpoint, not through
 * `update-batch`.
 *
 * This used to be `emit('update-batch', { status: 'packaging' })`, which went
 * to `PUT /batches/{id}` -- a path with no state-machine check and no history
 * row -- and made a `fermenting -> packaging` jump the transitions map does
 * not allow, skipping conditioning entirely (#399). `PUT /batches/{id}` now
 * refuses `status` with a 422, so this had to move regardless; the smallest
 * correct destination today is conditioning, and the packaging sheet that
 * belongs at the end of it is T7b2.
 */
const packageBeer = () => {
  emit('start-conditioning')
}
</script>
