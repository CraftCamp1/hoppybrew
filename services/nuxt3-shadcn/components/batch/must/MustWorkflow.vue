<script setup lang="ts">
/**
 * The brewing phase of a batch whose steps are not a brew day: a cider's
 * "Must" (docs/beverage-types.md).
 *
 * The steps are data -- the batch's beverage type's steps of the brewing
 * phase (`beverageSteps` in lib/beverageTypes.ts) -- drawn in the brew day's
 * own collapsible card (brewday/BrewDayStepCard.vue). No gating, like the
 * brew day: any step can be opened and worked in any order.
 *
 * What is kept where:
 *
 * - **a step done** is a record of `/batches/{id}/steps` (`useBatchSteps`):
 *   when, and how long to wait before going on. Treating the must starts a
 *   wait, and the server puts a task on the Brew Schedule for the day it
 *   ends, so the calendar and "due today" show it;
 * - **the measurements** (volume into the fermenter, OG) are the batch's own
 *   columns, asked for with the brew day's prompt, so the pages after this
 *   one read them as they do a beer's;
 * - **what was added** is the batch's own ingredient rows;
 * - **the cleaning ticks** are in `brew_day_state`, with the brew day's own
 *   state and save (`useBrewDayState`).
 *
 * The countdown's clock lives here and not in the Treat must card: a card's
 * contents are unmounted while it is closed.
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import BrewDayCleaningPhase from '@/components/batch/brewday/BrewDayCleaningPhase.vue'
import BrewDayStepCard from '@/components/batch/brewday/BrewDayStepCard.vue'
import MustPitchStep from '@/components/batch/must/MustPitchStep.vue'
import MustPrepareStep from '@/components/batch/must/MustPrepareStep.vue'
import MustTreatStep from '@/components/batch/must/MustTreatStep.vue'
import type { BrewDayMiscLine, BrewDayWorkflowBatch, BrewDayYeastLine } from '@/composables/brewDay'
import { useBatchSteps } from '@/composables/useBatchSteps'
import { useBrewDayState } from '@/composables/useBrewDayState'
import { formatClock } from '@/composables/brewVolumes'
import { formatCountdown, waitEndsOn, waitRemainingMs } from '@/lib/batchSteps'
import { beverageSteps, beverageTypeDefinition } from '@/lib/beverageTypes'
import { batchMustRows, isMustUse, mustLitres } from '@/lib/must'

const props = defineProps<{
  batch: BrewDayWorkflowBatch & { beverage_type?: string | null; batch_size?: number | null }
  /** A viewer: the steps are shown, with nothing to record. */
  readOnly?: boolean
}>()

const emit = defineEmits<{
  /** An ingredient was added to the batch: read the batch again. */
  refetch: []
  /** A step was recorded or taken back: its task and its note changed. */
  'steps-changed': []
}>()

const batch = () => props.batch
const { state, cancelPendingSave } = useBrewDayState(batch)
const { steps, loadError, busyKey, errors, load, recordOf, record, undo } = useBatchSteps(
  () => props.batch?.id
)

const definition = computed(() => beverageTypeDefinition(props.batch?.beverage_type))
const stepCards = computed(() => beverageSteps(props.batch?.beverage_type, 'brewing'))
const waitOf = (key: string) => stepCards.value.find((step) => step.key === key)?.waitHours ?? null

const rows = computed(() => batchMustRows(props.batch))
const additives = computed<BrewDayMiscLine[]>(() =>
  (props.batch?.inventory_miscs || []).filter((line) => isMustUse(line.use))
)
const yeasts = computed<BrewDayYeastLine[]>(() => props.batch?.inventory_yeasts || [])
const litres = computed(() => mustLitres(props.batch))

// ── The clock the countdown reads ───────────────────────────────────────────
const now = ref(Date.now())
let tick: ReturnType<typeof setInterval> | null = null

const treatRecord = computed(() => recordOf('treat_must'))
const treatRemainingMs = computed(() => waitRemainingMs(treatRecord.value, now.value))

// ── Which cards are open: UI only, like the brew day's ──────────────────────
/**
 * The step the day has reached: the first, in order, with no record. A step
 * that may be left out counts until a later step is recorded -- with the
 * yeast pitched, an untreated must was left untreated, not forgotten.
 */
function currentStep(): string {
  const waiting = treatRecord.value && treatRemainingMs.value > 0 && !recordOf('pitch')
  if (waiting) return 'treat_must'
  const cards = stepCards.value
  const next = cards.find(
    (step, at) =>
      !recordOf(step.key) &&
      !(step.optional && cards.slice(at + 1).some((later) => recordOf(later.key)))
  )
  return next?.key ?? cards[cards.length - 1]?.key ?? ''
}
const openSteps = ref<string[]>([currentStep()])
const isOpen = (key: string) => openSteps.value.includes(key)
function toggle(key: string) {
  openSteps.value = isOpen(key)
    ? openSteps.value.filter((k) => k !== key)
    : [...openSteps.value, key]
}
function openOnly(key: string) {
  if (key) openSteps.value = [key]
}

// ── Recording ───────────────────────────────────────────────────────────────
async function markDone(key: string, waitHours?: number) {
  const doneAt = new Date()
  const saved = await record({
    step_key: key,
    done_at: doneAt.toISOString(),
    ...(waitHours === undefined
      ? {}
      : { wait_hours: waitHours, wait_ends_on: waitEndsOn(doneAt, waitHours) }),
  })
  if (!saved) return
  emit('steps-changed')
  // On to the next step, unless this one now has a countdown to watch.
  if (!(saved.wait_until && waitRemainingMs(saved, Date.now()) > 0)) openOnly(currentStep())
}
async function takeBack(key: string) {
  if (await undo(key)) emit('steps-changed')
}

/** What a step's header says beside its name. */
function badgeOf(key: string): { text: string; tone: 'done' | 'wait' | 'muted' } | null {
  const done = recordOf(key)
  if (key === 'treat_must' && done && treatRemainingMs.value > 0) {
    return { text: formatCountdown(treatRemainingMs.value) ?? '', tone: 'wait' }
  }
  if (done) {
    const clock = formatClock(done.done_at)
    return { text: clock ? `Done ${clock}` : 'Done', tone: 'done' }
  }
  if (key === 'cleaning') {
    const tasks = definition.value.cleaningTasks
    const ticked = tasks.filter((task) => state.cleaning[task.key]).length
    return ticked > 0 ? { text: `${ticked}/${tasks.length}`, tone: 'muted' } : null
  }
  const step = stepCards.value.find((card) => card.key === key)
  return step?.optional ? { text: 'optional', tone: 'muted' } : null
}
const BADGE_TONES = {
  done: 'bg-green-100 text-green-800 dark:bg-green-950/50 dark:text-green-300',
  wait: 'bg-amber-100 text-amber-900 dark:bg-amber-950/50 dark:text-amber-200',
  muted: 'bg-muted text-muted-foreground',
}

onMounted(async () => {
  tick = setInterval(() => (now.value = Date.now()), 1000)
  await load()
  openOnly(currentStep())
})
onBeforeUnmount(() => {
  if (tick) clearInterval(tick)
  cancelPendingSave()
})
// Another batch on the same page instance: its own steps.
watch(
  () => props.batch?.id,
  async () => {
    await load()
    openOnly(currentStep())
  }
)

defineExpose({ steps })
</script>

<template>
  <div class="space-y-3" data-testid="must-workflow">
    <p v-if="loadError" class="text-sm text-destructive" role="alert" data-testid="must-steps-error">
      {{ loadError }}
    </p>

    <BrewDayStepCard
      v-for="step in stepCards"
      :key="step.key"
      :icon="step.icon"
      :label="step.label"
      :open="isOpen(step.key)"
      :data-testid="`must-step-${step.key}`"
      @toggle="toggle(step.key)"
    >
      <template #badge>
        <span
          v-if="badgeOf(step.key)"
          class="rounded px-1.5 py-0.5 text-[10px] font-medium tabular-nums"
          :class="BADGE_TONES[badgeOf(step.key)!.tone]"
          :data-testid="`must-step-badge-${step.key}`"
        >
          {{ badgeOf(step.key)!.text }}
        </span>
      </template>

      <MustPrepareStep
        v-if="step.key === 'prepare_must'"
        :batch="props.batch"
        :state="state"
        :rows="rows"
        :record="recordOf(step.key)"
        :busy="busyKey === step.key"
        :error="errors[step.key]"
        :read-only="readOnly"
        @done="markDone(step.key)"
        @undo="takeBack(step.key)"
      />
      <MustTreatStep
        v-else-if="step.key === 'treat_must'"
        :batch-id="props.batch?.id"
        :additives="additives"
        :litres="litres"
        :record="treatRecord"
        :wait-remaining-ms="treatRemainingMs"
        :default-wait-hours="waitOf(step.key)"
        :busy="busyKey === step.key"
        :error="errors[step.key]"
        :read-only="readOnly"
        @record="(hours) => markDone(step.key, hours)"
        @undo="takeBack(step.key)"
        @refetch="emit('refetch')"
      />
      <MustPitchStep
        v-else-if="step.key === 'pitch'"
        :yeasts="yeasts"
        :record="recordOf(step.key)"
        :treat-record="treatRecord"
        :wait-remaining-ms="treatRemainingMs"
        :busy="busyKey === step.key"
        :error="errors[step.key]"
        :read-only="readOnly"
        @done="markDone(step.key)"
        @undo="takeBack(step.key)"
      />
      <BrewDayCleaningPhase
        v-else-if="step.key === 'cleaning'"
        :state="state"
        :tasks="definition.cleaningTasks"
      />
      <p v-else class="text-sm text-muted-foreground">Nothing to record at this step yet.</p>
    </BrewDayStepCard>
  </div>
</template>
