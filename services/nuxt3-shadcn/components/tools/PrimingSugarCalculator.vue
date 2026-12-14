<script setup lang="ts">
/**
 * The Priming tab's card on the Tools page.
 *
 * Extracted from pages/tools.vue (#66). Presentational: the boxes are
 * `v-model`s and the page's usePrimingSugarCalculator does the asking. It
 * keeps its own wording for loading and errors (it predates CalculatorStatus).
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
import type { PrimingSugarResponse } from '@/composables/usePrimingSugarCalculator'

defineProps<{
  /** The last good answer, kept on screen when a newer request fails. */
  result: PrimingSugarResponse | null
  /** Grams and ounces as printed: a number, or a dash. */
  grams: string
  oz: string
  /** Why the answer is zero, when it is zero. */
  note: string | null
  loading: boolean
  error: string | null
}>()

const batchVolume = defineModel<number>('batchVolume')
const desiredCO2 = defineModel<number>('desiredCo2')
const temperature = defineModel<number>('temperature')
const sugarType = defineModel<string>('sugarType')
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle>Priming Sugar Calculator</CardTitle>
      <CardDescription
        >Calculate priming sugar for carbonation</CardDescription
      >
    </CardHeader>
    <CardContent class="space-y-4">
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div class="space-y-2">
          <Label for="batchVolume">Batch Volume (L)</Label>
          <Input
            id="batchVolume"
            v-model.number="batchVolume"
            type="number"
            step="0.1"
          />
        </div>
        <div class="space-y-2">
          <Label for="desiredCO2">Desired CO₂ (volumes)</Label>
          <Input
            id="desiredCO2"
            v-model.number="desiredCO2"
            type="number"
            step="0.1"
          />
        </div>
        <div class="space-y-2">
          <Label for="temperature">Beer Temperature (°C)</Label>
          <Input
            id="temperature"
            v-model.number="temperature"
            type="number"
          />
        </div>
        <div class="space-y-2">
          <Label for="sugarType">Sugar Type</Label>
          <select
            id="sugarType"
            v-model="sugarType"
            class="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
          >
            <option value="table">Table Sugar (Sucrose)</option>
            <option value="corn">Corn Sugar (Dextrose)</option>
            <option value="dme">Dry Malt Extract</option>
            <option value="honey">Honey</option>
          </select>
        </div>
      </div>
      <div class="pt-4 border-t">
        <div class="text-center space-y-2">
          <p class="text-sm text-muted-foreground">
            Required Priming Sugar
          </p>
          <div
            class="flex justify-center gap-8 transition-opacity"
            :class="loading ? 'opacity-50' : ''"
            data-testid="priming-result"
          >
            <div>
              <p class="text-3xl font-bold text-primary">
                {{ grams }}
              </p>
              <p class="text-sm text-muted-foreground">grams</p>
            </div>
            <div>
              <p class="text-3xl font-bold text-primary">
                {{ oz }}
              </p>
              <p class="text-sm text-muted-foreground">oz</p>
            </div>
          </div>
          <p
            v-if="loading"
            class="text-sm text-muted-foreground"
            data-testid="priming-loading"
          >
            Calculating...
          </p>
          <!-- Suppressed when the note is up: that note already says
               the beer is at or above the target, so this line would
               only add "the sugar has to add 0.00" underneath it. -->
          <p
            v-else-if="result && !note"
            class="text-sm text-muted-foreground"
          >
            Your beer already holds
            {{ result.residual_co2_volumes.toFixed(2) }} volumes at
            {{ temperature }} C, so the sugar has to add
            {{ result.co2_volumes_to_add.toFixed(2) }}.
          </p>
          <p
            v-if="note"
            class="text-sm text-amber-600 dark:text-amber-500 max-w-prose mx-auto"
            data-testid="priming-note"
          >
            {{ note }}
          </p>
          <!-- Says the figures above are stale, which is what makes
               keeping them on screen honest. -->
          <p
            v-if="error"
            class="text-sm text-destructive max-w-prose mx-auto"
            data-testid="priming-error"
          >
            {{ error
            }}<template v-if="result">
              The figures above are from your previous entry.</template>
          </p>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
