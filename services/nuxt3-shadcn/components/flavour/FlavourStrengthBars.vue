<script setup lang="ts">
/** How strong a flavour should be: one to three bars, and the word. */
import { STRENGTHS, STRENGTH_LABEL, strengthLevel } from '@/lib/flavours/expected/strength'
import type { FlavourStrength } from '@/lib/flavours/expected/types'

defineProps<{ strength: FlavourStrength }>()
</script>

<template>
  <span class="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap text-xs text-muted-foreground" data-testid="flavour-strength">
    <span class="inline-flex items-end gap-0.5" aria-hidden="true">
      <span
        v-for="(step, i) in STRENGTHS"
        :key="step"
        class="w-1 rounded-sm"
        :class="[['h-1.5', 'h-2.5', 'h-3.5'][i], i < strengthLevel(strength) ? 'bg-foreground' : 'bg-muted-foreground/25']"
      />
    </span>
    {{ STRENGTH_LABEL[strength] }}
  </span>
</template>
