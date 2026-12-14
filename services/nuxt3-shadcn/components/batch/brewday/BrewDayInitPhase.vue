<script setup lang="ts">
/**
 * The Initialization card: the prep checklist, "Start brew timer" and the
 * brew bill. Extracted from BrewDayWorkflow.vue (#66).
 *
 * The ticks are written straight into the workflow's `state`, which owns
 * and saves them; this card can be collapsed (unmounted) at any time.
 */
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import BrewDayBrewBill from '@/components/batch/brewday/BrewDayBrewBill.vue'
import {
  BREW_DAY_INIT_TASKS,
  type BrewDayFermentableLine,
  type BrewDayHopLine,
  type BrewDayMiscLine,
  type BrewDayState,
  type BrewDayYeastLine,
} from '@/composables/brewDay'

defineProps<{
  state: BrewDayState
  fermentables: BrewDayFermentableLine[]
  hops: BrewDayHopLine[]
  miscs: BrewDayMiscLine[]
  yeasts: BrewDayYeastLine[]
}>()
const emit = defineEmits<{ start: [] }>()
</script>

<template>
  <p class="mb-3 text-sm text-muted-foreground">
    Prep before the clock starts — tick what you like, in any order.
  </p>
  <div class="space-y-2.5">
    <label
      v-for="task in BREW_DAY_INIT_TASKS"
      :key="task.key"
      class="flex cursor-pointer items-start gap-3 rounded-md p-1.5 hover:bg-muted/50"
    >
      <Checkbox
        :checked="state.init[task.key]"
        class="mt-0.5"
        @update:checked="(v) => (state.init[task.key] = !!v)"
      />
      <span>
        <span
          class="text-sm font-medium"
          :class="state.init[task.key] ? 'text-muted-foreground line-through' : ''"
        >{{ task.label }}</span>
        <span class="block text-xs text-muted-foreground">{{ task.hint }}</span>
      </span>
    </label>
  </div>
  <div class="mt-4 flex items-center justify-end gap-2">
    <Button v-if="!state.brewStartedAt" @click="emit('start')">
      <Icon name="mdi:play" class="mr-2 h-4 w-4" />
      Start brew timer
    </Button>
    <span v-else class="text-sm text-muted-foreground">
      <Icon name="mdi:check-circle" class="mr-1 inline h-4 w-4 text-green-600" />
      Timer running
    </span>
  </div>

  <!-- Brew bill — what to mill, lay out and build for this batch. -->
  <BrewDayBrewBill :fermentables="fermentables" :hops="hops" :miscs="miscs" :yeasts="yeasts" />
</template>
