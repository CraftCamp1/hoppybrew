<script setup lang="ts">
/**
 * Whirlpool / hopstand at the end of the Boil card: flame out, drop to the
 * target temp, add the aroma hops, recirculate for the set time. Extracted
 * from BrewDayWorkflow.vue (#66).
 *
 * The three boxes show text kept by `useBrewDayBoil` (so "78." stays
 * typeable); the timer and the hop ticks live in the workflow's `state`.
 */
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { WHIRLPOOL_DEFAULT_MIN, type BoilAddition, type BrewDayState } from '@/composables/brewDay'
import type { WhirlpoolField } from '@/composables/useBrewDayBoil'

defineProps<{
  state: BrewDayState
  targetInput: string
  actualInput: string
  minutesInput: string
  elapsed: string | null
  done: boolean
  hops: BoilAddition[]
}>()
const emit = defineEmits<{
  field: [field: WhirlpoolField, value: string]
  start: []
  reset: []
}>()
</script>

<template>
  <div class="mt-4 border-t pt-3">
    <p class="mb-1 flex items-center gap-2 text-sm font-medium">
      <Icon name="mdi:rotate-3d-variant" class="h-4 w-4 text-cyan-600" />
      Whirlpool / hopstand
      <span class="text-xs font-normal text-muted-foreground">(optional)</span>
    </p>
    <p class="mb-3 text-xs text-muted-foreground">
      Flame out, drop to the target temp, add the aroma hops, then recirculate for the set time before chilling.
    </p>

    <div class="flex flex-col gap-3 rounded-lg border bg-muted/30 p-3 sm:flex-row sm:items-end sm:justify-between">
      <div class="flex flex-wrap items-end gap-3">
        <div class="space-y-1">
          <Label class="text-xs text-muted-foreground">Target °C</Label>
          <Input
            :model-value="targetInput"
            type="number"
            inputmode="decimal"
            class="h-9 w-20"
            @update:model-value="(v) => emit('field', 'whirlpoolTargetTemp', String(v))"
          />
        </div>
        <div class="space-y-1">
          <Label class="text-xs text-muted-foreground">Actual °C</Label>
          <Input
            :model-value="actualInput"
            type="number"
            inputmode="decimal"
            placeholder="—"
            class="h-9 w-20"
            @update:model-value="(v) => emit('field', 'whirlpoolActualTemp', String(v))"
          />
        </div>
        <div class="space-y-1">
          <Label class="text-xs text-muted-foreground">Minutes</Label>
          <Input
            :model-value="minutesInput"
            type="number"
            inputmode="numeric"
            :placeholder="String(WHIRLPOOL_DEFAULT_MIN)"
            class="h-9 w-20"
            @update:model-value="(v) => emit('field', 'whirlpoolMinutes', String(v))"
          />
        </div>
      </div>
      <div class="flex items-center gap-3">
        <Button v-if="!state.whirlpoolStartedAt" size="sm" variant="outline" @click="emit('start')">
          <Icon name="mdi:play" class="mr-1.5 h-4 w-4" />
          Start whirlpool
        </Button>
        <template v-else>
          <span class="flex items-center gap-2">
            <Icon name="mdi:timer-outline" class="h-4 w-4" :class="done ? 'text-green-600' : 'text-cyan-600'" />
            <span
              class="font-mono text-lg font-semibold tabular-nums"
              :class="done ? 'text-green-700 dark:text-green-400' : 'text-cyan-700 dark:text-cyan-400'"
            >{{ elapsed }}</span>
            <span v-if="done" class="text-xs font-medium text-green-600">done — ready to chill</span>
          </span>
          <button type="button" class="text-xs text-muted-foreground hover:text-foreground" @click="emit('reset')">reset</button>
        </template>
      </div>
    </div>

    <div class="mt-2 space-y-1.5">
      <label
        v-for="add in hops"
        :key="add.key"
        class="flex cursor-pointer items-center justify-between gap-2 rounded-md bg-muted/40 px-3 py-2"
      >
        <span class="flex items-center gap-2.5">
          <Checkbox
            :checked="!!state.whirlpoolHopsDone[add.key]"
            @update:checked="(v) => (state.whirlpoolHopsDone[add.key] = !!v)"
          />
          <Icon name="lucide:hop" class="h-4 w-4" :class="state.whirlpoolHopsDone[add.key] ? 'text-muted-foreground/40' : 'text-cyan-600'" />
          <span class="text-sm font-medium" :class="state.whirlpoolHopsDone[add.key] ? 'text-muted-foreground line-through' : ''">{{ add.name }}</span>
        </span>
        <span class="text-sm font-medium tabular-nums">{{ add.amount }}</span>
      </label>
      <p v-if="!hops.length" class="text-sm text-muted-foreground">
        No whirlpool hops — set a hop's use to <strong>Whirlpool</strong> (or Aroma) in planning to list them here.
      </p>
    </div>
  </div>
</template>
