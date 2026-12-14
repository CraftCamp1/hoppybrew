<script setup lang="ts">
/**
 * The ABV tab's card on the Tools page.
 *
 * Extracted from pages/tools.vue (#66). Presentational: the gravities are
 * `v-model`s and the page's useAbvCalculator does the asking, so what is typed
 * survives switching tabs.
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
  abv: string
  loading: boolean
  missing: string | null
  error: string | null
  /** True when an earlier answer is still on screen. */
  stale: boolean
}>()

const og = defineModel<number>('og')
const fg = defineModel<number>('fg')
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle>ABV Calculator</CardTitle>
      <CardDescription
        >Calculate alcohol by volume from gravity
        readings</CardDescription
      >
    </CardHeader>
    <CardContent class="space-y-4">
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div class="space-y-2">
          <Label for="og">Original Gravity (OG)</Label>
          <Input id="og" v-model.number="og" type="number" step="0.001" />
        </div>
        <div class="space-y-2">
          <Label for="fg">Final Gravity (FG)</Label>
          <Input id="fg" v-model.number="fg" type="number" step="0.001" />
        </div>
      </div>
      <div class="pt-4 border-t">
        <div class="text-center">
          <p class="text-sm text-muted-foreground mb-2">
            Alcohol by Volume
          </p>
          <p
            class="text-4xl font-bold text-primary transition-opacity"
            :class="{ 'opacity-50': loading }"
            data-testid="abv"
          >
            {{ abv }}%
          </p>
          <CalculatorStatus
            name="abv"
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
