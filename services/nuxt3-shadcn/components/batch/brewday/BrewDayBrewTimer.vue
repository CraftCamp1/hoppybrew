<script setup lang="ts">
/**
 * The running brew timer above the phase cards (appears once started; no
 * "Brew Day" header needed -- we're already on the brew-day view).
 * Extracted from BrewDayWorkflow.vue (#66).
 */
defineProps<{ elapsed: string }>()
const emit = defineEmits<{ reset: [] }>()
</script>

<template>
  <div
    class="flex items-center justify-between gap-3 rounded-lg border border-amber-500/40 bg-amber-500/[0.06] px-4 py-2"
  >
    <span class="flex items-center gap-2 text-sm text-muted-foreground">
      <Icon name="mdi:timer-outline" class="h-4 w-4 text-amber-600" />
      Brew timer
    </span>
    <span class="flex items-center gap-3">
      <span class="font-mono text-lg font-semibold tabular-nums text-amber-700 dark:text-amber-400">
        {{ elapsed }}
      </span>
      <button type="button" class="text-xs text-muted-foreground hover:text-foreground" @click="emit('reset')">
        reset
      </button>
    </span>
  </div>
</template>
