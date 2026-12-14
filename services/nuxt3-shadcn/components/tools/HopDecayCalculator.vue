<script setup lang="ts">
/**
 * The Hop Decay tab's card on the Tools page (#42).
 *
 * Extracted from pages/tools.vue (#66). Presentational: the boxes are
 * `v-model`s and the page's useHopDecayCalculator does the asking.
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
  /** Current alpha and % remaining as printed: numbers, or dashes. */
  currentAlpha: string
  remaining: string
  /** The compensated dose, when the optional boxes are filled in. */
  dose: { weight: string; factor: string } | null
  loading: boolean
  missing: string | null
  error: string | null
  /** True when an earlier answer is still on screen. */
  stale: boolean
}>()

const hopOriginalAlpha = defineModel<number>('originalAlpha')
const hopHsi = defineModel<number>('hsi')
const hopDaysStored = defineModel<number>('daysStored')
const hopStorageTemp = defineModel<number>('storageTemp')
const hopRecipeWeight = defineModel<number>('recipeWeight')
const hopRefAlpha = defineModel<number>('refAlpha')
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle>Hop Alpha-Acid Decay</CardTitle>
      <CardDescription>
        Estimate an aged hop lot's current alpha acid, and the compensated
        dose to keep a recipe's bitterness.
      </CardDescription>
    </CardHeader>
    <CardContent class="space-y-4">
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div class="space-y-2">
          <Label for="hop-orig-aa">Original Alpha Acid (%)</Label>
          <Input id="hop-orig-aa" v-model.number="hopOriginalAlpha" type="number" step="0.1" />
        </div>
        <div class="space-y-2">
          <Label for="hop-hsi">HSI — % lost in 6 months @ 20°C</Label>
          <Input id="hop-hsi" v-model.number="hopHsi" type="number" step="1" />
        </div>
        <div class="space-y-2">
          <Label for="hop-days">Days Stored</Label>
          <Input id="hop-days" v-model.number="hopDaysStored" type="number" step="1" />
        </div>
        <div class="space-y-2">
          <Label for="hop-temp">Storage Temp (°C)</Label>
          <Input id="hop-temp" v-model.number="hopStorageTemp" type="number" step="1" />
        </div>
      </div>

      <div class="pt-4 border-t grid grid-cols-2 gap-4 text-center">
        <div>
          <p class="text-sm text-muted-foreground mb-1">Current Alpha Acid</p>
          <p
            class="text-4xl font-bold text-primary transition-opacity"
            :class="{ 'opacity-50': loading }"
            data-testid="hop-current-alpha"
          >
            {{ currentAlpha }}%
          </p>
        </div>
        <div>
          <p class="text-sm text-muted-foreground mb-1">Remaining</p>
          <p class="text-4xl font-bold" data-testid="hop-remaining">
            {{ remaining }}%
          </p>
        </div>
      </div>
      <CalculatorStatus
        name="hop"
        class="text-center"
        :missing="missing"
        :error="error"
        :stale="stale"
      />

      <div class="pt-4 border-t space-y-4">
        <p class="text-sm font-medium">Dose compensation (optional)</p>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div class="space-y-2">
            <Label for="hop-recipe-wt">Recipe hop weight (g)</Label>
            <Input id="hop-recipe-wt" v-model.number="hopRecipeWeight" type="number" step="1" />
          </div>
          <div class="space-y-2">
            <Label for="hop-ref-aa">Recipe reference Alpha (%)</Label>
            <Input id="hop-ref-aa" v-model.number="hopRefAlpha" type="number" step="0.1" />
          </div>
        </div>
        <div v-if="dose" class="text-center" data-testid="hop-dose">
          <p class="text-sm text-muted-foreground mb-1">
            Use this much of the aged lot for the same bitterness
          </p>
          <p class="text-3xl font-bold text-primary">{{ dose.weight }} g</p>
          <p class="text-xs text-muted-foreground mt-1">
            ({{ dose.factor }}× the recipe weight)
          </p>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
