<template>
  <div
    class="rounded-lg border bg-muted/30 p-3"
    :data-testid="`brewday-volume-${volumeKey}`"
  >
    <div class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
      <Label :for="inputId" class="text-sm font-medium">
        <Icon
          :name="isGravity ? 'mdi:test-tube' : 'mdi:cup-water'"
          class="mr-1 inline h-4 w-4 text-water"
        />
        {{ label ?? field.label }}
        <span class="text-xs font-normal text-muted-foreground">(optional)</span>
      </Label>
      <span
        class="text-xs"
        :class="recorded ? 'font-medium text-foreground' : 'text-muted-foreground'"
        :data-testid="`brewday-volume-recorded-${volumeKey}`"
      >
        {{ recorded ? `Recorded: ${recorded}` : 'not recorded' }}<template
          v-if="recordedAt"
        > · {{ recordedAt }}</template>
      </span>
    </div>
    <p class="mt-1 text-xs text-muted-foreground">{{ hint ?? field.hint }}</p>

    <!--
      The box and its button on one row, both 44 px high: this is typed on a
      phone held over the kettle, often with wet hands. The box takes the
      width the button leaves, so it is never squeezed below a thumb's width
      on a 390 px screen.
    -->
    <div class="mt-2 flex items-center gap-2">
      <div class="relative min-w-0 flex-1 sm:max-w-[12rem]">
        <!--
          `type="text"` with a decimal keypad, as in the volumes sheet: a
          number input drops "23,5" on a browser whose locale writes a point.
          `text-base` keeps iOS from zooming the page in on focus.
        -->
        <Input
          :id="inputId"
          v-model="raw"
          type="text"
          inputmode="decimal"
          enterkeyhint="done"
          autocomplete="off"
          class="h-11 text-base"
          :class="isGravity ? '' : 'pr-8'"
          :placeholder="isGravity ? 'e.g. 1.046' : 'not measured'"
          :aria-invalid="Boolean(error)"
          :data-testid="`brewday-volume-input-${volumeKey}`"
          @keydown.enter.prevent="save"
        />
        <span
          v-if="!isGravity"
          class="pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm text-muted-foreground"
        >L</span>
      </div>
      <Button
        type="button"
        variant="outline"
        class="h-11 shrink-0 px-4"
        :disabled="!changed || saving"
        :data-testid="`brewday-volume-save-${volumeKey}`"
        @click="save"
      >
        {{ saving ? 'Saving...' : 'Save' }}
      </Button>
    </div>
    <p
      v-if="error"
      class="mt-1 text-xs text-destructive"
      role="alert"
      :data-testid="`brewday-volume-error-${volumeKey}`"
    >
      {{ error }}
    </p>
  </div>
</template>

<script setup lang="ts">
/**
 * One brew-day volume, asked for at the step where it is measured (#457).
 *
 * The guided brew day asks for each of the four volumes on the card where
 * the brewer has the jug or the sight glass in front of them: the water in on
 * Mashing, pre-boil and post-boil on Boil, the fermenter on Chilling. It is
 * the same column the "Where the wort went" sheet on the batch page edits,
 * saved through the same `updateBrewVolumes`, so the two cannot disagree.
 *
 * Only this one volume is sent. The sheet sends all four because it shows all
 * four; a prompt that sent the other three as well would write back whatever
 * this component last saw of them, and could undo a value saved from the
 * sheet in the meantime.
 *
 * Nothing here is required. A brewer who skips the box leaves the column
 * null, and an emptied box saved on purpose clears it back to null: either
 * way the batch page reads "not recorded", never 0.
 *
 * Saving is a button press (or Enter), not a save as you type. A volume is
 * typed a digit at a time, and a debounced save would store "5" on the way to
 * "57".
 *
 * Round 6 (#457): the same box asks for the measurements inside the steps --
 * what was left in the kettle, a spill (sent with its step), and the two
 * gravities (read as a specific gravity, never as points). Given the brew
 * day's `state`, a save also notes the time of day in
 * `state.volumesRecordedAt`, which the brew day's own debounced save stores
 * and the batch page shows ("at 11:05"); clearing the box clears the time.
 */
import { computed, ref, watch } from 'vue'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
// Imported rather than auto-imported, like the volumes sheet, so the
// component mounts in vitest.
import { useBatches } from '@/composables/useBatches'
import {
  SPILL_STEPS,
  brewDayField,
  formatClock,
  formatGravity,
  formatLitres,
  parseFieldInput,
  toVolumeInput,
  type BatchVolumes,
  type BrewDayFieldKey,
  type BrewDayPayload,
  type SpillStep,
} from '@/composables/brewVolumes'
import type { BrewDayState } from '@/composables/brewDay'
import { tx } from '@/lib/translate'

/** The fields a prompt can read off the batch. */
type PromptBatch = BatchVolumes &
  Partial<Record<BrewDayFieldKey, number | null>> & {
    id?: number | string | null
    spilled_step?: SpillStep | null
  }

const props = defineProps<{
  batch: PromptBatch
  volumeKey: BrewDayFieldKey
  /** What to measure at this step; the sheet's hint when not given. */
  hint?: string
  /** The box's label, when the step words it better than the sheet. */
  label?: string
  /** The spill prompt only: the step a spill saved here happened at. */
  spillStep?: SpillStep
  /** The brew day's state, to note when the value was saved. */
  state?: BrewDayState
}>()

const { updateBrewVolumes } = useBatches()

const field = computed(() => brewDayField(props.volumeKey))
const isGravity = computed(() => field.value.unit === 'SG')
const inputId = computed(() => `brewday-vol-${props.volumeKey}`)

// What the server holds. Kept here as well as read from the batch: the batch
// page swaps in the saved batch after a save, but this must not depend on the
// parent doing so to show what was just recorded.
const stored = ref<number | null>(props.batch?.[props.volumeKey] ?? null)
const raw = ref(toVolumeInput(stored.value))
const saving = ref(false)
const error = ref<string | null>(null)

const recorded = computed(() => {
  const shown = isGravity.value ? formatGravity(stored.value) : formatLitres(stored.value)
  // A spill recorded at another step (from the batch page's sheet) says so.
  const step = props.batch?.spilled_step
  if (shown && props.volumeKey === 'spilled_volume_l' && step && step !== props.spillStep) {
    const name = SPILL_STEPS.find((s) => s.value === step)?.label
    return name ? `${shown} (${name.toLowerCase()})` : shown
  }
  return shown
})
const recordedAt = computed(() => {
  const stamp = props.state?.volumesRecordedAt?.[props.volumeKey]
  const clock = stored.value != null ? formatClock(stamp) : null
  return clock ? tx('at {0}', [clock]) : null
})

// A value saved somewhere else (the sheet on the same page) shows up here.
// The box only follows it while the brewer has not started typing over it,
// so a refetch never throws away a number half entered.
watch(
  () => props.batch?.[props.volumeKey],
  (next) => {
    const value = next ?? null
    if (value === stored.value) return
    const untouched = raw.value === toVolumeInput(stored.value)
    stored.value = value
    if (untouched) raw.value = toVolumeInput(value)
  }
)

/** True when Save would change what is stored. */
const changed = computed(() => {
  const parsed = parseFieldInput(props.volumeKey, raw.value)
  if (parsed.state === 'invalid') return true
  const next = parsed.state === 'valid' ? parsed.value : null
  return next !== stored.value
})

async function save() {
  if (saving.value || !changed.value) return
  const parsed = parseFieldInput(props.volumeKey, raw.value)
  if (parsed.state === 'invalid') {
    error.value = parsed.reason
    return
  }
  error.value = null
  const value = parsed.state === 'valid' ? parsed.value : null

  const body: BrewDayPayload = { [props.volumeKey]: value }
  if (props.volumeKey === 'spilled_volume_l') {
    body.spilled_step = value === null ? null : (props.spillStep ?? 'mash')
  }

  saving.value = true
  const { data, error: failed } = await updateBrewVolumes(String(props.batch?.id), body)
  saving.value = false

  if (failed.value) {
    error.value = failed.value
    return
  }
  if (!data.value) return
  stored.value = (data.value as PromptBatch)[props.volumeKey] ?? null
  raw.value = toVolumeInput(stored.value)
  if (props.state) {
    if (stored.value === null) delete props.state.volumesRecordedAt[props.volumeKey]
    else props.state.volumesRecordedAt[props.volumeKey] = new Date().toISOString()
  }
}
</script>
