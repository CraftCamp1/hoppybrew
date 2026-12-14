<script setup lang="ts">
/**
 * The Chilling card: the wort temperature against the pitching target, the
 * transfer and pitch ticks, and the fermenter volume (#457). Extracted from
 * BrewDayWorkflow.vue (#66); the typed temperature and the ticks live in the
 * workflow, so collapsing the card loses nothing.
 */
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import BrewDayVolumePrompt from '@/components/batch/BrewDayVolumePrompt.vue'
import { CHILL_TARGET_C, type BrewDayState, type BrewDayWorkflowBatch } from '@/composables/brewDay'

defineProps<{
  batch: BrewDayWorkflowBatch
  state: BrewDayState
  chillTempInput: string
  chillReady: boolean
  yeastNames: string
}>()
const emit = defineEmits<{ 'chill-temp': [value: string] }>()
</script>

<template>
  <p class="mb-3 text-sm text-muted-foreground">
    Chill rapidly to coagulate proteins (cold break). At
    <strong>{{ CHILL_TARGET_C }}°C</strong> transfer to the fermenter and pitch yeast.
  </p>
  <div class="flex flex-wrap items-end gap-3">
    <div class="space-y-1">
      <Label class="text-xs text-muted-foreground">Current wort temp (°C)</Label>
      <Input
        :model-value="chillTempInput"
        type="number"
        inputmode="decimal"
        step="1"
        placeholder="e.g. 24"
        class="h-9 w-28"
        @update:model-value="(v) => emit('chill-temp', String(v))"
      />
    </div>
    <p
      v-if="state.chillTemp != null"
      class="pb-2 text-sm font-medium"
      :class="chillReady ? 'text-green-600 dark:text-green-400' : 'text-amber-600 dark:text-amber-400'"
    >
      {{ chillReady ? '✓ At pitching temp — transfer & pitch' : `Keep chilling (target ≤ ${CHILL_TARGET_C}°C)` }}
    </p>
  </div>

  <div class="mt-3 space-y-2.5">
    <label class="flex cursor-pointer items-center gap-3 rounded-md p-1.5 hover:bg-muted/50">
      <Checkbox :checked="state.chillTransferred" @update:checked="(v) => (state.chillTransferred = !!v)" />
      <span class="text-sm font-medium" :class="state.chillTransferred ? 'text-muted-foreground line-through' : ''">Transferred to the fermenter</span>
    </label>
    <!-- Into the fermenter (#457), right under the transfer it measures. -->
    <BrewDayVolumePrompt
      :batch="batch"
      :state="state"
      volume-key="fermenter_volume_l"
      hint="What actually went into the fermenter, read off its scale once the transfer is done."
    />
    <!-- Round 6 (#457): what stayed in the kettle splits trub from the
         chiller and hoses; the OG gives the brewhouse efficiency today
         rather than at packaging. -->
    <BrewDayVolumePrompt
      :batch="batch"
      :state="state"
      volume-key="kettle_left_volume_l"
      hint="Trub and hops left in the kettle after the transfer. It splits the kettle loss from the chiller and hoses."
    />
    <BrewDayVolumePrompt
      :batch="batch"
      :state="state"
      volume-key="measured_og"
      hint="From the fermenter once it is full, as a specific gravity (1.052)."
    />
    <label class="flex cursor-pointer items-center gap-3 rounded-md p-1.5 hover:bg-muted/50">
      <Checkbox :checked="state.chillPitched" @update:checked="(v) => (state.chillPitched = !!v)" />
      <span class="text-sm font-medium" :class="state.chillPitched ? 'text-muted-foreground line-through' : ''">
        Pitched yeast<span v-if="yeastNames" class="text-xs text-muted-foreground"> · {{ yeastNames }}</span>
      </span>
    </label>
  </div>
</template>
