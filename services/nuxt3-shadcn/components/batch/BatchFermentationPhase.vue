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
      :steps-revision="stepsRevision"
      @update-pitch-time="updatePitchTime"
    />

    <!-- The optional steps between a finished fermentation and packaging, for
         a drink that has them: a cider's Stabilise and Back-sweeten
         (finishing/AfterFermentation.vue). A beer has none. -->
    <AfterFermentation
      v-if="hasFinishingSteps"
      :batch="batch"
      :read-only="readOnly"
      @changed="$emit('refetch')"
      @steps-changed="onStepsChanged"
    />

    <!-- Moving the batch on: a row of buttons, not a card (owner, 7 Dec 2026 --
         the chart is the page, and a full card for two buttons pushed it down).
         Kegging or bottling is the step into conditioning (2.3.0): "Keg or
         bottle it" records how, and moves the batch on in the same save. -->
    <div
      class="flex flex-wrap items-center justify-end gap-2"
      data-testid="progress-batch"
    >
      <span class="mr-auto text-xs text-muted-foreground">
        Next stage: conditioning, in the keg or the bottle.
      </span>
      <Button
        size="sm"
        variant="outline"
        title="Move this batch into conditioning now and record how it was packaged later"
        data-testid="start-conditioning"
        @click="$emit('start-conditioning')"
      >
        <Icon name="mdi:arrow-right" class="mr-2 h-4 w-4" />
        Move to conditioning
      </Button>
      <Button
        size="sm"
        variant="default"
        title="Record the kegs or bottles and move this batch into conditioning"
        :disabled="!canPackage"
        data-testid="open-packaging-sheet"
        @click="showPackagingSheet = true"
      >
        <Icon name="mdi:bottle-wine" class="mr-2 h-4 w-4" />
        Keg or bottle it
      </Button>
    </div>

    <BatchPackagingSheet
      v-model:open="showPackagingSheet"
      :batch="batch"
      @packaged="$emit('packaged')"
    />
  </div>
</template>

<script setup lang="ts">
import { Button } from '@/components/ui/button'
import { Icon } from '#components'
import { computed, onMounted, ref, watch } from 'vue'
import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import BatchPackagingSheet from '@/components/batch/BatchPackagingSheet.vue'
import AfterFermentation from '@/components/batch/finishing/AfterFermentation.vue'
import type { FermentationPlan } from '@/composables/useFermentationSeries'
import type { Batch } from '@/composables/useBatches'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { useFermentationReadings } from '@/composables/useFermentationReadings'
import { beverageSteps } from '@/lib/beverageTypes'

const props = defineProps<{
  batch: Batch
  /** Bumped by the page when it saved a note from the header menu (#550). */
  notesRevision?: number
}>()

const { getFermentationPlan } = useFermentationReadings()
const { readOnly } = useCurrentUser()

/** Whether this drink has steps after fermentation (lib/beverageTypes.ts). */
const hasFinishingSteps = computed(
  () => beverageSteps(props.batch?.beverage_type, 'fermenting').length > 0
)
/**
 * A step was recorded or taken back: the tracker reads its notes and its
 * chart again (the ABV line is counted differently from a back-sweetening
 * on), and the page its tasks.
 */
const stepsRevision = ref(0)
function onStepsChanged() {
  stepsRevision.value += 1
  emit('steps-changed')
}

/**
 * The packaging sheet. Viewing a phase is not being in it: the endpoint
 * moves only a fermenting batch on, so the button waits for one.
 */
const showPackagingSheet = ref(false)
const canPackage = computed(() => props.batch?.status === 'fermenting')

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
  /** The plain move into conditioning; the record can follow later. */
  'start-conditioning': []
  /** Kegged or bottled through the sheet; the parent refetches. */
  packaged: []
  // Used for one thing only: a corrected pitch time (`updatePitchTime`). It
  // must never carry `status`: `PUT /batches/{id}` refuses it (#399).
  'update-batch': [data: Partial<Batch>]
  /** A row or a step of the After fermentation card changed: read the batch again. */
  refetch: []
  /** A step was recorded or taken back: its task changed. */
  'steps-changed': []
}>()

/** A corrected pitch time goes through the batch update like any field. */
const updatePitchTime = (value: string | null) => {
  savingPitch.value = true
  emit('update-batch', { fermentation_started_at: value })
}
</script>
