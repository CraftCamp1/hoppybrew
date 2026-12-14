<script setup lang="ts">
/**
 * The Dilution tab's card on the Tools page.
 *
 * Extracted from pages/tools.vue (#66). Presentational: the boxes are
 * `v-model`s and the page's useDilutionCalculator does the asking.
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
import CalculatorStatus from '~/components/tools/CalculatorStatus.vue'

defineProps<{
  /** Water to add and final volume as printed: numbers, or dashes. */
  dilutionWater: { volume: string; finalVolume: string }
  /** Both gravities have to be above 1.000; said instead of asked. */
  impossible: boolean
  loading: boolean
  missing: string | null
  error: string | null
  /** True when an earlier answer is still on screen. */
  stale: boolean
}>()

const currentGravity = defineModel<number>('currentGravity')
const currentVolume = defineModel<number>('currentVolume')
const targetGravityDilute = defineModel<number>('targetGravityDilute')
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle>Dilution Calculator</CardTitle>
      <CardDescription
        >Calculate water needed to dilute wort</CardDescription
      >
    </CardHeader>
    <CardContent class="space-y-4">
      <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div class="space-y-2">
          <Label for="currentGravity">Current Gravity</Label>
          <Input
            id="currentGravity"
            v-model.number="currentGravity"
            type="number"
            step="0.001"
          />
        </div>
        <div class="space-y-2">
          <Label for="currentVolume">Current Volume (L)</Label>
          <Input
            id="currentVolume"
            v-model.number="currentVolume"
            type="number"
            step="0.1"
          />
        </div>
        <div class="space-y-2">
          <Label for="targetGravityDilute">Target Gravity</Label>
          <Input
            id="targetGravityDilute"
            v-model.number="targetGravityDilute"
            type="number"
            step="0.001"
          />
        </div>
      </div>
      <div class="pt-4 border-t">
        <div class="text-center space-y-3">
          <p class="text-sm text-muted-foreground">Water to Add</p>
          <div
            class="flex justify-center gap-8 transition-opacity"
            :class="{ 'opacity-50': loading }"
          >
            <div>
              <p
                class="text-3xl font-bold text-primary"
                data-testid="dilution-volume"
              >
                {{ dilutionWater.volume }}
              </p>
              <p class="text-sm text-muted-foreground">Liters</p>
            </div>
            <div>
              <p class="text-sm text-muted-foreground mt-2">
                Final Volume: {{ dilutionWater.finalVolume }} L
              </p>
            </div>
          </div>
          <CalculatorStatus
            name="dilution"
            :missing="missing"
            :error="error"
            :stale="stale"
          />
          <p
            v-if="impossible"
            class="text-sm text-muted-foreground"
            data-testid="dilution-impossible"
          >
            Both gravities have to be above 1.000: water has no sugar in
            it to dilute, and wort cannot be diluted down to water.
          </p>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
