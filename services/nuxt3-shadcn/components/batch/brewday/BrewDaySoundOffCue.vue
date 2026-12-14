<script setup lang="ts">
/**
 * #324: the alarm cannot sound until the browser has seen a gesture on this
 * page load, and after a reload there is no Start button left to press. Say
 * so rather than let the next addition pass in silence. Shown next to the
 * mash and the boil timers (#66: one copy instead of two).
 */
</script>

<template>
  <span
    data-testid="sound-off-cue"
    class="flex items-center gap-1 text-xs text-amber-700 dark:text-amber-400"
  >
    <Icon name="mdi:volume-off" class="h-3.5 w-3.5" />
    Sound is off &mdash; tap anywhere to turn it on
  </span>
</template>
