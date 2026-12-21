<template>
  <div class="w-full">
    <!-- Phase Timeline -->
    <div class="relative">
      <!-- Connector track + progress, positioned in the parent row relative to
           circle centres. Hidden on mobile, where the steps wrap onto 2 rows so
           a single straight track no longer lines up. -->
      <div
        class="absolute top-6 -translate-y-1/2 h-0.5 bg-gray-200 dark:bg-gray-600 hidden sm:block"
        :style="{ left: trackInset, right: trackInset }"
      />
      <div
        class="absolute top-6 -translate-y-1/2 h-0.5 bg-green-600 transition-all duration-300 hidden sm:block"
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
              :class="getPhaseIconColor(phase.key)"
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
          {{ daysInPhase }} {{ daysInPhase === 1 ? 'day' : 'days' }} in phase
        </span>
      </div>
      <div class="flex items-center gap-2">
        <div class="w-24 bg-gray-200 dark:bg-gray-600 rounded-full h-2">
          <div 
            class="bg-amber-500 h-2 rounded-full transition-all duration-300" 
            :style="{ width: `${getProgressPercentage()}%` }"
          ></div>
        </div>
        <span class="text-xs">{{ getProgressPercentage() }}%</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { formatDate as formatAppDate } from '@/lib/dates'
import { computed } from 'vue'
import { Icon } from '#components'
import type { Batch, BatchStatus, WorkflowHistoryEntry } from '@/composables/useBatches'
import { daysInCurrentPhase, phaseOfStatus, phaseStartDate } from '@/composables/useBatchPhase'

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

const phases: Array<{
  key: BatchStatus
  label: string
  icon: string
  description: string
}> = [
  {
    key: 'planning',
    label: 'Planning',
    icon: 'mdi:clipboard-list',
    description:
      'Recipe planning and preparation phase. Review ingredients and prepare for brew day.',
  },
  {
    key: 'brewing',
    label: 'Brewing',
    icon: 'mdi:fire',
    description:
      'Active brewing process. Mashing, boiling, and wort preparation.',
  },
  {
    key: 'fermenting',
    label: 'Fermentation',
    icon: 'mdi:flask',
    description:
      'Primary fermentation phase. Yeast converts sugars to alcohol and CO2.',
  },
  {
    key: 'conditioning',
    label: 'Conditioning',
    icon: 'mdi:keg',
    description:
      'Kegged or bottled. The beer conditions and carbonates in the keg or the bottle.',
  },
  {
    key: 'complete',
    label: 'Complete',
    icon: 'mdi:check-circle',
    description: 'Brewing process completed. Ready for consumption.',
  },
]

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
  return phases.findIndex((phase) => phase.key === currentPhaseKey.value)
}

const getCurrentPhase = () => {
  return phases.find((phase) => phase.key === currentPhaseKey.value)
}

const isPhaseCompleted = (phaseKey: BatchStatus) => {
  const currentIndex = getCurrentPhaseIndex()
  const phaseIndex = phases.findIndex((phase) => phase.key === phaseKey)
  return phaseIndex < currentIndex
}

const isCurrentPhase = (phaseKey: BatchStatus) => {
  return phaseKey === currentPhaseKey.value
}

const getPhaseTooltip = (phaseKey: BatchStatus) => {
  if (isPhaseCompleted(phaseKey)) {
    return `${phases.find((p) => p.key === phaseKey)?.label} - Completed`
  } else if (isCurrentPhase(phaseKey)) {
    return `${phases.find((p) => p.key === phaseKey)?.label} - Current Phase`
  } else {
    return `${phases.find((p) => p.key === phaseKey)?.label} - Upcoming`
  }
}

// Colours (#719): labels at WCAG AA (4.5:1) on the card in both themes, the
// icons 3:1 on their circle. In light mode the -500/-600 shades were 2.5-3.3:1
// as text and white on green-500 / amber-500 under 2.5:1, so the finished and
// current circles are one shade darker and the labels two.
const getPhaseIconClass = (phaseKey: BatchStatus) => {
  // Viewing phase gets a blue highlight
  if (isViewingPhase(phaseKey)) {
    return 'bg-blue-500 border-blue-500 text-white ring-4 ring-blue-500/20'
  }
  if (isPhaseCompleted(phaseKey)) {
    return 'bg-green-600 border-green-600 text-white'
  } else if (isCurrentPhase(phaseKey)) {
    return 'bg-amber-600 border-amber-600 text-white ring-4 ring-amber-600/20'
  } else {
    return 'bg-gray-100 dark:bg-gray-700 border-gray-300 dark:border-gray-600 text-gray-500 dark:text-gray-400 hover:bg-gray-200 dark:hover:bg-gray-600 hover:border-gray-400'
  }
}

const getPhaseIconColor = (phaseKey: BatchStatus) => {
  if (isViewingPhase(phaseKey) || isPhaseCompleted(phaseKey) || isCurrentPhase(phaseKey)) {
    return 'text-white'
  } else {
    return 'text-gray-500 dark:text-gray-400'
  }
}

const getPhaseTextClass = (phaseKey: BatchStatus) => {
  if (isViewingPhase(phaseKey)) {
    return 'text-blue-600 dark:text-blue-400 font-semibold'
  }
  if (isPhaseCompleted(phaseKey)) {
    return 'text-green-700 dark:text-green-500'
  } else if (isCurrentPhase(phaseKey)) {
    return 'text-amber-700 dark:text-amber-500'
  } else {
    return 'text-gray-600 dark:text-gray-400'
  }
}

// Inset (from each side) of the connector track so it starts/ends at the
// first/last circle centres. With N equal-width columns, circle i sits at
// ((i + 0.5) / N) of the row width, so the first/last centres are 50/N % in.
const trackInset = computed(() => `${50 / phases.length}%`)

// Green progress runs from the first circle centre to the current phase's
// centre: width = (currentIndex / N) of the row.
const progressWidth = computed(() => {
  const idx = Math.max(0, getCurrentPhaseIndex())
  return `${(idx / phases.length) * 100}%`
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
  const totalPhases = phases.length
  return Math.round(((currentIndex + 1) / totalPhases) * 100)
}
</script>

<style scoped>
.relative .absolute {
  z-index: 1;
}
</style>
