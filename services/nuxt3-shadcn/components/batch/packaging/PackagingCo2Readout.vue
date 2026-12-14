<script setup lang="ts">
/**
 * "That gives you N volumes of CO2": the number the brewer is actually
 * checking, which is why the inverse endpoints exist (design note 2.3).
 * Derived by the backend from the branch's inputs and never stored, so it
 * cannot drift away from them. Extracted from BatchPackagingSheet.vue (#66);
 * the figure, the error and the request behind them live in the sheet
 * (`usePackagingCo2`).
 */
defineProps<{
  co2Volumes: number | null
  co2Error: string | null
  co2Loading: boolean
}>()
</script>

<template>
  <div
    class="rounded-lg border border-border bg-muted/30 p-4"
    data-testid="packaging-co2"
  >
    <p class="text-xs text-muted-foreground">
      That gives you
    </p>
    <p
      class="text-3xl font-bold transition-opacity"
      :class="co2Loading ? 'opacity-50' : ''"
    >
      <span v-if="co2Volumes !== null">
        {{ co2Volumes.toFixed(2) }}
        <span class="text-base font-normal">volumes of CO2</span>
      </span>
      <span v-else class="text-base font-normal text-muted-foreground">
        Fill in the fields above to see the carbonation
      </span>
    </p>
    <p
      v-if="co2Error"
      class="mt-1 text-sm text-destructive"
      data-testid="packaging-co2-error"
    >
      {{ co2Error
      }}<template v-if="co2Volumes !== null">
        The figure above is from your previous entry.</template>
    </p>
  </div>
</template>
