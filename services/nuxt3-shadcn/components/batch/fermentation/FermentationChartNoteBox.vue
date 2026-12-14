<script setup lang="ts">
/**
 * The "Add note here" box that floats over the trend chart where it was
 * clicked (0076), so offering it moves nothing. On a phone the box spans the
 * chart's width and wraps, rather than run off the right edge and scroll the
 * page sideways.
 *
 * Extracted from FermentationTracker.vue (#66).
 */
import { Button } from '@/components/ui/button'
import type { ChartClickBox } from '@/composables/useFermentationNotes'

defineProps<{
  click: ChartClickBox
  label: string
  compact: boolean
}>()

const emit = defineEmits<{
  add: []
  close: []
}>()
</script>

<template>
  <div
    class="absolute z-10 flex items-center gap-1 rounded-md border bg-background p-1 text-xs shadow-md"
    :class="compact ? 'flex-wrap' : ''"
    :style="
      compact
        ? { left: '0px', right: '0px', top: `${click.top}px` }
        : { left: `${click.left}px`, top: `${click.top}px` }
    "
    data-testid="chart-add-note"
  >
    <Button size="sm" variant="default" data-testid="chart-add-note-button" @click="emit('add')">
      <Icon name="mdi:note-plus-outline" class="mr-1 h-4 w-4" />
      Add note here
    </Button>
    <span class="px-1 text-muted-foreground">{{ label }}</span>
    <Button size="sm" variant="ghost" aria-label="Close" @click="emit('close')">
      <Icon name="mdi:close" class="h-4 w-4" />
    </Button>
  </div>
</template>
