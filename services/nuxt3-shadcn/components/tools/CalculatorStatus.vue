<script setup lang="ts">
/**
 * The line under a Tools calculator's result (#428, #431).
 *
 * Two things can stand between the brewer and a number, and every tab says
 * them the same way:
 *
 *   - a box is empty: nothing was asked, and the line names the box;
 *   - the server refused the question: the line carries its reason, and when
 *     a figure from the previous entry is still on screen it says so, which
 *     is what makes leaving that figure up honest.
 */
defineProps<{
  /** Prefix of the data-testid: `<name>-missing`, `<name>-error`. */
  name: string
  /** Label of the first empty box, from `missingInput`. */
  missing?: string | null
  /** The server's refusal, from `useCalculatorRequest`. */
  error?: string | null
  /** True when an earlier answer is still being shown above. */
  stale?: boolean
}>()
</script>

<template>
  <p
    v-if="missing"
    class="text-sm text-muted-foreground"
    :data-testid="`${name}-missing`"
  >
    Enter {{ missing }} to get a result.
  </p>
  <p
    v-else-if="error"
    class="text-sm text-destructive max-w-prose mx-auto"
    :data-testid="`${name}-error`"
  >
    {{ error
    }}<template v-if="stale"> The figures above are from your previous entry.</template>
  </p>
</template>
