<script setup lang="ts">
/**
 * A step that adds something and then waits: a cider's Treat must (Campden,
 * then a day before the yeast) and its Stabilise (sorbate and Campden, then
 * a day before sweetening or packaging). One card body for both, so the
 * second is not a copy of the first; the words are the caller's (`texts`).
 *
 * What is added is the batch's own ingredient rows: the additives the recipe
 * planned for this step are listed, and the step's usual ones (`treatments`)
 * can be added here with the planning page's own call (`addBatchMisc`), so an
 * addition made on the day shows on Planning too. The step's record holds
 * when it was done and how long to wait; the server puts a task on the Brew
 * Schedule for the day the wait ends (`modules/batch_steps.py`), which is how
 * the calendar and "due today" come to know about it.
 */
import { computed, ref, watch } from 'vue'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import MustStepDone from '@/components/batch/must/MustStepDone.vue'
import type { BrewDayMiscLine } from '@/composables/brewDay'
import { failureReason } from '@/composables/useBatchIngredientRows'
import { useInventory } from '@/composables/useInventory'
import { useToast } from '@/composables/useToast'
import {
  formatCountdown,
  formatStepMoment,
  parseWaitHours,
  type BatchStepRecord,
} from '@/lib/batchSteps'
import { suggestedTreatmentGrams, type MustTreatment } from '@/lib/must'

/** The step's own words. */
export interface TreatAndWaitTexts {
  /** The heading over what goes in: "Into the must". */
  listTitle: string
  /** When nothing is planned for the step. */
  listEmpty: string
  /** The label of the wait: "Wait before pitching". */
  waitLabel: string
  /** While the wait runs, before the moment it ends: "Pitch the yeast from". */
  waitUntilLead: string
  /** Once the wait is over: "The wait is over: pitch the yeast." */
  waitOver: string
  /** The recorded line: "Treated". */
  doneLabel: string
  /** The button, with a wait and without one. */
  recordWithWait: string
  recordWithoutWait: string
  /** What a viewer reads when the step was not done. */
  notDone: string
}

const props = defineProps<{
  batchId?: number | string | null
  /** The batch's additives that go in at this step. */
  additives: readonly BrewDayMiscLine[]
  /** What the step offers to add when the batch does not hold it (`MUST_TREATMENTS`, `STABILISERS`). */
  treatments: readonly MustTreatment[]
  /** The `use` an addition made here is written with. */
  use: string
  /** The litres treated, for the suggested doses; null when not known. */
  litres: number | null
  record: BatchStepRecord | null
  /** What is left of the wait, in milliseconds; 0 when over or none. */
  waitRemainingMs: number
  /** The step's own wait, in hours (lib/beverageTypes.ts). */
  defaultWaitHours: number | null
  texts: TreatAndWaitTexts
  /** Prefixes of the test ids: the step's, its list's and an offered addition's. */
  testId: string
  listTestId: string
  treatmentTestId: string
  busy?: boolean
  error?: string | null
  readOnly?: boolean
}>()

const emit = defineEmits<{
  /** Record the step with this wait, in hours (0 for none). */
  record: [waitHours: number]
  undo: []
  /** An additive was added to the batch: read the batch again. */
  refetch: []
}>()

const { addBatchMisc } = useInventory()
const toast = useToast()

// ── The wait ────────────────────────────────────────────────────────────────
const waitText = ref(String(props.defaultWaitHours ?? 0))
const waitHours = computed(() => parseWaitHours(waitText.value))
function submit() {
  if (waitHours.value == null) return
  emit('record', waitHours.value)
}

// ── The step's usual additions, when the plan does not hold them ────────────
/** The treatments no additive of the batch already is. */
const offered = computed(() =>
  props.treatments.filter(
    (treatment) => !props.additives.some((line) => treatment.match.test(String(line.name || '')))
  )
)
const amounts = ref<Record<string, string>>({})
const suggestionOf = (treatment: MustTreatment) => suggestedTreatmentGrams(treatment, props.litres)
// A box starts on the suggested dose and follows it until it is typed in.
watch(
  () => [props.litres, offered.value.map((t) => t.key).join(',')],
  () => {
    for (const treatment of offered.value) {
      const suggested = suggestionOf(treatment)
      const current = amounts.value[treatment.key]
      if (current === undefined || current === '') {
        amounts.value[treatment.key] = suggested == null ? '' : String(suggested)
      }
    }
  },
  { immediate: true }
)
const typedGrams = (treatment: MustTreatment) => {
  const amount = Number(String(amounts.value[treatment.key] ?? '').trim().replace(',', '.'))
  return Number.isFinite(amount) && amount > 0 ? amount : null
}
const adding = ref<string | null>(null)
// A refused add says why and keeps what was typed, like the planning card's (#667).
async function add(treatment: MustTreatment) {
  const grams = typedGrams(treatment)
  if (grams == null || !props.batchId || adding.value) return
  adding.value = treatment.key
  try {
    await addBatchMisc({
      name: treatment.name,
      type: treatment.type,
      use: props.use,
      amount: grams,
      amount_is_weight: true,
      display_amount: `${grams} g`,
      batch_id: props.batchId,
    })
  } catch (error) {
    toast.error(`${treatment.name} was not added to the batch${failureReason(error)}`)
    return
  } finally {
    adding.value = null
  }
  emit('refetch')
}

const amountOf = (line: BrewDayMiscLine) => {
  const shown = String((line as { display_amount?: string | null }).display_amount ?? '').trim()
  if (shown) return shown
  return line.amount == null || line.amount === '' ? '' : `${line.amount} ${line.unit || 'g'}`
}
</script>

<template>
  <slot name="intro" />

  <!-- What goes in: the batch's own additives for this step -->
  <div class="mb-3" :data-testid="listTestId">
    <p class="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">
      {{ texts.listTitle }}
    </p>
    <ul class="space-y-1 text-sm">
      <li
        v-for="(line, index) in additives"
        :key="line.id ?? index"
        class="flex flex-wrap items-baseline justify-between gap-x-3"
      >
        <span>{{ line.name || 'Unnamed' }}</span>
        <span class="font-medium tabular-nums">{{ amountOf(line) }}</span>
      </li>
      <li v-if="!additives.length" class="text-xs text-muted-foreground">
        {{ texts.listEmpty }}
      </li>
    </ul>
  </div>

  <!-- Add the step's usual additions to the batch, when they are not there yet -->
  <div v-if="!readOnly && !record && offered.length" class="mb-3 space-y-2">
    <div
      v-for="treatment in offered"
      :key="treatment.key"
      class="rounded-lg border bg-muted/30 p-3"
      :data-testid="`${treatmentTestId}-${treatment.key}`"
    >
      <Label :for="`${treatmentTestId}-${treatment.key}`" class="text-sm font-medium">
        {{ treatment.name }}
      </Label>
      <p class="mt-1 text-xs text-muted-foreground">{{ treatment.hint }}</p>
      <div class="mt-2 flex items-center gap-2">
        <div class="relative min-w-0 flex-1 sm:max-w-[12rem]">
          <Input
            :id="`${treatmentTestId}-${treatment.key}`"
            v-model="amounts[treatment.key]"
            type="text"
            inputmode="decimal"
            enterkeyhint="done"
            autocomplete="off"
            class="h-11 pr-8 text-base"
            placeholder="amount"
            @keydown.enter.prevent="add(treatment)"
          />
          <span class="pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm text-muted-foreground">g</span>
        </div>
        <Button
          type="button"
          variant="outline"
          class="h-11 shrink-0 px-4"
          :disabled="typedGrams(treatment) == null || adding !== null"
          :data-testid="`${treatmentTestId}-add-${treatment.key}`"
          @click="add(treatment)"
        >
          {{ adding === treatment.key ? 'Adding...' : 'Add to batch' }}
        </Button>
      </div>
    </div>
  </div>

  <!-- Recorded: when, and the wait -->
  <template v-if="record">
    <MustStepDone
      :label="texts.doneLabel"
      :when="formatStepMoment(record.done_at)"
      :busy="busy"
      :read-only="readOnly"
      :test-id="testId"
      @undo="$emit('undo')"
    />
    <div
      v-if="record.wait_until"
      class="mt-3 rounded-lg border p-4 text-center"
      :class="waitRemainingMs > 0
        ? 'border-amber-300 bg-amber-50 dark:border-amber-700 dark:bg-amber-950/30'
        : 'border-green-300 bg-green-50 dark:border-green-800 dark:bg-green-950/30'"
      :data-testid="`${testId}-wait`"
    >
      <template v-if="waitRemainingMs > 0">
        <p class="text-xs font-medium uppercase tracking-wide text-muted-foreground">
          {{ texts.waitLabel }}
        </p>
        <p class="mt-1 text-3xl font-semibold tabular-nums" :data-testid="`${testId}-countdown`">
          {{ formatCountdown(waitRemainingMs) }}
        </p>
        <p class="mt-1 text-sm text-muted-foreground">
          {{ texts.waitUntilLead }} {{ formatStepMoment(record.wait_until) }}.
        </p>
      </template>
      <template v-else>
        <p class="flex items-center justify-center gap-2 text-base font-semibold text-green-800 dark:text-green-300">
          <Icon name="mdi:check-circle" class="h-5 w-5" />
          {{ texts.waitOver }}
        </p>
        <p class="mt-1 text-sm text-muted-foreground">
          It ended {{ formatStepMoment(record.wait_until) }}.
        </p>
      </template>
      <p v-if="record.task_id" class="mt-2 text-xs text-muted-foreground">
        The Brew Schedule has a task for that day, so the calendar and the dashboard show it.
      </p>
    </div>
  </template>

  <!-- Not recorded yet: the wait, and the button -->
  <div v-else-if="!readOnly" class="flex flex-wrap items-end gap-2">
    <div class="space-y-1">
      <Label :for="`${testId}-wait-hours`" class="text-xs text-muted-foreground">
        {{ texts.waitLabel }}
      </Label>
      <div class="relative w-32">
        <Input
          :id="`${testId}-wait-hours`"
          v-model="waitText"
          type="text"
          inputmode="decimal"
          enterkeyhint="done"
          autocomplete="off"
          class="h-11 pr-8 text-base"
          :aria-invalid="waitHours == null"
          :data-testid="`${testId}-wait-hours`"
          @keydown.enter.prevent="submit"
        />
        <span class="pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm text-muted-foreground">h</span>
      </div>
    </div>
    <Button
      type="button"
      class="min-h-11"
      :disabled="busy || waitHours == null"
      :data-testid="`${testId}-record`"
      @click="submit"
    >
      <Icon name="mdi:timer-sand" class="mr-2 h-4 w-4" />
      {{ busy ? 'Saving...' : waitHours ? texts.recordWithWait : texts.recordWithoutWait }}
    </Button>
  </div>
  <p v-else class="text-sm text-muted-foreground">{{ texts.notDone }}</p>
  <p
    v-if="!record && !readOnly && waitHours == null"
    class="mt-1 text-xs text-destructive"
    role="alert"
  >
    A wait is a number of hours from 0 to 720.
  </p>
  <p v-if="error" class="mt-1 text-sm text-destructive" role="alert" :data-testid="`${testId}-error`">
    {{ error }}
  </p>
</template>
