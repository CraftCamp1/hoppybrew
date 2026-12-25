<script setup lang="ts">
/**
 * One line above the chart with what the plan and status cards used to take
 * half a screen for (owner, 7 Dec 2026: "the chart is the most important
 * part"): the current step and day, the target, the latest gravity and
 * temperature per fermenter in that fermenter's chart colour, and the next
 * step. It wraps on a phone; the chart stays the thing on the page.
 *
 * The current step's notes ("what this step is for", in the brewer's words)
 * open in a popover under the step name while it is hovered, or after a tap
 * (a phone has no hover). A popover, not a line in the strip: the line pushed
 * the chart down whenever it appeared (owner, 7 Dec 2026: "a text line
 * appears in the previous card, shifting everything down"). The notes of the
 * step under the pointer on the chart are in the chart's tooltip.
 *
 * After the fermenters, the beer as brewed (owner, 9 Dec 2026: "the KPI and
 * trend are the main attractions"): the measured OG and where it is heading
 * -- FG, ABV, bitterness, colour -- re-worked from what was measured on brew
 * day (`batch.as_brewed`). An expected figure is marked ≈; hovering any of
 * them says what it is and what the recipe planned.
 */
import { computed, ref } from 'vue'
import { Icon } from '#components'
import type { FermentationPlan, PlanStep, SourceLatest } from '@/composables/useFermentationSeries'
import { asBrewedKpis, type AsBrewed } from '@/composables/asBrewed'
import { combinedAttenuation } from '@/composables/fermentationSeries/sources'
import {
  currentStep,
  formatStepPressure,
  formatTemp,
  formatWhen,
  nextStep,
  relativeTo,
  stepDays,
  targetTemperatureText,
} from '@/composables/fermentationPlanFormat'
import { usePressureUnit } from '@/composables/usePressureUnit'

const props = defineProps<{
  plan: FermentationPlan | null
  /** Latest values per fermenter (chart-data, so flat and hidden readings are out). */
  sources: SourceLatest[]
  /** Source key -> the chart's colour for it. */
  colors: Record<string, string>
  /** The batch's as-brewed figures (`batch.as_brewed`); optional. */
  asBrewed?: AsBrewed | null
}>()

const emit = defineEmits<{
  /** "Plan" in the strip: switch to the Plan view. */
  'open-plan': []
}>()

const current = computed(() => currentStep(props.plan))
const kpis = computed(() => asBrewedKpis(props.asBrewed))
// Apparent attenuation so far: small per fermenter, then the batch's (the
// mean across fermenters) once there is more than one to combine.
const attenuationSources = computed(() => props.sources.filter((s) => s.attenuation != null))
const batchAttenuation = computed(() =>
  attenuationSources.value.length > 1 ? combinedAttenuation(props.sources) : null
)
const upcoming = computed(() => nextStep(props.plan))
const hasPlan = computed(() => !!props.plan && props.plan.status !== 'no_profile')

// psi and bar, the preferred unit first (`lib/pressure`).
const pressureFirst = usePressureUnit()
const targetPressure = computed(() =>
  current.value ? formatStepPressure(current.value, pressureFirst.value) : null
)

// The current step's notes, while its name is hovered or after a tap.
const pinned = ref(false)
const hovering = ref(false)
const notesStep = computed<PlanStep | null>(() =>
  pinned.value || hovering.value ? current.value : null
)

const fixed = (value: number | null | undefined, digits: number) =>
  value == null ? '—' : value.toFixed(digits)
</script>

<template>
  <div data-testid="status-strip">
    <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
      <!-- Where the plan is -->
      <template v-if="hasPlan && plan">
        <span v-if="plan.status === 'in_progress' && current" class="relative inline-flex">
          <button
            type="button"
            class="inline-flex items-center gap-1 rounded-md bg-primary/10 px-2 py-0.5 font-medium"
            data-testid="strip-step"
            :aria-expanded="pinned"
            aria-describedby="strip-notes"
            @click="pinned = !pinned"
            @mouseenter="hovering = true"
            @mouseleave="hovering = false"
          >
            <Icon name="mdi:flask-outline" class="h-4 w-4" />
            {{ current.name }}
            <span class="font-normal text-muted-foreground" data-testid="strip-day">
              · day {{ plan.day_of_step }} of {{ stepDays(current) }}
            </span>
            <Icon v-if="current.notes" name="mdi:information-outline" class="h-3.5 w-3.5 text-muted-foreground" />
          </button>
          <!-- Out of the flow (absolute), over whatever is below: opening it
               moves nothing. Pointer events off, so it never steals the hover
               from the chart under it. -->
          <span
            v-if="notesStep"
            id="strip-notes"
            role="tooltip"
            class="pointer-events-none absolute left-0 top-full z-30 mt-1 w-max max-w-[min(24rem,80vw)] rounded-md border bg-popover px-2 py-1 text-xs text-popover-foreground shadow-md"
            data-testid="strip-notes"
          >
            <span class="font-medium">{{ notesStep.name }}:</span>
            {{ notesStep.notes || 'No notes for this step.' }}
          </span>
        </span>
        <span v-else-if="plan.status === 'complete'" data-testid="strip-step">
          Plan finished {{ formatWhen(plan.ends_at) }}
        </span>
        <span v-else data-testid="strip-step">
          <template v-if="plan.started_at">Starts {{ formatWhen(plan.started_at) }}</template>
          <button v-else type="button" class="underline" @click="emit('open-plan')">
            Not started: set the pitch time
          </button>
        </span>

        <span v-if="plan.status === 'in_progress' && current" data-testid="strip-target">
          <span class="text-muted-foreground">Target</span>
          {{ targetTemperatureText(plan) }}<template v-if="targetPressure"> · {{ targetPressure }}</template>
        </span>
      </template>
      <button
        v-else
        type="button"
        class="text-muted-foreground underline pointer-coarse:min-h-10"
        data-testid="strip-step"
        @click="emit('open-plan')"
      >
        No fermentation plan
      </button>

      <!-- Latest per fermenter, in its line colour. Wraps inside itself only
           when a long fermenter name leaves no room on a phone. -->
      <span
        v-for="s in sources"
        :key="s.key"
        class="inline-flex flex-wrap items-center gap-x-1"
        :data-testid="`strip-source-${s.key}`"
      >
        <span
          class="inline-block h-2.5 w-2.5 rounded-full"
          :style="{ backgroundColor: colors[s.key] ?? 'hsl(var(--neutral))' }"
          aria-hidden="true"
        ></span>
        <span class="text-muted-foreground">{{ s.name }}</span>
        <span class="font-medium tabular-nums">{{ fixed(s.gravity, 3) }}</span>
        <span class="tabular-nums">{{ fixed(s.temperature, 1) }} °C</span>
        <!-- "Att." in words, not only in the title: a phone shows no
             tooltip (#719). -->
        <span
          v-if="s.attenuation != null"
          class="whitespace-nowrap text-xs tabular-nums text-muted-foreground"
          title="Apparent attenuation so far, from the OG"
          :data-testid="`strip-attenuation-${s.key}`"
        >Att. {{ fixed(s.attenuation, 0) }}%</span>
      </span>

      <!-- The batch's attenuation so far (the fermenters together), then the
           beer as brewed: where it started, where it is heading. One group
           that wraps figure by figure, so the batch figure flows on with the
           as-brewed ones instead of taking a line of its own on a phone
           (#719). -->
      <span
        v-if="batchAttenuation != null || kpis.length"
        class="inline-flex flex-wrap items-center gap-x-3 gap-y-1"
        data-testid="strip-as-brewed"
      >
        <span
          v-if="batchAttenuation != null"
          class="whitespace-nowrap tabular-nums"
          title="Apparent attenuation so far: the mean of the fermenters' latest readings"
          data-testid="strip-attenuation-batch"
        >
          <span class="text-muted-foreground">Batch att.</span>{{ ' ' }}<span class="font-medium">{{ fixed(batchAttenuation, 0) }}%</span>
        </span>
        <span
          v-for="k in kpis"
          :key="k.key"
          class="tabular-nums"
          :title="k.title"
          :data-testid="`strip-kpi-${k.key}`"
          :data-status="k.status"
        >
          <template v-if="k.label"><span class="text-muted-foreground">{{ k.label }}</span>{{ ' ' }}</template>
          <span v-if="k.status === 'expected'" class="text-muted-foreground">≈</span>
          <span class="font-medium">{{ k.value }}</span>
        </span>
      </span>
      <!-- What comes next -->
      <span
        v-if="hasPlan && upcoming && plan && plan.status !== 'complete'"
        class="text-muted-foreground"
        data-testid="strip-next"
      >
        Next: <span class="text-foreground">{{ upcoming.name }}</span
        ><template v-if="upcoming.temperature_c != null"> at {{ formatTemp(upcoming.temperature_c) }}</template
        ><template v-if="plan.next_starts_at">
          · {{ formatWhen(plan.next_starts_at) }} ({{ relativeTo(plan.next_starts_at, plan.now) }})</template
        >
      </span>
    </div>
  </div>
</template>
