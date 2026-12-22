<script setup lang="ts">
/**
 * The Cleaning card: a light end-of-day checklist. Extracted from
 * BrewDayWorkflow.vue (#66); the ticks live in the workflow's `state`.
 *
 * `tasks` is the checklist; the brew day's own when not given. A cider's
 * must day has a press and buckets to rinse, not a kettle
 * (`cleaningTasks` in lib/beverageTypes.ts).
 */
import { Checkbox } from '@/components/ui/checkbox'
import { BREW_DAY_CLEANING_TASKS, type BrewDayState } from '@/composables/brewDay'

withDefaults(
  defineProps<{
    state: BrewDayState
    tasks?: readonly { key: string; label: string }[]
  }>(),
  { tasks: () => BREW_DAY_CLEANING_TASKS }
)
</script>

<template>
  <p class="mb-3 text-sm text-muted-foreground">
    Clean the worst while it's easy — the deep clean can wait for tomorrow.
  </p>
  <div class="space-y-2.5">
    <label
      v-for="task in tasks"
      :key="task.key"
      class="flex cursor-pointer items-center gap-3 rounded-md p-1.5 hover:bg-muted/50"
    >
      <Checkbox :checked="!!state.cleaning[task.key]" @update:checked="(v) => (state.cleaning[task.key] = !!v)" />
      <span class="text-sm font-medium" :class="state.cleaning[task.key] ? 'text-muted-foreground line-through' : ''">{{ task.label }}</span>
    </label>
  </div>
</template>
