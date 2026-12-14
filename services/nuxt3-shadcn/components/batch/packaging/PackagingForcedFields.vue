<script setup lang="ts">
/**
 * The forced-carbonation branch of the packaging sheet: keg pressure and
 * temperature. Extracted from BatchPackagingSheet.vue (#66). Shown only while
 * "Forced CO2" is chosen; the values live in the sheet.
 */
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import PressureInput from '@/components/PressureInput.vue'
import type { PackagingRaw } from '@/composables/packagingSheet'

defineProps<{
  raw: PackagingRaw
}>()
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
