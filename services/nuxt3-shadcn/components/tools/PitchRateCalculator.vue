<script setup lang="ts">
/**
 * The Yeast tab's card on the Tools page: required cells and packages.
 *
 * Extracted from pages/tools.vue (#66). Presentational: the boxes are
 * `v-model`s and the page's usePitchRateCalculator does the asking.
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
import type { PitchYeastType } from '@/composables/usePitchRateCalculator'

defineProps<{
  /** Cells and packages as printed: numbers, or dashes. */
  yeastCells: { billion: string; packages: string }
  loading: boolean
  missing: string | null
  error: string | null
  /** True when an earlier answer is still on screen. */
  stale: boolean
}>()

const targetGravity = defineModel<number>('targetGravity')
const batchVolumeYeast = defineModel<number>('batchVolumeYeast')
const yeastType = defineModel<PitchYeastType>('yeastType')
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle>Yeast Pitch Rate Calculator</CardTitle>
      <CardDescription
        >Calculate required yeast cells for healthy
        fermentation</CardDescription
      >
    </CardHeader>
    <CardContent class="space-y-4">
      <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div class="space-y-2">
          <Label for="targetGravity">Target Gravity</Label>
          <Input
            id="targetGravity"
            v-model.number="targetGravity"
            type="number"
            step="0.001"
          />
        </div>
        <div class="space-y-2">
          <Label for="batchVolumeYeast">Batch Volume (L)</Label>
          <Input
            id="batchVolumeYeast"
            v-model.number="batchVolumeYeast"
            type="number"
            step="0.1"
          />
        </div>
        <div class="space-y-2">
          <Label for="yeastType">Yeast Type</Label>
          <select
            id="yeastType"
            v-model="yeastType"
            class="flex h-10 w-full rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-sm"
          >
            <option value="ale">Ale</option>
            <option value="lager">Lager</option>
            <option value="high-gravity">High Gravity</option>
          </select>
        </div>
      </div>
      <div class="pt-4 border-t">
        <div class="text-center space-y-3">
          <p class="text-sm text-muted-foreground">
            Required Yeast Cells
          </p>
          <div
            class="flex justify-center gap-8 transition-opacity"
            :class="{ 'opacity-50': loading }"
          >
            <div>
              <p
                class="text-3xl font-bold text-primary"
                data-testid="yeast-billion"
              >
                {{ yeastCells.billion }}
              </p>
              <p class="text-sm text-muted-foreground">Billion Cells</p>
            </div>
            <div>
              <p
                class="text-3xl font-bold text-primary"
                data-testid="yeast-packages"
              >
                {{ yeastCells.packages }}
              </p>
              <p class="text-sm text-muted-foreground">
                Packages (≈100B each)
              </p>
            </div>
          </div>
          <CalculatorStatus
            name="yeast"
            :missing="missing"
            :error="error"
            :stale="stale"
          />
        </div>
      </div>
    </CardContent>
  </Card>
</template>
