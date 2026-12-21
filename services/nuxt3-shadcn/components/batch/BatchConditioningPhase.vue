<template>
  <div class="space-y-4">
    <!-- The page: one compact header, a view switch and the chosen view
         (Trend, Readings, Notes, Setup). The tracker draws all of it. -->
    <FermentationTracker
      :batch-id="batch.id"
      phase="conditioning"
      :batch="batch"
      @finish="$emit('complete-batch')"
      @open-packaging="openPackaging"
      @open-conditioning="showConditioningSheet = true"
    />

    <BatchConditioningSheet
      v-model:open="showConditioningSheet"
      :batch="batch"
      @saved="$emit('conditioning-saved')"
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
 *  - **Setup**: the packaging record (or the prompt for one), the
 *    carbonation guide, where the estimate starts, the dates and the notes.
 *
 * This component owns the two sheets the page opens -- the conditioning
 * sheet and the packaging sheet in its record-only mode -- and passes the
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
import { ref } from 'vue'
import BatchConditioningSheet from '@/components/batch/BatchConditioningSheet.vue'
import BatchPackagingSheet from '@/components/batch/BatchPackagingSheet.vue'
import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import type { PackagingPreset } from '@/composables/packagingSheet'
import type { Batch } from '@/composables/useBatches'

defineProps<{ batch: Batch }>()

defineEmits<{
  /** A packaging record was saved; the parent refetches the batch. */
  packaged: []
  /** The conditioning record was saved; the parent refetches the batch. */
  'conditioning-saved': []
  /** Finish: the parent moves the batch to complete. */
  'complete-batch': []
  'update-batch': [data: Partial<Batch>]
}>()

const showConditioningSheet = ref(false)
const showPackagingSheet = ref(false)
const packagingPreset = ref<PackagingPreset | null>(null)

/** Open the record-only packaging sheet, with "Kegs" or "Bottles" if picked. */
function openPackaging(preset: PackagingPreset | null) {
  packagingPreset.value = preset
  showPackagingSheet.value = true
}
</script>
