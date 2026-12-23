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
 */
import { computed, ref, watch } from 'vue'
import { Icon } from '#components'
import { Button } from '@/components/ui/button'
import ExpectedFlavours from '@/components/flavour/ExpectedFlavours.vue'
import type { FermentationPlan } from '@/composables/useFermentationSeries'
import { useFermentationReadings } from '@/composables/useFermentationReadings'
import type { Batch } from '@/composables/useBatches'
import { batchFlavourInput, tastedFlavours } from '@/lib/flavours/expected'

const props = defineProps<{
  batch: Partial<Batch>
  /** Offer to write down what was tasted; the page opens its tasting sheet. */
  canTaste?: boolean
}>()
defineEmits<{ taste: [] }>()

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
const tasted = computed(() => tastedFlavours(props.batch))
</script>

<template>
  <div class="space-y-4">
    <ExpectedFlavours :input="input" :tasted="tasted" />
    <Button v-if="canTaste" type="button" variant="outline" size="sm" class="pointer-coarse:min-h-10" data-testid="flavour-taste" @click="$emit('taste')">
      <Icon name="mdi:pencil" class="mr-2 h-4 w-4" aria-hidden="true" />
      {{ tasted.length ? 'Edit what you tasted' : 'Add what you tasted' }}
    </Button>
  </div>
</template>
