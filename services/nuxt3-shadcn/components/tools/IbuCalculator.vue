<script setup lang="ts">
/**
 * The IBU tab's card on the Tools page (Tinseth).
 *
 * Extracted from pages/tools.vue (#66). Presentational: the boxes are
 * `v-model`s and the page's useIbuCalculator does the asking.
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
  /** The answer as printed: a number, or a dash. */
  ibu: string
  loading: boolean
  missing: string | null
  error: string | null
  /** True when an earlier answer is still on screen. */
  stale: boolean
}>()

const alphaAcid = defineModel<number>('alphaAcid')
const hopWeight = defineModel<number>('hopWeight')
const boilTime = defineModel<number>('boilTime')
const batchSize = defineModel<number>('batchSize')
const boilGravity = defineModel<number>('boilGravity')
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle>IBU Calculator (Tinseth)</CardTitle>
      <CardDescription
        >Calculate bitterness from hop additions</CardDescription
      >
    </CardHeader>
    <CardContent class="space-y-4">
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div class="space-y-2">
          <Label for="alpha">Alpha Acid (%)</Label>
          <Input
            id="alpha"
            v-model.number="alphaAcid"
            type="number"
            step="0.1"
          />
        </div>
        <div class="space-y-2">
          <Label for="hopWeight">Hop Weight (g)</Label>
          <Input
            id="hopWeight"
            v-model.number="hopWeight"
            type="number"
            step="1"
          />
        </div>
        <div class="space-y-2">
          <Label for="boilTime">Boil Time (min)</Label>
          <Input id="boilTime" v-model.number="boilTime" type="number" />
        </div>
        <div class="space-y-2">
          <Label for="batchSize">Batch Size (L)</Label>
          <Input
            id="batchSize"
            v-model.number="batchSize"
            type="number"
            step="0.1"
          />
        </div>
        <div class="space-y-2">
          <Label for="boilGravity">Boil Gravity</Label>
          <Input
            id="boilGravity"
            v-model.number="boilGravity"
            type="number"
            step="0.001"
          />
        </div>
      </div>
      <div class="pt-4 border-t">
        <div class="text-center">
          <p class="text-sm text-muted-foreground mb-2">
            International Bitterness Units
          </p>
          <p
            class="text-4xl font-bold text-primary transition-opacity"
            :class="{ 'opacity-50': loading }"
            data-testid="ibu"
          >
            {{ ibu }} IBU
          </p>
          <CalculatorStatus
            name="ibu"
            class="mt-2"
            :missing="missing"
            :error="error"
            :stale="stale"
          />
        </div>
      </div>
    </CardContent>
  </Card>
</template>
