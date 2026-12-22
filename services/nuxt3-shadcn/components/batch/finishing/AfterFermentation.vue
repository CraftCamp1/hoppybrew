<script setup lang="ts">
/**
 * "After fermentation": the optional steps between a finished fermentation
 * and the glass, for a drink that has them -- a cider's Stabilise and
 * Back-sweeten (docs/beverage-types.md).
 *
 * The steps are data, as on the Must page: the batch's beverage type's steps
 * of the fermenting phase (`beverageSteps` in lib/beverageTypes.ts), drawn
 * in the brew day's own collapsible card (brewday/BrewDayStepCard.vue). A
 * beer has none, and this draws nothing for it.
 *
 * It is shown twice, because the work is done in either place: on the
 * Fermentation page above "Keg or bottle it", and in the Conditioning page's
 * Setup view, since many stabilise and sweeten in the keg.
 *
 * What is kept where:
 *
 * - **a step done** is a record of `/batches/{id}/steps` (`useBatchSteps`).
 *   Stabilising starts a wait, and the server puts a task on the Brew
 *   Schedule for the day it ends; the back-sweetening's record holds the
 *   gravity before and after and the volume it went into;
 * - **what was added** is the batch's own rows: additives with the use
 *   "Stabilise", fermentables with the stage "Back-sweeten";
 * - **the ABV and the warning** come with the batch (`finishing`), worked
 *   out by the server on every read.
 *
 * So every change here ends in `changed`: the page reads the batch again,
 * and with it the figures.
 */
import { computed, onActivated, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import BrewDayStepCard from '@/components/batch/brewday/BrewDayStepCard.vue'
import BackSweetenStep, {
  type BackSweetenMeasurements,
} from '@/components/batch/finishing/BackSweetenStep.vue'
import StabiliseStep from '@/components/batch/finishing/StabiliseStep.vue'
import type { BrewDayMiscLine } from '@/composables/brewDay'
import { formatClock } from '@/composables/brewVolumes'
import { useBatchSteps } from '@/composables/useBatchSteps'
import type { Batch } from '@/composables/useBatches'
import { formatCountdown, waitEndsOn, waitRemainingMs } from '@/lib/batchSteps'
import { beverageSteps } from '@/lib/beverageTypes'
import {
  BACK_SWEETEN_STEP,
  STABILISE_STEP,
  backSweetenRows,
  isStabiliseUse,
} from '@/lib/finishing'
import { mustLitres } from '@/lib/must'

const props = defineProps<{
  batch: Batch
  /** A viewer: the steps are shown, with nothing to record. */
  readOnly?: boolean
}>()

const emit = defineEmits<{
  /** A row or a step changed: read the batch again (its `finishing` follows). */
  changed: []
  /** A step was recorded or taken back: its task and its note changed. */
  'steps-changed': []
}>()

const { loadError, busyKey, errors, load, recordOf, record, undo } = useBatchSteps(
  () => props.batch?.id
)

const stepCards = computed(() => beverageSteps(props.batch?.beverage_type, 'fermenting'))
const waitOf = (key: string) => stepCards.value.find((step) => step.key === key)?.waitHours ?? null

const additives = computed<BrewDayMiscLine[]>(() =>
  ((props.batch?.inventory_miscs || []) as BrewDayMiscLine[]).filter((line) => isStabiliseUse(line.use))
)
const sweeteners = computed(() => backSweetenRows(props.batch))
const finishing = computed(() => props.batch?.finishing ?? null)

/**
 * The litres the steps work on: what was kegged or bottled once the batch is
 * packaged, else what the fermenter holds (`mustLitres`).
 */
const litres = computed(() => {
  const packaged = Number(props.batch?.packaged_volume_l)
  if (Number.isFinite(packaged) && packaged > 0) return packaged
  return mustLitres(props.batch)
})

// ── The clock the countdown reads: here, as a card's contents are unmounted while closed ──
const now = ref(Date.now())
let tick: ReturnType<typeof setInterval> | null = null
const stabiliseRecord = computed(() => recordOf(STABILISE_STEP))
const stabiliseRemainingMs = computed(() => waitRemainingMs(stabiliseRecord.value, now.value))

// ── Which cards are open: UI only. Both are optional, so both start closed ──
const openSteps = ref<string[]>([])
const isOpen = (key: string) => openSteps.value.includes(key)
function toggle(key: string) {
  openSteps.value = isOpen(key)
    ? openSteps.value.filter((k) => k !== key)
    : [...openSteps.value, key]
}
/** A running wait is worth seeing without a tap. */
function openWaiting() {
  if (stabiliseRemainingMs.value > 0 && !isOpen(STABILISE_STEP)) {
    openSteps.value = [...openSteps.value, STABILISE_STEP]
  }
}

// ── Recording ───────────────────────────────────────────────────────────────
function changed() {
  emit('steps-changed')
  emit('changed')
}
async function stabilise(waitHours: number) {
  const doneAt = new Date()
  const saved = await record({
    step_key: STABILISE_STEP,
    done_at: doneAt.toISOString(),
    wait_hours: waitHours,
    wait_ends_on: waitEndsOn(doneAt, waitHours),
  })
  if (saved) changed()
}
/** The first record is dated now; a later save changes the measurements and keeps the date. */
async function backSweeten(measurements: BackSweetenMeasurements) {
  const existing = recordOf(BACK_SWEETEN_STEP)
  const saved = await record({
    step_key: BACK_SWEETEN_STEP,
    ...(existing ? {} : { done_at: new Date().toISOString() }),
    ...measurements,
  })
  if (saved) changed()
}
async function takeBack(key: string) {
  if (await undo(key)) changed()
}

/** What a step's header says beside its name. */
function badgeOf(key: string): { text: string; tone: 'done' | 'wait' | 'warn' | 'muted' } {
  const done = recordOf(key)
  if (key === STABILISE_STEP && done && stabiliseRemainingMs.value > 0) {
    return { text: formatCountdown(stabiliseRemainingMs.value) ?? '', tone: 'wait' }
  }
  if (key === BACK_SWEETEN_STEP && finishing.value?.refermentation_risk) {
    return { text: 'can ferment again', tone: 'warn' }
  }
  if (done) {
    const clock = formatClock(done.done_at)
    return { text: clock ? `Done ${clock}` : 'Done', tone: 'done' }
  }
  return { text: 'optional', tone: 'muted' }
}
const BADGE_TONES = {
  done: 'bg-green-100 text-green-800 dark:bg-green-950/50 dark:text-green-300',
  wait: 'bg-amber-100 text-amber-900 dark:bg-amber-950/50 dark:text-amber-200',
  warn: 'bg-amber-100 text-amber-900 dark:bg-amber-950/50 dark:text-amber-200',
  muted: 'bg-muted text-muted-foreground',
}

onMounted(async () => {
  tick = setInterval(() => (now.value = Date.now()), 1000)
  await load()
  openWaiting()
})
// The page keeps its phases alive, and the same steps are recorded from two
// of them: coming back to one reads what the other may have changed.
let mounted = false
onActivated(() => {
  if (mounted) load()
  mounted = true
})
onBeforeUnmount(() => {
  if (tick) clearInterval(tick)
})
// Another batch on the same page instance: its own steps.
watch(
  () => props.batch?.id,
  async () => {
    openSteps.value = []
    await load()
    openWaiting()
  }
)
</script>

<template>
  <section
    v-if="stepCards.length"
    class="space-y-3 rounded-xl border bg-card p-4 text-card-foreground shadow-sm"
    aria-labelledby="after-fermentation-title"
    data-testid="after-fermentation"
  >
    <div>
      <h3 id="after-fermentation-title" class="text-base font-semibold leading-none tracking-tight">
        After fermentation
      </h3>
      <p class="mt-1.5 text-sm text-muted-foreground">
        Both steps are optional, and both can be done in the fermenter or in the keg.
      </p>
    </div>

    <p v-if="loadError" class="text-sm text-destructive" role="alert" data-testid="finishing-steps-error">
      {{ loadError }}
    </p>

    <BrewDayStepCard
      v-for="step in stepCards"
      :key="step.key"
      :icon="step.icon"
      :label="step.label"
      :open="isOpen(step.key)"
      :data-testid="`finishing-step-${step.key}`"
      @toggle="toggle(step.key)"
    >
      <template #badge>
        <span
          class="rounded px-1.5 py-0.5 text-[10px] font-medium tabular-nums"
          :class="BADGE_TONES[badgeOf(step.key).tone]"
          :data-testid="`finishing-step-badge-${step.key}`"
        >
          {{ badgeOf(step.key).text }}
        </span>
      </template>

      <StabiliseStep
        v-if="step.key === STABILISE_STEP"
        :batch-id="props.batch?.id"
        :additives="additives"
        :sorbate="finishing?.sorbate ?? null"
        :litres="litres"
        :record="stabiliseRecord"
        :wait-remaining-ms="stabiliseRemainingMs"
        :default-wait-hours="waitOf(step.key)"
        :busy="busyKey === step.key"
        :error="errors[step.key]"
        :read-only="readOnly"
        @record="stabilise"
        @undo="takeBack(step.key)"
        @refetch="emit('changed')"
      />
      <BackSweetenStep
        v-else-if="step.key === BACK_SWEETEN_STEP"
        :batch-id="props.batch?.id"
        :rows="sweeteners"
        :finishing="finishing"
        :record="recordOf(step.key)"
        :litres="litres"
        :measured-og="props.batch?.measured_og"
        :measured-fg="props.batch?.measured_fg"
        :stabilise-remaining-ms="stabiliseRemainingMs"
        :busy="busyKey === step.key"
        :error="errors[step.key]"
        :read-only="readOnly"
        @record="backSweeten"
        @undo="takeBack(step.key)"
        @refetch="emit('changed')"
      />
      <p v-else class="text-sm text-muted-foreground">Nothing to record at this step yet.</p>
    </BrewDayStepCard>
  </section>
</template>
