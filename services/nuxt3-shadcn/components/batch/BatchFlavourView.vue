<script setup lang="ts">
/**
 * The expected flavours of a batch, next to what was tasted in it. On the
 * conditioning page it is a view beside Trend and Readings; Planning and the
 * completed batch have it folded.
 *
 * All of it comes from the batch the page already has, but for the
 * temperature: a wheat beer yeast makes other flavours at 17 degrees than at
 * 23, and that is in the fermentation plan. Without a plan, or offline, it is
 * worked out without a temperature.
 *
 * Each of the batch's dated tastings is compared with what was expected on its
 * own day. The buttons open the tasting sheet: a new tasting, or the latest.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { Icon } from '#components'
import BatchTasteSheet from '@/components/batch/BatchTasteSheet.vue'
import { Button } from '@/components/ui/button'
import ExpectedFlavours from '@/components/flavour/ExpectedFlavours.vue'
import type { FermentationPlan } from '@/composables/useFermentationSeries'
import { useFermentationReadings } from '@/composables/useFermentationReadings'
import type { Batch } from '@/composables/useBatches'
import { useBatchTastings } from '@/composables/useBatchTastings'
import { batchAge, batchFlavourInput, batchTastings } from '@/lib/flavours/expected'
import { tastingDate, type Tasting } from '@/lib/tastings'

const props = defineProps<{
  batch: Partial<Batch>
  /** Offer to write down what was tasted. */
  canTaste?: boolean
  /** The storage temperature somebody read last, where the page has it. */
  storageReading?: number | null
}>()
defineEmits<{
  /** A tasting was added, changed or deleted: the batch's own copy changed too. */
  'taste-saved': []
}>()

const { getFermentationPlan } = useFermentationReadings()
/** The first step's: the yeast makes most of its flavour in the first days. */
const temperature = ref<number | null>(null)
watch(
  () => [props.batch.id, props.batch.fermentation_profile_id],
  async ([id, profile]) => {
    temperature.value = null
    if (id == null || profile == null) return
    try {
      const plan = await getFermentationPlan<FermentationPlan | null>(id)
      const degrees = plan?.steps?.[0]?.temperature_c
      if (props.batch.id === id && typeof degrees === 'number') temperature.value = degrees
    } catch {
      // The view works without it.
    }
  },
  { immediate: true }
)

const input = computed(() => batchFlavourInput(props.batch, temperature.value))

const age = computed(() => batchAge(props.batch, props.storageReading ?? null))

const { tastings, latest, loaded, loadError, load } = useBatchTastings(() => props.batch.id)
onMounted(load)
watch(() => props.batch.id, load)
/** Offline: the batch's own copy of the latest. While they are read, nothing: the copy has no date. */
const tasted = computed(() => (loaded.value ? batchTastings(props.batch, tastings.value) : loadError.value ? batchTastings(props.batch) : []))

const sheetOpen = ref(false)
/** The tasting in the sheet; null is a new one. */
const editing = ref<Tasting | null>(null)
function openSheet(tasting: Tasting | null) {
  editing.value = tasting
  sheetOpen.value = true
}
</script>

<template>
  <div class="space-y-4">
    <ExpectedFlavours :input="input" :tastings="tasted" :age="age" />
    <div v-if="canTaste && batch.id != null" class="flex flex-wrap gap-2">
      <Button type="button" variant="outline" size="sm" class="pointer-coarse:min-h-11" data-testid="flavour-taste" @click="openSheet(null)">
        <Icon name="lucide:chart-pie" class="mr-2 h-4 w-4" aria-hidden="true" />
        Add a tasting
      </Button>
      <Button v-if="latest" type="button" variant="ghost" size="sm" class="pointer-coarse:min-h-11" data-testid="flavour-taste-edit" @click="openSheet(latest)">
        <Icon name="mdi:pencil" class="mr-2 h-4 w-4" aria-hidden="true" />
        Edit the latest ({{ tastingDate(latest) }})
      </Button>
      <BatchTasteSheet v-model:open="sheetOpen" :batch-id="batch.id" :tasting="editing" @saved="$emit('taste-saved')" />
    </div>
  </div>
</template>
