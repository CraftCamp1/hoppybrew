<script setup lang="ts">
/**
 * The mash steps from the selected profile, each with its planned temp/time
 * and boxes for the actual ramp and temperature, plus the "Add ramp-to-boil
 * step" button. Extracted from BrewDayWorkflow.vue (#66).
 *
 * The boxes show `actualInputs` (text kept by `useBrewDayMash`, so "6." stays
 * typeable and survives the card being collapsed); each keystroke is an event.
 */
import { Input } from '@/components/ui/input'
import { learnedRampFor, mashStepKey, type BrewDayMashStep, type LearnedRamps } from '@/composables/brewDayMash'

const props = defineProps<{
  steps: BrewDayMashStep[]
  actualInputs: Record<string, { ramp: string; temp: string }>
  learnedRamps: LearnedRamps
  hasRampToBoil: boolean
  addingRampToBoil: boolean
}>()
const emit = defineEmits<{
  actual: [key: string, field: 'ramp' | 'temp', value: string]
  'add-ramp-to-boil': []
}>()

const learnedRamp = (stepTemp: unknown) => learnedRampFor(props.learnedRamps, stepTemp)
</script>

<template>
  <div class="mt-3 space-y-1.5">
    <div class="hidden px-3 text-[11px] uppercase tracking-wide text-muted-foreground sm:flex sm:items-center sm:justify-end sm:gap-2">
      <span class="w-[120px] text-center">planned</span>
      <span class="w-[140px] text-center">actual (ramp · temp)</span>
    </div>
    <div
      v-for="(s, i) in steps"
      :key="mashStepKey(s, i)"
      class="flex flex-col gap-2 rounded-md bg-muted/40 px-3 py-2 sm:flex-row sm:items-center sm:justify-between"
    >
      <span class="flex items-center gap-2.5">
        <span class="flex h-6 w-6 items-center justify-center rounded-full bg-red-200 text-xs font-medium text-red-800 dark:bg-red-900/50 dark:text-red-200">{{ i + 1 }}</span>
        <span class="text-sm font-medium">{{ s.name || 'Step' }}</span>
      </span>
      <div class="flex items-center justify-end gap-2 text-sm">
        <span class="flex w-[120px] items-center justify-center gap-3">
          <span class="font-semibold text-red-600">{{ s.step_temp }}°C</span>
          <span class="text-muted-foreground">{{ s.step_time }} min</span>
        </span>
        <span class="flex w-[140px] items-center gap-1">
          <Input
            :model-value="actualInputs[mashStepKey(s, i)]?.ramp ?? ''"
            type="number"
            inputmode="decimal"
            :placeholder="learnedRamp(s.step_temp) != null ? `~${learnedRamp(s.step_temp)}` : 'min'"
            class="h-8 w-[60px] px-1.5 text-center"
            title="Actual minutes taken to reach this step"
            @update:model-value="(v) => emit('actual', mashStepKey(s, i), 'ramp', String(v))"
          />
          <Input
            :model-value="actualInputs[mashStepKey(s, i)]?.temp ?? ''"
            type="number"
            inputmode="decimal"
            placeholder="°C"
            class="h-8 w-[64px] px-1.5 text-center"
            title="Actual temperature reached"
            @update:model-value="(v) => emit('actual', mashStepKey(s, i), 'temp', String(v))"
          />
        </span>
      </div>
    </div>
    <p v-if="!steps.length" class="text-sm text-muted-foreground">
      No mash profile selected — pick one on the planning page first.
    </p>
    <!-- Ramp to boil: ends the saved profile at 100°C, continuous into the boil -->
    <button
      v-if="steps.length && !hasRampToBoil"
      type="button"
      class="mt-1 flex w-full items-center justify-center gap-1.5 rounded-md border border-dashed py-2 text-xs text-muted-foreground hover:bg-muted/40 hover:text-foreground disabled:opacity-50"
      :disabled="addingRampToBoil"
      @click="emit('add-ramp-to-boil')"
    >
      <Icon name="mdi:plus" class="h-3.5 w-3.5" />
      Add ramp-to-boil step (100 °C) for continuity into the boil
    </button>
  </div>
</template>
