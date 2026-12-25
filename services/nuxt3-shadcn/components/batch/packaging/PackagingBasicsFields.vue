<script setup lang="ts">
/**
 * What was packaged and when: the date, keg or bottles, the volume, the
 * gravities and the ABV. Extracted from BatchPackagingSheet.vue (#66); the
 * values live in the sheet (`usePackagingSheet`), so this holds nothing.
 */
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import PackagingKegsFields from '@/components/batch/packaging/PackagingKegsFields.vue'
import {
  packagingKegsTotal,
  packagingTotalFromKegs,
  type PackagingForm,
  type PackagingKegRow,
  type PackagingRaw,
} from '@/composables/packagingSheet'

defineProps<{
  form: PackagingForm
  raw: PackagingRaw
  /** The kegs listed one by one; none for a record that is one total. */
  kegs: PackagingKegRow[]
}>()
</script>

<template>
  <!-- What and when ------------------------------------------------ -->
  <div class="space-y-2">
    <Label for="pkg-date">Packaging date</Label>
    <Input
      id="pkg-date"
      v-model="form.packaging_date"
      type="date"
      class="h-11"
    />
  </div>

  <div class="space-y-2">
    <Label for="pkg-type">Packaged into</Label>
    <!--
      A native select, like the Tools page uses: on a phone it opens the
      system picker with full-width rows, which is a bigger target than
      anything drawn in the page, and it can be driven by a test and by
      Playwright without poking at a Radix widget.
    -->
    <select
      id="pkg-type"
      v-model="form.package_type"
      class="flex h-11 w-full rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-sm"
    >
      <option value="">Choose...</option>
      <option value="keg">Keg</option>
      <option value="bottles">Bottles</option>
      <option value="both">Keg and bottles</option>
    </select>
  </div>

  <PackagingKegsFields :form="form" :kegs="kegs" />

  <div class="space-y-2">
    <Label for="pkg-volume">Packaged volume (L)</Label>
    <Input
      id="pkg-volume"
      v-model="raw.packaged_volume_l"
      type="number"
      inputmode="decimal"
      step="0.1"
      class="h-11"
      placeholder="e.g. 19"
      :readonly="packagingTotalFromKegs(form.package_type, kegs)"
      :class="{ 'bg-muted': packagingTotalFromKegs(form.package_type, kegs) }"
    />
    <p
      v-if="packagingTotalFromKegs(form.package_type, kegs)"
      class="text-xs text-muted-foreground"
      data-testid="pkg-volume-from-kegs"
    >
      The sum of the kegs above. The priming figure below is worked out from
      this volume.
    </p>
    <p
      v-else-if="form.package_type === 'both' && kegs.length"
      class="text-xs text-muted-foreground"
      data-testid="pkg-volume-with-bottles"
    >
      Kegs and bottles together: at least the
      {{ packagingKegsTotal(kegs) ?? 0 }} L in the kegs above.
    </p>
    <p v-else class="text-xs text-muted-foreground">
      What actually went into the keg or bottles, which is usually less
      than the batch size. The priming figure below is worked out from
      this volume.
    </p>
  </div>

  <!-- Gravities and ABV --------------------------------------------- -->
  <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
    <div class="space-y-2">
      <Label for="pkg-og">Measured OG</Label>
      <Input
        id="pkg-og"
        v-model="raw.measured_og"
        type="number"
        inputmode="decimal"
        step="0.001"
        class="h-11"
        placeholder="e.g. 1.054"
      />
    </div>
    <div class="space-y-2">
      <Label for="pkg-fg">Measured FG</Label>
      <Input
        id="pkg-fg"
        v-model="raw.measured_fg"
        type="number"
        inputmode="decimal"
        step="0.001"
        class="h-11"
        placeholder="e.g. 1.012"
      />
    </div>
  </div>

  <div class="space-y-2">
    <Label for="pkg-abv">Final ABV (%)</Label>
    <Input
      id="pkg-abv"
      v-model="raw.measured_abv"
      type="number"
      inputmode="decimal"
      step="0.1"
      class="h-11"
      placeholder="worked out from OG and FG"
    />
    <p class="text-xs text-muted-foreground">
      Leave this empty and HoppyBrew works it out from the OG and FG
      above. Fill it in only to override that -- a refractometer or a lab
      figure legitimately differs.
    </p>
  </div>
</template>
