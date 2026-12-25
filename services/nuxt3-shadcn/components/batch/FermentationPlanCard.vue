<script setup lang="ts">
/**
 * The fermentation plan in the fermentation page's Plan view: "where are we"
 * and "what is the whole plan". The Trend view sums the same up in one line
 * above the chart (FermentationStatusStrip) and draws the steps behind it.
 *
 * A batch on the original install (7 Dec 2026) had a five-step profile -- primary
 * 18 C, free rise to 20 C, dry hop, cold crash under pressure, keg -- and the
 * fermentation page showed none of it: the profile lived on the planning page
 * only, and nothing knew when the yeast had gone in. This card shows
 *
 * - **Now:** the current step, day X of Y, whether the temperature is still
 *   ramping, the target temperature and pressure, what the step is for (the
 *   step's notes, in the brewer's words), and what comes next and when;
 * - **Pitched at:** the anchor every date is counted from, editable, because
 *   the status button and the pitch were 8 hours apart on batch 34;
 * - **The plan:** every step as a tile on a horizontal timeline, the current
 *   one highlighted, past ones muted.
 *
 * Presentational: the plan comes from `GET /batches/{id}/fermentation/plan`
 * via the parent, and a new pitch time goes back up as `update-pitch-time`.
 */
import { computed, ref, watch } from 'vue'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Icon } from '#components'
import type { FermentationPlan, PlanStep } from '@/composables/useFermentationSeries'
import {
  formatDay,
  formatDays,
  formatStepPressure,
  formatTemp,
  formatWhen,
  relativeTo,
  stepDays,
} from '@/composables/fermentationPlanFormat'
import { usePressureUnit } from '@/composables/usePressureUnit'

const props = defineProps<{
  plan: FermentationPlan | null
  /** `batches.fermentation_started_at` as the batch has it. */
  startedAt?: string | null
  saving?: boolean
}>()

const emit = defineEmits<{
  'update-pitch-time': [value: string | null]
}>()

const pressureFirst = usePressureUnit()
const formatPressure = (step: PlanStep) => formatStepPressure(step, pressureFirst.value)

const steps = computed<PlanStep[]>(() => props.plan?.steps ?? [])
const current = computed<PlanStep | null>(() => {
  const i = props.plan?.current_index
  return i != null ? steps.value[i] ?? null : null
})
const upcoming = computed<PlanStep | null>(() => {
  const i = props.plan?.next_index
  return i != null ? steps.value[i] ?? null : null
})
const previousTemperature = computed(() => {
  const i = props.plan?.current_index
  if (i == null || i === 0) return null
  return steps.value[i - 1]?.temperature_c ?? null
})

// --- formatting (shared with the status strip above the chart) -----------

const relative = (iso: string | null | undefined) => relativeTo(iso, props.plan?.now)

const stepState = (step: PlanStep) => {
  const plan = props.plan
  if (!plan) return 'future'
  if (plan.status === 'complete') return 'past'
  if (plan.current_index == null) return 'future'
  if (step.index < plan.current_index) return 'past'
  if (step.index === plan.current_index) return 'current'
  return 'future'
}

// --- pitch time ------------------------------------------------------------

/** An ISO string as the value of an `<input type="datetime-local">` (local time). */
const toLocalInput = (iso: string | null | undefined) => {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const local = new Date(d.getTime() - d.getTimezoneOffset() * 60000)
  return local.toISOString().slice(0, 16)
}

const pitchInput = ref(toLocalInput(props.startedAt ?? props.plan?.started_at))
watch(
  () => props.startedAt ?? props.plan?.started_at,
  (value) => {
    pitchInput.value = toLocalInput(value)
  }
)

const pitchChanged = computed(
  () => pitchInput.value !== toLocalInput(props.startedAt ?? props.plan?.started_at)
)

const savePitchTime = () => {
  if (!pitchInput.value) {
    emit('update-pitch-time', null)
    return
  }
  const d = new Date(pitchInput.value) // datetime-local is read as local time
  if (Number.isNaN(d.getTime())) return
  emit('update-pitch-time', d.toISOString())
}
</script>

<template>
  <div class="space-y-6">
    <!-- Now -->
    <Card data-testid="fermentation-now">
      <CardHeader>
        <CardTitle class="flex items-center gap-2">
          <Icon name="mdi:clock-outline" class="h-5 w-5 text-stage-fermenting" />
          Now
        </CardTitle>
        <CardDescription v-if="plan?.profile">
          Plan: {{ plan.profile.name }}
        </CardDescription>
      </CardHeader>
      <CardContent class="space-y-4">
        <div v-if="!plan || plan.status === 'no_profile'" class="text-sm text-muted-foreground">
          No fermentation profile is linked to this batch. Choose one on the
          Planning page and its steps will show here, with targets on the chart.
        </div>

        <template v-else-if="plan.status === 'in_progress' && current">
          <div class="flex flex-wrap items-baseline justify-between gap-2">
            <p class="text-lg font-semibold" data-testid="now-step">
              {{ current.name }}
            </p>
            <p class="text-sm text-muted-foreground" data-testid="now-day">
              Day {{ plan.day_of_step }} of {{ stepDays(current) }}
            </p>
          </div>
          <div class="grid grid-cols-2 gap-3 text-sm md:grid-cols-3">
            <div>
              <p class="text-muted-foreground">Target temperature</p>
              <p class="font-medium" data-testid="now-temperature">
                <template v-if="plan.current_phase === 'ramp' && previousTemperature != null">
                  Ramping {{ formatTemp(previousTemperature) }} →
                  {{ formatTemp(current.temperature_c) }}
                </template>
                <template v-else>{{ formatTemp(current.temperature_c) }}</template>
              </p>
            </div>
            <div v-if="formatPressure(current)">
              <p class="text-muted-foreground">Target pressure</p>
              <p class="font-medium" data-testid="now-pressure">
                {{ formatPressure(current) }}
              </p>
            </div>
            <div>
              <p class="text-muted-foreground">Step ends</p>
              <p class="font-medium">{{ formatWhen(current.end) }}</p>
            </div>
          </div>
          <p v-if="current.notes" class="text-sm" data-testid="now-notes">
            {{ current.notes }}
          </p>
        </template>

        <div
          v-else-if="plan.status === 'complete'"
          class="text-sm"
          data-testid="now-complete"
        >
          The plan finished {{ formatWhen(plan.ends_at) }}.
        </div>

        <div v-else class="text-sm" data-testid="now-not-started">
          <template v-if="plan.started_at">
            Fermentation starts {{ formatWhen(plan.started_at) }}.
          </template>
          <template v-else>
            Not started: set the pitch time below to lay the plan out in time.
          </template>
        </div>

        <p
          v-if="upcoming && plan && plan.status !== 'complete'"
          class="rounded-md border bg-muted/40 p-3 text-sm"
          data-testid="now-next"
        >
          <span class="font-medium">Next: {{ upcoming.name }}</span>
          <template v-if="upcoming.temperature_c != null">
            at {{ formatTemp(upcoming.temperature_c) }}</template
          ><template v-if="plan.next_starts_at">
            · {{ formatWhen(plan.next_starts_at) }} ({{ relative(plan.next_starts_at) }})</template
          >
        </p>

        <!-- The anchor. A datetime-local input is local time; it goes up as
             UTC ISO, which is what the column stores. -->
        <div class="flex flex-wrap items-end gap-2 border-t pt-4">
          <div class="min-w-[14rem]">
            <label for="pitch-time" class="text-sm font-medium">Pitched at</label>
            <Input
              id="pitch-time"
              v-model="pitchInput"
              data-testid="pitch-time"
              type="datetime-local"
            />
          </div>
          <Button
            size="sm"
            variant="outline"
            data-testid="pitch-time-save"
            :disabled="saving || !pitchChanged"
            @click="savePitchTime"
          >
            Save
          </Button>
          <p class="w-full text-xs text-muted-foreground">
            Every step's dates are counted from this moment. Starting
            fermentation fills it in; correct it if the yeast went in later.
          </p>
        </div>
      </CardContent>
    </Card>

    <!-- The whole plan -->
    <Card v-if="steps.length" data-testid="fermentation-plan">
      <CardHeader>
        <CardTitle class="flex items-center gap-2">
          <Icon name="mdi:chart-timeline-variant" class="h-5 w-5 text-stage-fermenting" />
          Fermentation plan
        </CardTitle>
        <CardDescription>
          Each step ramps from the previous temperature, then holds.
          <template v-if="plan?.ends_at"> Ends {{ formatWhen(plan.ends_at) }}.</template>
        </CardDescription>
      </CardHeader>
      <CardContent>
        <ol class="flex gap-3 overflow-x-auto pb-2">
          <li
            v-for="step in steps"
            :key="step.index"
            :data-testid="`plan-step-${step.index}`"
            :data-state="stepState(step)"
            class="min-w-[12rem] max-w-[16rem] flex-1 rounded-lg border p-3 text-sm"
            :class="{
              'border-primary ring-2 ring-primary/40': stepState(step) === 'current',
              'opacity-60': stepState(step) === 'past',
            }"
          >
            <div class="mb-1 flex items-center justify-between gap-2">
              <span class="font-semibold">{{ step.index + 1 }}. {{ step.name }}</span>
              <span
                v-if="stepState(step) === 'current'"
                class="rounded bg-primary px-1.5 py-0.5 text-[10px] font-medium uppercase text-primary-foreground"
                >now</span
              >
            </div>
            <p class="text-muted-foreground">
              <template v-if="step.start">
                {{ formatDay(step.start) }} → {{ formatDay(step.end) }}
              </template>
              <template v-else>{{ formatDays(step.total_days) }}</template>
            </p>
            <p class="mt-1">
              <span class="font-medium">{{ formatTemp(step.temperature_c) }}</span>
              <span class="text-muted-foreground">
                · {{ formatDays(step.hold_days) }}<template v-if="step.ramp_days > 0">
                  after a {{ formatDays(step.ramp_days) }} ramp</template
                >
              </span>
            </p>
            <p v-if="formatPressure(step)" class="text-muted-foreground">
              {{ formatPressure(step) }}
            </p>
            <p v-if="step.notes" class="mt-2 text-xs text-muted-foreground">
              {{ step.notes }}
            </p>
          </li>
        </ol>
      </CardContent>
    </Card>
  </div>
</template>
