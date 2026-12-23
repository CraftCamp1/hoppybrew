<template>
  <div class="space-y-4">
    <!-- The page: one compact header, a view switch and the chosen view
         (Trend, Readings, Notes, Flavour, Setup). The tracker draws all of it. -->
    <FermentationTracker
      :batch-id="batch.id"
      phase="conditioning"
      :batch="batch"
      :steps-revision="stepsRevision"
      @finish="$emit('complete-batch')"
      @open-packaging="openPackaging"
      @open-conditioning="showConditioningSheet = true"
      @open-tasting="showTasteSheet = true"
    >
      <!-- A fermentable sweetener went in and the cider was not stabilised:
           the yeast can start again in the keg, and nothing here measures
           what it makes. -->
      <template v-if="batch.finishing?.warning" #below-header>
        <p
          class="flex items-start gap-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-900/20 dark:text-amber-200"
          role="alert"
          data-testid="conditioning-refermentation-warning"
        >
          <Icon name="mdi:alert" class="mt-0.5 h-4 w-4 shrink-0" />
          <span>{{ batch.finishing.warning }} {{ REFERMENTATION_CARBONATION_NOTE }}</span>
        </p>
      </template>
      <!-- Setup: a cider's Stabilise and Back-sweeten, the same card as on the
           Fermentation page, since many do both in the keg. -->
      <template v-if="hasFinishingSteps" #setup-extra>
        <AfterFermentation
          :batch="batch"
          :read-only="readOnly"
          @changed="$emit('refetch')"
          @steps-changed="onStepsChanged"
        />
      </template>
    </FermentationTracker>

    <BatchConditioningSheet
      v-model:open="showConditioningSheet"
      :batch="batch"
      @saved="$emit('conditioning-saved')"
    />

    <BatchTasteSheet
      v-model:open="showTasteSheet"
      :batch="batch"
      @saved="$emit('taste-saved')"
    />

    <BatchPackagingSheet
      v-model:open="showPackagingSheet"
      :batch="batch"
      :record-only="true"
      :preset="packagingPreset"
      @packaged="$emit('packaged')"
    />
  </div>
</template>

<script setup lang="ts">
/**
 * The conditioning phase.
 *
 * Kegging or bottling is the step from fermentation into conditioning, and
 * the beer conditions and carbonates in the keg or the bottle. The page has
 * the fermentation page's skeleton: one compact header, a view switch and
 * the chosen view, all drawn by `FermentationTracker` with
 * `phase="conditioning"`:
 *
 *  - **The header**: the day of conditioning and how the beer was packaged;
 *    the target temperature and pressure; the latest reading typed in; the
 *    estimated carbonation as a keg that fills up; Add reading and Finish.
 *  - **Trend**: temperature, pressure and the estimated carbonation curve
 *    from the day it was packaged.
 *  - **Readings** and **Notes**: those since conditioning started.
 *  - **Flavour**: what the beer should taste of, on the flavour wheel, next
 *    to what was tasted.
 *  - **Setup**: the packaging record (or the prompt for one), the
 *    carbonation guide, where the estimate starts, the dates and the notes.
 *
 * This component owns the three sheets the page opens -- the conditioning
 * sheet, the tasting sheet of the complete phase (a beer is tasted while it
 * carbonates too) and the packaging sheet in its record-only mode -- and passes the
 * page's events on: a saved record makes the parent refetch the batch, and
 * Finish asks it to move the batch to complete. No status leaves here
 * otherwise.
 *
 * What the page deliberately does not do:
 *
 *  - **Invent a date.** Every empty field reads "not recorded", and the day
 *    count is absent rather than 0 when there is no start date.
 *  - **Show the fermentation.** The hydrometer's readings, the gravity and
 *    the fermentation plan (cold crash and dry hop happen in the fermenter)
 *    stay on the fermentation page.
 *  - **Pass an estimate off as a measurement.** Nothing measures the CO2 in
 *    a keg; every figure made from the estimate is marked as one.
 */
import { computed, ref } from 'vue'
import { Icon } from '#components'
import BatchConditioningSheet from '@/components/batch/BatchConditioningSheet.vue'
import BatchPackagingSheet from '@/components/batch/BatchPackagingSheet.vue'
import BatchTasteSheet from '@/components/batch/BatchTasteSheet.vue'
import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import AfterFermentation from '@/components/batch/finishing/AfterFermentation.vue'
import type { PackagingPreset } from '@/composables/packagingSheet'
import type { Batch } from '@/composables/useBatches'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { beverageSteps } from '@/lib/beverageTypes'
import { REFERMENTATION_CARBONATION_NOTE } from '@/lib/finishing'

const props = defineProps<{ batch: Batch }>()

const emit = defineEmits<{
  /** A row or a step of the After fermentation card changed: read the batch again. */
  refetch: []
  /** A step was recorded or taken back: its task changed. */
  'steps-changed': []
  /** A packaging record was saved; the parent refetches the batch. */
  packaged: []
  /** The conditioning record was saved; the parent refetches the batch. */
  'conditioning-saved': []
  /** The tasting was saved; the parent refetches the batch. */
  'taste-saved': []
  /** Finish: the parent moves the batch to complete. */
  'complete-batch': []
  'update-batch': [data: Partial<Batch>]
}>()

const { readOnly } = useCurrentUser()

/** Whether this drink has steps after fermentation (lib/beverageTypes.ts). */
const hasFinishingSteps = computed(
  () => beverageSteps(props.batch?.beverage_type, 'fermenting').length > 0
)
/** A step was recorded or taken back: the tracker reads its notes again, the page its tasks. */
const stepsRevision = ref(0)
function onStepsChanged() {
  stepsRevision.value += 1
  emit('steps-changed')
}

const showConditioningSheet = ref(false)
const showTasteSheet = ref(false)
const showPackagingSheet = ref(false)
const packagingPreset = ref<PackagingPreset | null>(null)

/** Open the record-only packaging sheet, with "Kegs" or "Bottles" if picked. */
function openPackaging(preset: PackagingPreset | null) {
  packagingPreset.value = preset
  showPackagingSheet.value = true
}
</script>
