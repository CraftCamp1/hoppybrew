<template>
  <Card class="border-stage-planning/40 bg-stage-planning/5">
    <CardContent class="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <p class="font-medium">{{ isPlanning ? 'Planning phase' : 'Editing an in-progress batch' }}</p>
        <p class="text-sm text-muted-foreground">
          <template v-if="isPlanning">
            {{ brewDay.planningHint }}
          </template>
          <template v-else>
            This batch is already {{ currentPhasePhrase }} — changes you make here are saved straight to it. Head back when you're done.
          </template>
        </p>
      </div>
      <Button v-if="isPlanning && !readOnly" class="shrink-0" @click="$emit('start-brew')">
        <Icon name="mdi:play" class="mr-2 h-4 w-4" />
        {{ brewDay.startLabel }}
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
 *
 * What the day is called, and what there is to finalise before it, are the
 * batch's beverage type's (`brewDay` in lib/beverageTypes.ts): a cider has a
 * must day and no water to plan.
 */
import { computed } from 'vue'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Icon } from '#components'
import type { BatchStatus } from '@/composables/useBatches'
import { beverageTypeDefinition } from '@/lib/beverageTypes'
import { tx } from '@/lib/translate'

const props = defineProps<{
  /** The batch's status; none is planning. */
  status?: BatchStatus | null
  readOnly?: boolean
  /** The batch's `beverage_type`; none is a beer. */
  beverageType?: string | null
}>()

defineEmits<{
  'start-brew': []
  'view-phase': [phase: BatchStatus]
}>()

// Brew day may already be underway when the user comes back here to make a
// small correction (e.g. a forgotten misc). In that case "Start Brew Day" is
// invalid — we show a "back to <phase>" affordance instead. #66
const brewDay = computed(() => beverageTypeDefinition(props.beverageType).brewDay)
const PHASE_LABELS = computed<Record<string, string>>(() => ({
  planning: tx('Planning'),
  brewing: brewDay.value.name,
  fermenting: tx('Fermentation'),
  conditioning: tx('Conditioning'),
  packaging: tx('Packaging'),
  complete: tx('Complete'),
  archived: tx('Archive'),
}))
const isPlanning = computed(() => (props.status ?? 'planning') === 'planning')
const currentPhaseLabel = computed(
  () => PHASE_LABELS.value[props.status ?? ''] || brewDay.value.name
)
// "in Fermentation", and for the brewing phase the drink's own words: "in
// Brew Day", "on its must day" ("in Must day" read as a place).
const currentPhasePhrase = computed(() =>
  currentPhaseLabel.value === brewDay.value.name
    ? brewDay.value.inProgress
    : tx('in {0}##phase', [currentPhaseLabel.value])
)
</script>
