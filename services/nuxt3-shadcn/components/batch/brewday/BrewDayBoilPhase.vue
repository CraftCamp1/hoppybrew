<script setup lang="ts">
/**
 * The Boil card: the boil timer, the pre- and post-boil volumes (#457), the
 * timeline and the additions checklist, then the whirlpool. Extracted from
 * BrewDayWorkflow.vue (#66).
 *
 * The timer, its alarms and the additions belong to the workflow (`boil`),
 * because this card is unmounted whenever it is collapsed; the ticks are
 * written straight into the workflow's `state`.
 */
import type { UnwrapNestedRefs } from 'vue'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import BrewDayVolumePrompt from '@/components/batch/BrewDayVolumePrompt.vue'
import BrewDayBoilTimeline from '@/components/batch/brewday/BrewDayBoilTimeline.vue'
import BrewDaySoundOffCue from '@/components/batch/brewday/BrewDaySoundOffCue.vue'
import BrewDayWhirlpool from '@/components/batch/brewday/BrewDayWhirlpool.vue'
import type { BrewDayState, BrewDayWorkflowBatch } from '@/composables/brewDay'
import type { useBrewDayBoil } from '@/composables/useBrewDayBoil'

const props = defineProps<{
  batch: BrewDayWorkflowBatch
  state: BrewDayState
  boilElapsed: string | null
  soundIsOff: boolean
  whirlpoolElapsed: string | null
  whirlpoolDone: boolean
  boil: UnwrapNestedRefs<ReturnType<typeof useBrewDayBoil>>
}>()
const emit = defineEmits<{
  start: []
  reset: []
  'start-whirlpool': []
  'reset-whirlpool': []
}>()

/** An addition whose add-point has passed and that is not ticked yet. */
const addNow = (add: { key: string; time: number }) =>
  props.state.boilStartedAt && props.boil.additionDue(add.time) && !props.state.boilAdditionsDone[add.key]
</script>

<template>
  <div class="flex flex-col gap-2 rounded-lg border bg-muted/30 p-3 sm:flex-row sm:items-center sm:justify-between">
    <div class="flex items-center gap-3">
      <Button v-if="!state.boilStartedAt" size="sm" @click="emit('start')">
        <Icon name="mdi:play" class="mr-1.5 h-4 w-4" />
        Start boil (at 100°C)
      </Button>
      <template v-else>
        <span class="flex items-center gap-2">
          <Icon name="mdi:fire" class="h-4 w-4 text-stage-brewing" />
          <span class="font-mono text-lg font-semibold tabular-nums text-stage-brewing">{{ boilElapsed }}</span>
        </span>
        <button type="button" class="text-xs text-muted-foreground hover:text-foreground" @click="emit('reset')">reset</button>
        <!-- Same cue as the mash timer; see #324. -->
        <BrewDaySoundOffCue v-if="soundIsOff" />
      </template>
    </div>
    <span class="text-sm text-muted-foreground">Boil length: <strong>{{ boil.boilTime }} min</strong></span>
  </div>

  <!-- Pre-boil volume (#457), measured as the boil starts. -->
  <BrewDayVolumePrompt
    class="mt-3"
    :batch="batch"
    :state="state"
    volume-key="pre_boil_volume_l"
    hint="In the kettle as the boil starts, after the mash basket is out."
  />
  <!-- Pre-boil gravity (#457, round 6): the mash efficiency measured in the
       kettle, from the same sample time as the volume above. -->
  <BrewDayVolumePrompt
    class="mt-3"
    :batch="batch"
    :state="state"
    volume-key="pre_boil_gravity"
    hint="A cooled sample from the kettle before the boil, as a specific gravity (1.046)."
  />

  <!-- Boil timeline graph: additions along 0..boilTime, with a live "now" marker -->
  <BrewDayBoilTimeline
    v-if="boil.boilAdditions.length"
    :groups="boil.boilAdditionGroups"
    :boil-time="boil.boilTime"
    :progress-pct="boil.boilProgressPct"
    :done="state.boilAdditionsDone"
  />

  <p class="mb-2 mt-3 text-xs font-medium uppercase tracking-wide text-muted-foreground">
    Additions — add at the marked time remaining
  </p>
  <div class="space-y-1.5">
    <label
      v-for="add in boil.boilAdditions"
      :key="add.key"
      class="flex cursor-pointer items-center justify-between gap-2 rounded-md px-3 py-2"
      :class="[
        addNow(add)
          ? 'bg-stage-brewing/15 ring-1 ring-stage-brewing/40'
          : 'bg-muted/40',
      ]"
    >
      <span class="flex items-center gap-2.5">
        <Checkbox
          :checked="!!state.boilAdditionsDone[add.key]"
          @update:checked="(v) => (state.boilAdditionsDone[add.key] = !!v)"
        />
        <span
          class="text-sm font-medium"
          :class="state.boilAdditionsDone[add.key] ? 'text-muted-foreground line-through' : ''"
        >{{ add.name }}</span>
        <span
          v-if="addNow(add)"
          class="rounded bg-stage-brewing px-1.5 py-0.5 text-[10px] font-semibold text-stage-brewing-foreground"
        >ADD NOW</span>
      </span>
      <span class="flex items-center gap-4 text-sm">
        <span class="text-muted-foreground tabular-nums">@ {{ add.time }} min</span>
        <span class="font-medium tabular-nums">{{ add.amount }}</span>
      </span>
    </label>
    <p v-if="!boil.boilAdditions.length" class="text-sm text-muted-foreground">
      No boil additions for this recipe.
    </p>
  </div>

  <!-- Post-boil volume (#457), at flame-out: after the last addition and
       before the whirlpool, which is where the boil ends. -->
  <BrewDayVolumePrompt
    class="mt-4"
    :batch="batch"
    :state="state"
    volume-key="post_boil_volume_l"
    hint="In the kettle at flame-out, before the whirlpool or chilling."
  />

  <!-- Whirlpool / hopstand: flame out, drop to target temp, add aroma hops, recirculate -->
  <BrewDayWhirlpool
    :state="state"
    :target-input="boil.whirlpoolTargetInput"
    :actual-input="boil.whirlpoolActualInput"
    :minutes-input="boil.whirlpoolMinInput"
    :elapsed="whirlpoolElapsed"
    :done="whirlpoolDone"
    :hops="boil.whirlpoolHops"
    @field="boil.onWhirlpoolField"
    @start="emit('start-whirlpool')"
    @reset="emit('reset-whirlpool')"
  />
</template>
