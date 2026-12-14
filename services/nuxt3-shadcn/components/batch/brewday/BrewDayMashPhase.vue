<script setup lang="ts">
/**
 * The Mashing card. Extracted from BrewDayWorkflow.vue (#66).
 *
 * Everything it shows belongs to the workflow -- the timer and its alarms,
 * the steps and the learned heat profile (`mash`), the pH prediction (`ph`)
 * -- because this card is unmounted whenever it is collapsed. It lays them
 * out and turns clicks into events.
 */
import type { UnwrapNestedRefs } from 'vue'
import { Button } from '@/components/ui/button'
import BrewDayVolumePrompt from '@/components/batch/BrewDayVolumePrompt.vue'
import BrewDayMashPh from '@/components/batch/brewday/BrewDayMashPh.vue'
import BrewDayMashSteps from '@/components/batch/brewday/BrewDayMashSteps.vue'
import BrewDaySoundOffCue from '@/components/batch/brewday/BrewDaySoundOffCue.vue'
import type { BrewDayState, BrewDayWorkflowBatch } from '@/composables/brewDay'
import type { useBrewDayMash } from '@/composables/useBrewDayMash'
import type { useBrewDayMashPh } from '@/composables/useBrewDayMashPh'

defineProps<{
  batch: BrewDayWorkflowBatch
  state: BrewDayState
  mashElapsed: string | null
  mashElapsedMin: number | null
  soundIsOff: boolean
  mash: UnwrapNestedRefs<ReturnType<typeof useBrewDayMash>>
  ph: UnwrapNestedRefs<ReturnType<typeof useBrewDayMashPh>>
}>()
const emit = defineEmits<{
  start: []
  reset: []
  'sparge-heat': [value: string]
}>()
</script>

<template>
  <!-- Mash timer (independent of the brew-pot controller) -->
  <div class="flex flex-col gap-2 rounded-lg border bg-muted/30 p-3 sm:flex-row sm:items-center sm:justify-between">
    <div class="flex items-center gap-3">
      <Button v-if="!state.mashStartedAt" size="sm" @click="emit('start')">
        <Icon name="mdi:play" class="mr-1.5 h-4 w-4" />
        Start mashing
      </Button>
      <template v-else>
        <span class="flex items-center gap-2">
          <Icon name="mdi:timer-outline" class="h-4 w-4 text-red-600" />
          <span class="font-mono text-lg font-semibold tabular-nums text-red-700 dark:text-red-400">{{ mashElapsed }}</span>
        </span>
        <button type="button" class="text-xs text-muted-foreground hover:text-foreground" @click="emit('reset')">reset</button>
        <BrewDaySoundOffCue v-if="soundIsOff" />
      </template>
    </div>
    <span class="text-sm text-muted-foreground">
      Target total: <strong>{{ mash.totalMashTime }} min</strong>
    </span>
  </div>

  <!-- Sparge water: when to switch on the separate sparge kettle -->
  <div
    class="mt-3 flex flex-wrap items-center gap-2 rounded-md bg-muted/40 px-3 py-2 text-sm"
    data-testid="sparge-heat"
  >
    <Icon name="mdi:kettle-steam-outline" class="h-4 w-4 text-orange-500" />
    <span>Sparge water needs</span>
    <input
      type="number"
      min="0"
      step="5"
      class="h-8 w-16 rounded-md border bg-background px-2 text-sm"
      :value="state.spargeHeatMinutes ?? ''"
      aria-label="Sparge water heat-up minutes"
      @input="emit('sparge-heat', ($event.target as HTMLInputElement).value)"
    />
    <span>min to heat.</span>
    <span v-if="mash.spargeHeatAtMin != null" class="text-muted-foreground">
      Alarm at <strong>{{ Math.round(mash.spargeHeatAtMin) }} min</strong> into the mash
      (mash ends ~{{ Math.round(mash.plannedMashEndMin) }} min incl. ramps).
    </span>
  </div>

  <!-- Pre-filled from what we learned about this gear on past brews -->
  <p
    v-if="mash.hasLearnedProfile"
    class="mt-3 flex items-center gap-1.5 rounded-md bg-blue-500/10 px-3 py-2 text-xs text-blue-700 dark:text-blue-400"
  >
    <Icon name="mdi:school-outline" class="h-3.5 w-3.5" />
    Planned ramps pre-filled from {{ mash.equipmentName }}'s learned heat profile
    ({{ mash.learnedSampleCount }} brew{{ mash.learnedSampleCount === 1 ? '' : 's' }}) — the
    <strong>~</strong> placeholders show the expected ramp.
  </p>

  <!-- Mash steps from the selected profile, with actual ramp/temp entry -->
  <BrewDayMashSteps
    :steps="mash.mashSteps"
    :actual-inputs="mash.mashActualInputs"
    :learned-ramps="mash.learnedRamps"
    :has-ramp-to-boil="mash.hasRampToBoil"
    :adding-ramp-to-boil="mash.addingRampToBoil"
    @actual="mash.onMashActual"
    @add-ramp-to-boil="mash.addRampToBoilStep"
  />

  <!-- Mash temperature graph: planned profile + your as-brewed overlay,
       with a live "now" marker from the mash timer -->
  <div v-if="mash.mashChartSteps.length" class="mt-3 rounded-lg border bg-card p-2">
    <BatchProfileTemperatureChart
      :steps="mash.mashChartSteps"
      :actual-steps="mash.mashActualChartSteps"
      :progress-minutes="mashElapsedMin"
      :max-temp="100"
      color="#ef4444"
      time-unit="min"
      :height="180"
    />
    <p class="px-1 pb-0.5 text-[11px] text-muted-foreground">
      Fill in the actual ramp (min) &amp; temp (°C) per step above — the dashed line is your real curve.
      We don't know how fast the gear climbs between steps; recording it teaches the real profile.
    </p>
  </div>

  <!-- Learn: fold this batch's actual ramps into the gear's heat profile -->
  <div v-if="mash.hasMashActuals && batch?.equipment_id" class="mt-2 flex flex-wrap items-center gap-3">
    <Button size="sm" variant="outline" :disabled="mash.savingLearned" @click="mash.saveLearnedRamps">
      <Icon name="mdi:content-save-cog-outline" class="mr-1.5 h-4 w-4" />
      {{ mash.savingLearned ? 'Saving…' : `Save these ramps to ${mash.equipmentName}` }}
    </Button>
    <span v-if="mash.learnedSavedAt" class="flex items-center gap-1 text-xs text-green-700 dark:text-green-400">
      <Icon name="mdi:check-circle-outline" class="h-3.5 w-3.5" />
      Learned — next batch on {{ mash.equipmentName }} will pre-fill from this.
    </span>
  </div>

  <!-- Mash pH: predict (from the defined water) → measure → correct → learn -->
  <BrewDayMashPh
    :predicted-mash-ph="ph.predictedMashPh"
    :residual-alkalinity="ph.residualAlkalinity"
    :target-water-name="ph.targetWater?.name ?? null"
    :mash-ph-input="ph.mashPhInput"
    :ph-readout="ph.phReadout"
    :corrections="state.mashCorrections"
    @ph-input="ph.onMashPhInput"
    @update:corrections="(v) => (state.mashCorrections = v)"
  />

  <!-- Water in (#457): last on the card because the sparge is the last
       thing the mash does, and the figure is strike plus sparge. -->
  <div class="mt-4 space-y-3 border-t pt-3">
    <BrewDayVolumePrompt
      :batch="batch"
      :state="state"
      volume-key="water_in_volume_l"
      hint="All the water that went into the mash: strike plus sparge. Fill it in once you have sparged."
    />
    <!-- A spill (#457, round 6): the owner's "occasional spills, when
         taking out the mash basket". Taken out of the mash loss, so it is
         not averaged into the pot's grain absorption. -->
    <BrewDayVolumePrompt
      :batch="batch"
      :state="state"
      volume-key="spilled_volume_l"
      spill-step="mash"
      label="Spilled lifting the basket"
      hint="Only if wort spilled when the mash basket came out. Leave it empty if nothing did."
    />
  </div>
</template>
