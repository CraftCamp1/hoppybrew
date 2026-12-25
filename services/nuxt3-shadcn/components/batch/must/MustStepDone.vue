<script setup lang="ts">
/**
 * The line a recorded step shows: what was done and when, and the way to
 * take the record back. Shared by the must workflow's step cards.
 */
import { Button } from '@/components/ui/button'

defineProps<{
  /** "Must ready", "Treated", "Pitched". */
  label: string
  /** "Tue 22 Dec, 18:30", or null when the time cannot be read. */
  when: string | null
  busy?: boolean
  readOnly?: boolean
  testId: string
}>()

defineEmits<{ undo: [] }>()
</script>

<template>
  <div
    class="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-good/40 bg-good/10 p-3"
    :data-testid="`${testId}-done`"
  >
    <p class="flex items-center gap-2 text-sm font-medium text-good">
      <Icon name="mdi:check-circle" class="h-5 w-5 shrink-0" />
      <span>{{ label }}<template v-if="when"> · {{ when }}</template></span>
    </p>
    <Button
      v-if="!readOnly"
      type="button"
      variant="ghost"
      class="min-h-11 px-3 text-sm"
      :disabled="busy"
      :data-testid="`${testId}-undo`"
      @click="$emit('undo')"
    >
      Undo
    </Button>
  </div>
</template>
