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
    class="flex items-center justify-between gap-3 rounded-lg border border-stage-brewing/40 bg-stage-brewing/[0.06] px-4 py-2"
  >
    <span class="flex items-center gap-2 text-sm text-muted-foreground">
      <Icon name="mdi:timer-outline" class="h-4 w-4 text-stage-brewing" />
      Brew timer
    </span>
    <span class="flex items-center gap-3">
      <span class="font-mono text-lg font-semibold tabular-nums text-stage-brewing">
        {{ elapsed }}
      </span>
      <button type="button" class="text-xs text-muted-foreground hover:text-foreground" @click="emit('reset')">
        reset
      </button>
    </span>
  </div>
</template>
