<template>
  <div class="w-full">
    <!-- Phase Timeline -->
    <div class="relative">
      <!-- Connector track + progress, positioned in the parent row relative to
           circle centres. Hidden on mobile, where the steps wrap onto 2 rows so
           a single straight track no longer lines up. -->
      <div
        class="absolute top-6 -translate-y-1/2 h-0.5 bg-border hidden sm:block"
        :style="{ left: trackInset, right: trackInset }"
      />
      <div
        class="absolute top-6 -translate-y-1/2 h-0.5 bg-stage-complete transition-all duration-300 hidden sm:block"
        :style="{ left: trackInset, width: progressWidth }"
      />
      <!-- 3 columns (2 rows) on mobile so the 5 labels have room; 5 across on ≥sm -->
      <div class="grid grid-cols-3 gap-y-6 sm:grid-cols-5 sm:gap-y-0 mb-4">
        <div
          v-for="phase in phases"
          :key="phase.key"
          :data-testid="`phase-nav-${phase.key}`"
          class="flex flex-col items-center relative z-10 cursor-pointer transition-transform hover:scale-105"
          @click="handlePhaseClick(phase.key)"
        >
          <!-- Phase Icon (now clickable) -->
          <div
            class="w-12 h-12 rounded-full flex items-center justify-center border-2 transition-all duration-300"
            :class="getPhaseIconClass(phase.key)"
            :title="getPhaseTooltip(phase.key)"
          >
            <Icon
              :name="phase.icon"
              class="h-6 w-6"
            />
          </div>

          <!-- Phase Label -->
          <div class="mt-2 text-center">
            <p
              class="text-sm font-medium transition-colors duration-300"
              :class="getPhaseTextClass(phase.key)"
            >
              {{ phase.label }}
            </p>
            <p
              v-if="getPhaseDate(phase.key)"
              class="text-xs text-muted-foreground mt-1"
            >
              {{ formatDate(getPhaseDate(phase.key) ?? null) }}
            </p>
          </div>
        </div>
      </div>
    </div>

    <!-- Phase Info Summary (simplified) -->
    <div class="flex items-center justify-between text-sm text-muted-foreground mt-4 pt-4 border-t">
      <div class="flex items-center gap-4">
        <span>Current: <strong class="text-foreground">{{ getCurrentPhase()?.label }}</strong></span>
        <span v-if="daysInPhase !== null" data-testid="phase-nav-days">
          {{ plural(daysInPhase, 'day') }} in phase
        </span>
      </div>
      <div class="flex items-center gap-2">
        <div class="w-24 bg-muted rounded-full h-2">
          <div 
            class="h-2 rounded-full transition-all duration-300"
            :class="PHASE_CLASSES[currentPhaseKey]?.bar ?? 'bg-neutral'"
            :style="{ width: `${getProgressPercentage()}%` }"
          ></div>
        </div>
        <span class="text-xs">{{ getProgressPercentage() }}%</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { plural } from '~/lib/plural'
import { formatDate as formatAppDate } from '@/lib/dates'
import { computed } from 'vue'
import { Icon } from '#components'
import type { Batch, BatchStatus, WorkflowHistoryEntry } from '@/composables/useBatches'
import { daysInCurrentPhase, phaseOfStatus, phaseStartDate } from '@/composables/useBatchPhase'
import { beveragePhaseText, type BeveragePhase } from '@/lib/beverageTypes'
import { tx } from '@/lib/translate'

const props = withDefaults(
  defineProps<{
    currentPhase: BatchStatus
    viewingPhase?: BatchStatus | null
    batchData?: Batch
    /**
     * The batch's status history. The only record of when the fermentation
     * and complete phases started -- neither has a date column, and #368
     * settled that neither gets one, because a new column would have been
     * NULL on all 30 of live's finished batches.
     */
    history?: WorkflowHistoryEntry[]
  }>(),
  { history: () => [] }
)

const emit = defineEmits<{
  'phase-change': [phase: BatchStatus]
}>()

/**
 * The five phases and their icons are the same for every beverage type. What
 * each is called is not: a cider's second phase is "Must", not "Brewing".
 * The names and descriptions come from the batch's type
 * (`lib/beverageTypes.ts`); a batch without one reads as beer.
 */
const PHASE_ICONS: Array<{ key: BeveragePhase; icon: string }> = [
  { key: 'planning', icon: 'mdi:clipboard-list' },
  { key: 'brewing', icon: 'mdi:fire' },
  { key: 'fermenting', icon: 'mdi:flask' },
  { key: 'conditioning', icon: 'mdi:keg' },
  { key: 'complete', icon: 'mdi:check-circle' },
]

const phases = computed<
  Array<{ key: BatchStatus; label: string; icon: string; description: string }>
>(() =>
  PHASE_ICONS.map(({ key, icon }) => ({
    key,
    icon,
    ...beveragePhaseText(props.batchData?.beverage_type, key),
  }))
)

// Allow clicking any phase - emit the phase change
/** The phase the batch is in; a legacy `packaging` batch is conditioning. */
const currentPhaseKey = computed(() => phaseOfStatus(props.currentPhase))

const handlePhaseClick = (phaseKey: BatchStatus) => {
  emit('phase-change', phaseKey)
}

// Check if this phase is being viewed (for highlighting)
const isViewingPhase = (phaseKey: BatchStatus) => {
  return props.viewingPhase === phaseKey
}

const getCurrentPhaseIndex = () => {
  return phases.value.findIndex((phase) => phase.key === currentPhaseKey.value)
}

const getCurrentPhase = () => {
  return phases.value.find((phase) => phase.key === currentPhaseKey.value)
}

const isPhaseCompleted = (phaseKey: BatchStatus) => {
  const currentIndex = getCurrentPhaseIndex()
  const phaseIndex = phases.value.findIndex((phase) => phase.key === phaseKey)
  return phaseIndex < currentIndex
}

const isCurrentPhase = (phaseKey: BatchStatus) => {
  return phaseKey === currentPhaseKey.value
}

const getPhaseTooltip = (phaseKey: BatchStatus) => {
  if (isPhaseCompleted(phaseKey)) {
    return tx('{0} - Completed', [phases.value.find((p) => p.key === phaseKey)?.label])
  } else if (isCurrentPhase(phaseKey)) {
    return tx('{0} - Current Phase', [phases.value.find((p) => p.key === phaseKey)?.label])
  } else {
    return tx('{0} - Upcoming', [phases.value.find((p) => p.key === phaseKey)?.label])
  }
}

/**
 * Each phase in the colour of its own stage (docs/colours.md), as on the batch
 * list and the timeline. The current one is filled, a finished one is a tint
 * of itself, one still to come is plain. Looking at a phase is a ring around
 * it, not a colour: a fermenting batch stays fermenting while you read the
 * brew day. Written out in full because Tailwind reads the class names from
 * the source.
 */
const PHASE_CLASSES: Record<string, { current: string; done: string; ring: string; bar: string }> = {
  planning: {
    current: 'bg-stage-planning border-stage-planning text-stage-planning-foreground',
    done: 'bg-card border-stage-planning text-stage-planning',
    ring: 'ring-stage-planning/40',
    bar: 'bg-stage-planning',
  },
  brewing: {
    current: 'bg-stage-brewing border-stage-brewing text-stage-brewing-foreground',
    done: 'bg-card border-stage-brewing text-stage-brewing',
    ring: 'ring-stage-brewing/40',
    bar: 'bg-stage-brewing',
  },
  fermenting: {
    current: 'bg-stage-fermenting border-stage-fermenting text-stage-fermenting-foreground',
    done: 'bg-card border-stage-fermenting text-stage-fermenting',
    ring: 'ring-stage-fermenting/40',
    bar: 'bg-stage-fermenting',
  },
  conditioning: {
    current: 'bg-stage-conditioning border-stage-conditioning text-stage-conditioning-foreground',
    done: 'bg-card border-stage-conditioning text-stage-conditioning',
    ring: 'ring-stage-conditioning/40',
    bar: 'bg-stage-conditioning',
  },
  complete: {
    current: 'bg-stage-complete border-stage-complete text-stage-complete-foreground',
    done: 'bg-card border-stage-complete text-stage-complete',
    ring: 'ring-stage-complete/40',
    bar: 'bg-stage-complete',
  },
}

const getPhaseIconClass = (phaseKey: BatchStatus) => {
  const classes = PHASE_CLASSES[phaseKey] ?? PHASE_CLASSES.planning
  const fill = isCurrentPhase(phaseKey)
    ? classes.current
    : isPhaseCompleted(phaseKey)
      ? classes.done
      : 'bg-muted border-input text-muted-foreground hover:bg-accent'
  // Without a phase picked, the page shows the current one.
  const viewing = props.viewingPhase ? isViewingPhase(phaseKey) : isCurrentPhase(phaseKey)
  return viewing ? `${fill} ring-4 ${classes.ring}` : fill
}

const getPhaseTextClass = (phaseKey: BatchStatus) => {
  if (isViewingPhase(phaseKey) || isCurrentPhase(phaseKey)) {
    return 'text-foreground font-semibold'
  }
  return isPhaseCompleted(phaseKey) ? 'text-foreground' : 'text-muted-foreground'
}

// Inset (from each side) of the connector track so it starts/ends at the
// first/last circle centres. With N equal-width columns, circle i sits at
// ((i + 0.5) / N) of the row width, so the first/last centres are 50/N % in.
const trackInset = computed(() => `${50 / phases.value.length}%`)

// The progress line runs from the first circle centre to the current phase's
// centre: width = (currentIndex / N) of the row.
const progressWidth = computed(() => {
  const idx = Math.max(0, getCurrentPhaseIndex())
  return `${(idx / phases.value.length) * 100}%`
})

// One definition of when a phase started, shared with the conditioning card,
// the batch cards and the batch list (`composables/useBatchPhase.ts`).
//
// What this replaced: a hand-written map that named `fermentation_start_date`
// and `completion_date` -- **neither column has ever existed**, so those two
// pips had silently shown no date since the day this component was written --
// and a `Math.ceil` of an absolute difference off `created_at`, which made a
// batch created three hours ago "1 day in phase" and counted a future date
// upwards (found in the conditioning review).
const getPhaseDate = (phaseKey: BatchStatus) =>
  phaseStartDate(props.batchData, phaseKey, props.history)

// The app's one date format, in the browser's locale (lib/dates).
const formatDate = (date: string | Date | null) => {
  if (!date) return null
  return formatAppDate(date, { empty: '' }) || null
}

// Null, not 0, when there is no record of when the phase started -- the
// template hides the counter rather than claiming "0 days in phase". On live
// that is every complete and archived batch, because there is no `-> complete`
// or `-> archived` row in `batch_workflow_history` anywhere.
const daysInPhase = computed(() =>
  daysInCurrentPhase(props.batchData, props.history)
)

const getProgressPercentage = () => {
  const currentIndex = getCurrentPhaseIndex()
  const totalPhases = phases.value.length
  return Math.round(((currentIndex + 1) / totalPhases) * 100)
}
</script>

<style scoped>
.relative .absolute {
  z-index: 1;
}
</style>
