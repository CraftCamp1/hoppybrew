<script setup lang="ts">
/**
 * "How did you carbonate it?": the three-way choice, the target, the chosen
 * branch's fields and the live CO2 line. Extracted from
 * BatchPackagingSheet.vue (#66); the choice, the typed values and the CO2
 * figure all live in the sheet, so a branch's fields can be swapped out
 * without losing anything.
 */
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import PackagingPrimingFields from '@/components/batch/packaging/PackagingPrimingFields.vue'
import PackagingForcedFields from '@/components/batch/packaging/PackagingForcedFields.vue'
import PackagingCo2Readout from '@/components/batch/packaging/PackagingCo2Readout.vue'
import {
  PACKAGING_CARBONATION_CHOICES as CARBONATION_CHOICES,
  type PackagingForm,
  type PackagingRaw,
} from '@/composables/packagingSheet'

defineProps<{
  form: PackagingForm
  raw: PackagingRaw
  co2Volumes: number | null
  co2Error: string | null
  co2Loading: boolean
  /**
   * What priming would do to this batch, or nothing (`finishing.priming_warning`,
   * a cider's only): a stabilised cider does not carbonate from sugar, one
   * that can ferment again over-carbonates. Shown while priming is chosen;
   * the save says it again in its own warnings.
   */
  primingWarning?: string | null
}>()
</script>

<template>
  <!-- Carbonation: pick the branch first ---------------------------- -->
  <div class="space-y-3">
    <Label>How did you carbonate it?</Label>
    <!--
      Two branches, chosen before any of their fields are shown
      (design note 5). Showing all seven carbonation inputs at once is
      how a form becomes a wall on a phone. Buttons rather than a
      dropdown: this is the choice that decides the rest of the form, so
      it gets three full-height targets instead of a 16px chevron.
    -->
    <div class="grid grid-cols-1 sm:grid-cols-3 gap-2">
      <Button
        v-for="choice in CARBONATION_CHOICES"
        :key="choice.value"
        type="button"
        class="h-11 w-full justify-center"
        :variant="
          form.carbonation_method === choice.value ? 'default' : 'outline'
        "
        :data-testid="`packaging-method-${choice.value}`"
        @click="form.carbonation_method = choice.value"
      >
        {{ choice.label }}
      </Button>
    </div>

    <p
      v-if="primingWarning && form.carbonation_method === 'priming'"
      class="flex items-start gap-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-900/20 dark:text-amber-200"
      role="alert"
      data-testid="packaging-priming-warning"
    >
      <Icon name="mdi:alert" class="mt-0.5 h-4 w-4 shrink-0" />
      <span>{{ primingWarning }}</span>
    </p>

    <template v-if="form.carbonation_method !== ''">
      <div
        v-if="form.carbonation_method !== 'none'"
        class="space-y-2"
      >
        <Label for="pkg-target-co2">Target carbonation (volumes of CO2)</Label>
        <Input
          id="pkg-target-co2"
          v-model="raw.target_co2_volumes"
          type="number"
          inputmode="decimal"
          step="0.1"
          class="h-11"
          placeholder="e.g. 2.4"
        />
      </div>

      <PackagingPrimingFields
        v-if="form.carbonation_method === 'priming'"
        :form="form"
        :raw="raw"
      />

      <PackagingForcedFields
        v-if="form.carbonation_method === 'forced'"
        :raw="raw"
      />

      <PackagingCo2Readout
        v-if="form.carbonation_method !== 'none'"
        :co2-volumes="co2Volumes"
        :co2-error="co2Error"
        :co2-loading="co2Loading"
      />
    </template>
  </div>
</template>
