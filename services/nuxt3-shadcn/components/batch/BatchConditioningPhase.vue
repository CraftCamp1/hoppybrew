<template>
  <div class="space-y-6">
    <!-- The record ------------------------------------------------------- -->
    <Card>
      <CardHeader>
        <CardTitle>Conditioning</CardTitle>
        <CardDescription data-testid="conditioning-headline">
          {{ headline }}
        </CardDescription>
      </CardHeader>
      <CardContent class="space-y-4">
        <!--
          Days in conditioning, derived from the start date and nothing else.
          Hidden rather than shown as 0 when there is no start date: a batch
          that has never been dated has not been conditioning for no days.
        -->
        <div
          v-if="daysInConditioning !== null"
          class="rounded-lg border border-border bg-muted/30 p-4"
          data-testid="conditioning-days"
        >
          <p class="text-xs text-muted-foreground">In conditioning</p>
          <p class="text-3xl font-bold">
            {{ daysInConditioning }}
            <span class="text-base font-normal">{{
              daysInConditioning === 1 ? 'day' : 'days'
            }}</span>
          </p>
        </div>

        <dl class="divide-y divide-border" data-testid="conditioning-record">
          <div
            v-for="row in rows"
            :key="row.label"
            class="flex items-baseline justify-between gap-4 py-2"
          >
            <dt class="text-sm text-muted-foreground">{{ row.label }}</dt>
            <dd v-if="row.value" class="text-sm font-semibold text-right">
              {{ row.value }}
            </dd>
            <!-- Never 0, and never a bare dash that reads like a value. -->
            <dd v-else class="text-sm italic text-muted-foreground text-right">
              not recorded
            </dd>
          </div>
        </dl>

        <!-- Notes get their own block: a paragraph does not fit a value row. -->
        <div class="space-y-1">
          <p class="text-sm text-muted-foreground">Notes</p>
          <p
            v-if="batch?.conditioning_notes"
            class="whitespace-pre-line text-sm"
            data-testid="conditioning-notes-text"
          >
            {{ batch.conditioning_notes }}
          </p>
          <p v-else class="text-sm italic text-muted-foreground">not recorded</p>
        </div>

        <Button
          variant="outline"
          class="h-11 w-full sm:w-auto"
          data-testid="open-conditioning-sheet"
          @click="showConditioningSheet = true"
        >
          <Icon name="mdi:pencil" class="mr-2 h-4 w-4" />
          Edit conditioning
        </Button>
      </CardContent>
    </Card>

    <!-- Carbonating in the keg: regulator pressure and keg temperature ---- -->
    <BatchCarbonationGuide v-if="showCarbonationGuide" :batch="batch" />

    <!-- The dated actions this phase already had ------------------------- -->
    <!--
      Cold crash and dry hop are read from `batch_tasks`, the table that
      already drives the calendar and the schedule editor, rather than given
      columns of their own (design note 2.1). So this card shows them; it does
      not own them, and editing them stays where it was, on the schedule.
    -->
    <Card v-if="conditioningTasks.length">
      <CardHeader>
        <CardTitle>Cold crash and dry hop</CardTitle>
        <CardDescription>
          From this batch's schedule. Edit them on the schedule card, where
          they live.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <ul class="divide-y divide-border" data-testid="conditioning-tasks">
          <li
            v-for="task in conditioningTasks"
            :key="task.id"
            class="flex items-center justify-between gap-4 py-2"
          >
            <span class="flex items-center gap-2 text-sm">
              <Icon
                :name="task.completed_at ? 'mdi:check-circle' : milestoneIcon(task.milestone_type)"
                class="h-4 w-4"
                :class="task.completed_at ? 'text-green-600' : 'text-muted-foreground'"
              />
              {{ task.title }}
            </span>
            <span
              v-if="task.scheduled_date"
              class="text-sm font-semibold"
              :class="task.completed_at ? 'text-green-600' : ''"
            >
              {{ fmtDate(task.scheduled_date) }}
            </span>
            <span v-else class="text-sm italic text-muted-foreground">
              not scheduled
            </span>
          </li>
        </ul>
      </CardContent>
    </Card>

    <!-- Packaging -------------------------------------------------------- -->
    <Card>
      <CardHeader>
        <CardTitle>Packaging</CardTitle>
      </CardHeader>
      <CardContent class="space-y-3">
        <p class="text-sm text-muted-foreground">
          When you keg or bottle it, record what you did and HoppyBrew moves
          the batch into packaging.
        </p>
        <Button
          class="h-11 w-full sm:w-auto"
          :disabled="!canPackage"
          data-testid="open-packaging-sheet"
          @click="showPackagingSheet = true"
        >
          <Icon name="mdi:bottle-wine" class="mr-2 h-4 w-4" />
          Package Beer
        </Button>
        <!--
          Viewing a phase is not being in it: the phase icons let any batch be
          looked at from any phase, so this button is reachable on an archived
          batch too. The endpoint refuses that (a packaging record may only be
          written from conditioning, #399) and saying so here beats opening a
          form that cannot be saved.
        -->
        <p v-if="!canPackage" class="text-xs text-muted-foreground">
          This batch is {{ batch?.status }}, so there is nothing to package
          from here. Move it back to conditioning first to record a packaging
          run.
        </p>
      </CardContent>
    </Card>

    <!-- The trend for the whole batch, with where conditioning began, and
         the keg readings (temperature, regulator pressure) under it. -->
    <FermentationTracker
      :batch-id="batch.id"
      phase="conditioning"
      :conditioning-start="batch.conditioning_start_date ?? null"
      :packaged-on="batch.packaging_date ?? null"
      :as-brewed="batch.as_brewed ?? null"
    />

    <BatchConditioningSheet
      v-model:open="showConditioningSheet"
      :batch="batch"
      :tasks="tasks"
      @saved="$emit('conditioning-saved')"
    />

    <BatchPackagingSheet
      v-model:open="showPackagingSheet"
      :batch="batch"
      @packaged="$emit('packaged')"
    />
  </div>
</template>

<script setup lang="ts">
/**
 * The conditioning phase card (T7c, design note sections 2.1 and 4.3).
 *
 * This was a sentence and two buttons, and the phase recorded nothing at all:
 * the only durable trace a conditioning batch left was the workflow-history
 * row that put it there. It now shows the four things `0066` lets the phase
 * remember, the cold-crash and dry-hop milestones it already had in
 * `batch_tasks`, and how long the beer has been in the phase.
 *
 * What it deliberately does not do:
 *
 *  - **Invent a date.** Every empty field reads "not recorded", and the
 *    "days in conditioning" panel is absent rather than 0 when there is no
 *    start date. Every live batch is in exactly that state when this ships --
 *    `0066` adds the columns and backfills nothing.
 *  - **Own the tasks.** Cold crash and dry hop are `batch_tasks` rows,
 *    because that is the table the calendar and the schedule editor already
 *    read; this card displays them and the schedule card still edits them.
 *  - **Move the batch.** "Package Beer" opens the T7b2 sheet, and the batch
 *    reaches `packaging` only as the result of a successful
 *    `POST /batches/{id}/package`.
 *
 * Below the record: the carbonation guide (regulator pressure and keg
 * temperature, `BatchCarbonationGuide`) while the beer may still be
 * force-carbonated, and the trend for the whole batch with where
 * conditioning began (`FermentationTracker` with `phase="conditioning"`),
 * where keg readings are added by hand.
 */
import { formatDate } from '@/lib/dates'
import { computed, ref } from 'vue'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Icon } from '#components'
import BatchConditioningSheet from '@/components/batch/BatchConditioningSheet.vue'
import BatchPackagingSheet from '@/components/batch/BatchPackagingSheet.vue'
import BatchCarbonationGuide from '@/components/batch/BatchCarbonationGuide.vue'
import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import { showsCarbonationGuide } from '@/lib/carbonationGuide'
import type { Batch, BatchTask } from '@/composables/useBatches'

const props = withDefaults(
  defineProps<{
    batch: Batch
    /** The batch's tasks, as the page already loads them. */
    tasks?: BatchTask[]
  }>(),
  { tasks: () => [] }
)

defineEmits<{
  /** A packaging run was saved; the parent refetches the batch. */
  packaged: []
  /** The conditioning record was saved; the parent refetches batch and tasks. */
  'conditioning-saved': []
  'update-batch': [data: Partial<Batch>]
}>()

const showConditioningSheet = ref(false)
const showPackagingSheet = ref(false)

const canPackage = computed(() => props.batch?.status === 'conditioning')

const showCarbonationGuide = computed(() => showsCarbonationGuide(props.batch))

/** The two milestone types this phase is about, in the order they happen. */
const CONDITIONING_MILESTONES = ['dry_hop', 'cold_crash']

const MILESTONE_ICONS: Record<string, string> = {
  dry_hop: 'mdi:leaf',
  cold_crash: 'mdi:snowflake',
}

/**
 * Never hand `<Icon>` an undefined name (#374).
 *
 * `milestone_type` is a free-text column, so a task carrying anything outside
 * CONDITIONING_MILESTONES used to index this map to `undefined` and pass that
 * into a `required: true` String prop. Fall back to a real glyph instead.
 */
const milestoneIcon = (type: string | null | undefined): string =>
  MILESTONE_ICONS[type ?? ''] ?? 'mdi:circle-small'

const conditioningTasks = computed(() =>
  (props.tasks ?? [])
    .filter(
      (t) =>
        t.is_milestone &&
        CONDITIONING_MILESTONES.includes(t.milestone_type ?? '')
    )
    .sort(
      (a, b) =>
        CONDITIONING_MILESTONES.indexOf(a.milestone_type ?? '') -
        CONDITIONING_MILESTONES.indexOf(b.milestone_type ?? '')
    )
)

/** A date column as a brewer reads it, or null when the column is empty. */
function fmtDate(value: unknown): string | null {
  if (!value) return null
  return formatDate(String(value).slice(0, 10), { empty: '' }) || null
}

/**
 * Whole days from the recorded start date to today, or null.
 *
 * Null -- so the panel disappears -- when there is no start date, and also for
 * a start date in the future, which is a correction in progress rather than a
 * beer that has been conditioning for minus three days. Day 1 is the day it
 * went in, which is how a brewer counts.
 */
const daysInConditioning = computed<number | null>(() => {
  const recorded = props.batch?.conditioning_start_date
  if (!recorded) return null
  const start = new Date(`${String(recorded).slice(0, 10)}T00:00:00`)
  if (Number.isNaN(start.getTime())) return null
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const days = Math.round((today.getTime() - start.getTime()) / 86400000) + 1
  return days >= 1 ? days : null
})

const rows = computed(() => {
  const b: Partial<Batch> = props.batch ?? {}
  return [
    { label: 'Started', value: fmtDate(b.conditioning_start_date) },
    {
      label: 'Temperature',
      value:
        b.conditioning_temp_c == null
          ? null
          : `${Number(b.conditioning_temp_c)} C`,
    },
    {
      label: 'Planned packaging',
      value: fmtDate(b.planned_packaging_date),
    },
  ]
})

/**
 * The card's one-line description.
 *
 * It says what is actually known, rather than asserting "cold conditioning
 * and clarification" over a record that may be entirely empty.
 */
const headline = computed(() => {
  if (props.batch?.status !== 'conditioning') {
    return 'The conditioning record for this batch.'
  }
  const planned = fmtDate(props.batch?.planned_packaging_date)
  if (planned) return `Conditioning. You plan to package it on ${planned}.`
  return 'Conditioning. Record how it is kept and when you plan to package it.'
})
</script>
