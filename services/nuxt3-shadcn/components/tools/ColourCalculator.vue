<script setup lang="ts">
/**
 * The Colour tab's card on the Tools page (Morey).
 *
 * Extracted from pages/tools.vue (#66). Presentational: the boxes and the
 * colour scale are `v-model`s and the page's useColourCalculator does the
 * asking.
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
import type { ColourUnit } from '@/lib/colour'

defineProps<{
  /** EBC and SRM as printed: a number, or a dash. */
  ebc: string
  srm: string
  /** Swatch colour; `transparent` when there is no answer. */
  srmColor: string
  loading: boolean
  missing: string | null
  error: string | null
  /** True when an earlier answer is still on screen. */
  stale: boolean
}>()

const grainColor = defineModel<number>('grainColor')
const grainColorUnit = defineModel<ColourUnit>('grainColorUnit')
const grainWeight = defineModel<number>('grainWeight')
const batchSizeSRM = defineModel<number>('batchSizeSrm')
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle>Beer Colour Calculator (Morey)</CardTitle>
      <CardDescription
        >Estimate beer colour from the grain bill</CardDescription
      >
    </CardHeader>
    <CardContent class="space-y-4">
      <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div class="space-y-2">
          <Label for="grainColor">Grain Colour</Label>
          <div class="flex gap-2">
            <Input
              id="grainColor"
              v-model.number="grainColor"
              type="number"
              step="0.1"
            />
            <select
              id="grainColorUnit"
              v-model="grainColorUnit"
              aria-label="Grain colour scale"
              class="flex h-10 rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-sm"
            >
              <option value="ebc">EBC</option>
              <option value="lovibond">°L</option>
              <option value="srm">SRM</option>
            </select>
          </div>
        </div>
        <div class="space-y-2">
          <Label for="grainWeight">Grain Weight (kg)</Label>
          <Input
            id="grainWeight"
            v-model.number="grainWeight"
            type="number"
            step="0.1"
          />
        </div>
        <div class="space-y-2">
          <Label for="batchSizeSRM">Batch Size (L)</Label>
          <Input
            id="batchSizeSRM"
            v-model.number="batchSizeSRM"
            type="number"
            step="0.1"
          />
        </div>
      </div>
      <p class="text-sm text-muted-foreground">
        Pick the scale your malt is labelled in: European maltsters use
        EBC, American ones degrees Lovibond. The Morey equation takes
        Lovibond, and the conversion is done for you.
      </p>
      <div class="pt-4 border-t">
        <!-- EBC leads, as it has since T12; SRM is beside it because
             Morey's equation produces SRM and the swatch palette is
             indexed by it. -->
        <div class="text-center space-y-3">
          <p class="text-sm text-muted-foreground">Estimated Colour</p>
          <p
            class="text-4xl font-bold text-primary transition-opacity"
            :class="{ 'opacity-50': loading }"
            data-testid="ebc"
          >
            {{ ebc }} EBC
          </p>
          <p class="text-sm text-muted-foreground" data-testid="srm">
            {{ srm }} SRM
          </p>
          <CalculatorStatus
            name="colour"
            :missing="missing"
            :error="error"
            :stale="stale"
          />
          <div class="flex justify-center">
            <div
              class="w-32 h-32 rounded-lg border-2 border-input"
              :style="{ backgroundColor: srmColor }"
            ></div>
          </div>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
