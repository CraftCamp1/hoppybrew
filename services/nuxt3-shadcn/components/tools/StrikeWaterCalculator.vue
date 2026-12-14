<script setup lang="ts">
/**
 * The Strike Water tab's card on the Tools page.
 *
 * Extracted from pages/tools.vue (#66). Presentational: the boxes are
 * `v-model`s and the page's useStrikeWaterCalculator does the asking.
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
  /** Volume and temperature as printed: numbers, or dashes. */
  strikeWater: { volume: string; temperature: string }
  loading: boolean
  missing: string | null
  error: string | null
  /** True when an earlier answer is still on screen. */
  stale: boolean
}>()

const grainTemp = defineModel<number>('grainTemp')
const targetTemp = defineModel<number>('targetTemp')
const grainWeightKg = defineModel<number>('grainWeightKg')
const waterToGrainRatio = defineModel<number>('waterToGrainRatio')
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle>Strike Water Calculator</CardTitle>
      <CardDescription
        >Calculate strike water temperature for mashing</CardDescription
      >
    </CardHeader>
    <CardContent class="space-y-4">
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div class="space-y-2">
          <Label for="grainTemp">Grain Temperature (°C)</Label>
          <Input
            id="grainTemp"
            v-model.number="grainTemp"
            type="number"
          />
        </div>
        <div class="space-y-2">
          <Label for="targetTemp">Target Mash Temperature (°C)</Label>
          <Input
            id="targetTemp"
            v-model.number="targetTemp"
            type="number"
          />
        </div>
        <div class="space-y-2">
          <Label for="grainWeightKg">Grain Weight (kg)</Label>
          <Input
            id="grainWeightKg"
            v-model.number="grainWeightKg"
            type="number"
            step="0.1"
          />
        </div>
        <div class="space-y-2">
          <Label for="waterToGrainRatio"
            >Water to Grain Ratio (L/kg)</Label
          >
          <Input
            id="waterToGrainRatio"
            v-model.number="waterToGrainRatio"
            type="number"
            step="0.1"
          />
        </div>
      </div>
      <div class="pt-4 border-t">
        <div class="text-center space-y-3">
          <p class="text-sm text-muted-foreground">
            Strike Water Requirements
          </p>
          <div
            class="flex justify-center gap-8 transition-opacity"
            :class="{ 'opacity-50': loading }"
          >
            <div>
              <p
                class="text-3xl font-bold text-primary"
                data-testid="strike-volume"
              >
                {{ strikeWater.volume }}
              </p>
              <p class="text-sm text-muted-foreground">Liters</p>
            </div>
            <div>
              <p
                class="text-3xl font-bold text-primary"
                data-testid="strike-temperature"
              >
                {{ strikeWater.temperature }}
              </p>
              <p class="text-sm text-muted-foreground">°C</p>
            </div>
          </div>
          <CalculatorStatus
            name="strike"
            :missing="missing"
            :error="error"
            :stale="stale"
          />
        </div>
      </div>
    </CardContent>
  </Card>
</template>
