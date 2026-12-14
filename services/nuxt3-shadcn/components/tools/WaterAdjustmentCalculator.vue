<script setup lang="ts">
/**
 * The Water Adjust tab's card on the Tools page: source and target water,
 * the batch volume and grain bill, and the results.
 *
 * Extracted from pages/tools.vue (#66). Presentational: the profiles, volume
 * and grain bill are `v-model`s (edited in place, as before) and the page's
 * useWaterAdjustment computes the salts and asks for the mash pH.
 */
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '~/components/ui/card'
import { Input } from '~/components/ui/input'
import { Label } from '~/components/ui/label'
import WaterIonInputs from '~/components/tools/WaterIonInputs.vue'
import MashGristEditor from '~/components/tools/MashGristEditor.vue'
import WaterAdjustmentResults from '~/components/tools/WaterAdjustmentResults.vue'
import type { WaterAdjustmentResult, WaterIonProfile } from '@/composables/waterSalts'
import type { MashMalt, MashPhResponse } from '@/composables/useWaterAdjustment'

defineProps<{
  waterMissing: string | null
  waterAdjustments: WaterAdjustmentResult
  mashPhFigure: string
  mashPhResult: MashPhResponse | null
  mashPhLoading: boolean
  mashPhError: string | null
  mashPhVerdict: string
}>()

const sourceWater = defineModel<WaterIonProfile>('sourceWater', { required: true })
const targetWater = defineModel<WaterIonProfile>('targetWater', { required: true })
const waterVolume = defineModel<number>('waterVolume', { required: true })
const mashGrist = defineModel<MashMalt[]>('mashGrist', { required: true })

const emit = defineEmits<{
  'add-malt': []
  'remove-malt': [index: number]
}>()
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle>Water Adjustment Calculator</CardTitle>
      <CardDescription
        >Calculate brewing salt additions to achieve target water
        profile</CardDescription
      >
    </CardHeader>
    <CardContent class="space-y-6">
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <!-- Source Water Profile -->
        <WaterIonInputs
          v-model:profile="sourceWater"
          title="Source Water Profile (ppm)"
          id-prefix="src"
        />

        <!-- Target Water Profile -->
        <WaterIonInputs
          v-model:profile="targetWater"
          title="Target Water Profile (ppm)"
          id-prefix="tgt"
        />
      </div>

      <!-- Batch Parameters -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4 pt-4 border-t">
        <div class="space-y-2">
          <Label for="waterVolume">Water Volume (L)</Label>
          <Input
            id="waterVolume"
            v-model.number="waterVolume"
            type="number"
            step="0.1"
            min="1"
          />
          <p class="text-xs text-muted-foreground">
            The mash pH estimate treats this as the mash water for the
            grain bill beside it.
          </p>
        </div>
        <MashGristEditor
          v-model:grist="mashGrist"
          @add="emit('add-malt')"
          @remove="(index) => emit('remove-malt', index)"
        />
      </div>

      <!-- Results -->
      <WaterAdjustmentResults
        :water-missing="waterMissing"
        :water-adjustments="waterAdjustments"
        :water-volume="waterVolume"
        :mash-ph-figure="mashPhFigure"
        :mash-ph-result="mashPhResult"
        :mash-ph-loading="mashPhLoading"
        :mash-ph-error="mashPhError"
        :mash-ph-verdict="mashPhVerdict"
      />
    </CardContent>
  </Card>
</template>
