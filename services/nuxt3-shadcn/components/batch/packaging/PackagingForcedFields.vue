<script setup lang="ts">
/**
 * The forced-carbonation branch of the packaging sheet: keg pressure and
 * temperature. Extracted from BatchPackagingSheet.vue (#66). Shown only while
 * "Forced CO2" is chosen; the values live in the sheet.
 */
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { computed } from 'vue'
import { Button } from '@/components/ui/button'
import PressureInput from '@/components/PressureInput.vue'
import type { PackagingRaw } from '@/composables/packagingSheet'
import { useCarbonationPressure } from '@/composables/useCarbonationPressure'
import { usePressureUnit } from '@/composables/usePressureUnit'
import { formatPressure } from '@/lib/pressure'
import { formatVolumes } from '@/lib/carbonationGuide'

const props = defineProps<{
  raw: PackagingRaw
}>()

/*
 * "Suggested: 10.9 psi (0.75 bar) -- Use": the equilibrium pressure for the
 * target volumes at the keg temperature typed above and below, from the same
 * calculator as the conditioning page's carbonation guide. Only ever offered:
 * what the brewer typed in the box stays until he presses Use, because the
 * box records what the regulator was actually set to.
 */
const { psi: suggestedPsi } = useCarbonationPressure(
  () => props.raw.target_co2_volumes,
  () => props.raw.carb_temp_c
)
const pressureFirst = usePressureUnit()
/** psi to 2 decimals, as a psi box stores it. */
const suggestedStored = computed(() =>
  suggestedPsi.value != null && suggestedPsi.value > 0
    ? Math.round(suggestedPsi.value * 100) / 100
    : null
)
const suggestionText = computed(() =>
  suggestedStored.value == null ? null : formatPressure(suggestedStored.value, pressureFirst.value)
)
/** Already what the box holds: no button to press. */
const suggestionInUse = computed(
  () =>
    suggestedStored.value != null &&
    props.raw.carb_pressure_psi !== '' &&
    Math.abs(Number(props.raw.carb_pressure_psi) - suggestedStored.value) < 0.05
)

function applySuggestion() {
  // The sheet's own state, edited in place as the boxes above edit it.
  if (suggestedStored.value != null) props.raw.carb_pressure_psi = suggestedStored.value
}
</script>

<template>
  <div class="space-y-4" data-testid="packaging-forced-branch">
    <div class="space-y-2">
      <!-- Stored in psi; typed in psi or bar, whichever the regulator reads. -->
      <Label for="pkg-psi">Keg pressure</Label>
      <PressureInput
        id="pkg-psi"
        :model-value="raw.carb_pressure_psi"
        stored-unit="psi"
        class="h-11"
        :placeholder="10.8"
        @update:model-value="(v) => (raw.carb_pressure_psi = v ?? '')"
      />
      <p
        v-if="suggestionText"
        class="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground"
        data-testid="packaging-suggested-pressure"
      >
        <span>
          Suggested for {{ formatVolumes(Number(raw.target_co2_volumes)) }}
          volumes at {{ raw.carb_temp_c }} °C:
          <span class="font-semibold text-foreground">{{ suggestionText }}</span>
        </span>
        <Button
          v-if="!suggestionInUse"
          type="button"
          size="sm"
          variant="outline"
          class="h-7 px-2"
          data-testid="packaging-use-suggested-pressure"
          @click="applySuggestion"
        >
          Use
        </Button>
      </p>
    </div>
    <div class="space-y-2">
      <Label for="pkg-keg-temp">Keg temperature (C)</Label>
      <Input
        id="pkg-keg-temp"
        v-model="raw.carb_temp_c"
        type="number"
        inputmode="decimal"
        step="0.5"
        class="h-11"
        placeholder="e.g. 4"
      />
      <p class="text-xs text-muted-foreground">
        The temperature the keg is held at while it carbonates. The
        same pressure gives very different carbonation warm and cold.
      </p>
    </div>
  </div>
</template>
