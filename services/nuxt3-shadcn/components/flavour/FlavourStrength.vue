<script setup lang="ts">
/**
 * How strong a tasted flavour was: three buttons, one tap. Tapping the chosen
 * one again takes it back, because it may also be left open.
 */
import { flavourName } from '@/lib/flavours'
import { FLAVOUR_STRENGTHS, type FlavourStrength, type TastedFlavour } from '@/lib/flavours/tasted'

defineProps<{ tasted: TastedFlavour }>()
defineEmits<{ change: [strength: FlavourStrength | null] }>()
</script>

<template>
  <div
    role="group"
    :aria-label="`How strong was ${flavourName(tasted.key)}?`"
    class="inline-flex shrink-0 divide-x divide-border overflow-hidden rounded-md border bg-background"
    :data-testid="`flavour-strength-${tasted.key}`"
  >
    <button
      v-for="{ value, label } in FLAVOUR_STRENGTHS"
      :key="value"
      type="button"
      class="min-h-9 px-3 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring pointer-coarse:min-h-11"
      :class="tasted.strength === value ? 'bg-primary text-primary-foreground' : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground'"
      :aria-pressed="tasted.strength === value"
      @click="$emit('change', tasted.strength === value ? null : value)"
    >
      {{ label }}
    </button>
  </div>
</template>
