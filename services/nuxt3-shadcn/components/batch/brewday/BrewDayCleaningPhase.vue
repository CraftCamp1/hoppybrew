<script setup lang="ts">
/**
 * The Cleaning card: a light end-of-day checklist. Extracted from
 * BrewDayWorkflow.vue (#66); the ticks live in the workflow's `state`.
 */
import { Checkbox } from '@/components/ui/checkbox'
import { BREW_DAY_CLEANING_TASKS, type BrewDayState } from '@/composables/brewDay'

defineProps<{ state: BrewDayState }>()
</script>

<template>
  <p class="mb-3 text-sm text-muted-foreground">
    Clean the worst while it's easy — the deep clean can wait for tomorrow.
  </p>
  <div class="space-y-2.5">
    <label
      v-for="task in BREW_DAY_CLEANING_TASKS"
      :key="task.key"
      class="flex cursor-pointer items-center gap-3 rounded-md p-1.5 hover:bg-muted/50"
    >
      <Checkbox :checked="!!state.cleaning[task.key]" @update:checked="(v) => (state.cleaning[task.key] = !!v)" />
      <span class="text-sm font-medium" :class="state.cleaning[task.key] ? 'text-muted-foreground line-through' : ''">{{ task.label }}</span>
    </label>
  </div>
</template>
