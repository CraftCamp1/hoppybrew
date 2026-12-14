<template>
  <Card class="border-amber-500/40 bg-amber-500/5">
    <CardContent class="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <p class="font-medium">{{ isPlanning ? 'Planning phase' : 'Editing an in-progress batch' }}</p>
        <p class="text-sm text-muted-foreground">
          <template v-if="isPlanning">
            Finalise the recipe, equipment, water and schedule — then start brew day to advance the batch.
          </template>
          <template v-else>
            This batch is already in {{ currentPhaseLabel }} — changes you make here are saved straight to it. Head back when you're done.
          </template>
        </p>
      </div>
      <Button v-if="isPlanning && !readOnly" class="shrink-0" @click="$emit('start-brew')">
        <Icon name="mdi:play" class="mr-2 h-4 w-4" />
        Start Brew Day
      </Button>
      <Button v-else variant="outline" class="shrink-0" @click="$emit('view-phase', props.status)">
        <Icon name="mdi:arrow-left" class="mr-2 h-4 w-4" />
        Back to {{ currentPhaseLabel }}
      </Button>
    </CardContent>
  </Card>
</template>

<script setup lang="ts">
/**
 * The planning phase's header: what the phase is for, and Start Brew Day --
 * or, for a batch already past planning, the way back to its phase.
 * Extracted from BatchPlanningPhase.vue (#66).
 */
import { computed } from 'vue'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Icon } from '#components'
import type { BatchStatus } from '@/composables/useBatches'

const props = defineProps<{
  /** The batch's status; none is planning. */
  status?: BatchStatus | null
  readOnly?: boolean
}>()

defineEmits<{
  'start-brew': []
  'view-phase': [phase: BatchStatus]
}>()

// Brew day may already be underway when the user comes back here to make a
// small correction (e.g. a forgotten misc). In that case "Start Brew Day" is
// invalid — we show a "back to <phase>" affordance instead. #66
const PHASE_LABELS: Record<string, string> = {
  planning: 'Planning',
  brewing: 'Brew Day',
  fermenting: 'Fermentation',
  conditioning: 'Conditioning',
  packaging: 'Packaging',
  complete: 'Complete',
  archived: 'Archive',
}
const isPlanning = computed(() => (props.status ?? 'planning') === 'planning')
const currentPhaseLabel = computed(() => PHASE_LABELS[props.status] || 'Brew Day')
</script>
