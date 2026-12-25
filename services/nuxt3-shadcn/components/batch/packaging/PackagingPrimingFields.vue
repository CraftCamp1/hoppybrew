<script setup lang="ts">
/**
 * The priming branch of the packaging sheet: sugar, amount and the beer's
 * temperature. Extracted from BatchPackagingSheet.vue (#66). Shown only while
 * "Priming sugar" is chosen; the values live in the sheet, so switching to
 * another branch and back keeps them.
 */
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import type { PackagingForm, PackagingRaw } from '@/composables/packagingSheet'
import { useBeverageNoun } from '@/composables/useBeverageNoun'

// What the batch on screen makes, for the sentences below: "beer", "cider".
const { noun, Noun } = useBeverageNoun()

defineProps<{
  form: PackagingForm
  raw: PackagingRaw
}>()
</script>

<template>
  <div class="space-y-4" data-testid="packaging-priming-branch">
    <div class="space-y-2">
      <Label for="pkg-sugar-type">Priming sugar</Label>
      <select
        id="pkg-sugar-type"
        v-model="form.priming_sugar_type"
        class="flex h-11 w-full rounded-md border border-input bg-card dark:bg-secondary px-3 py-2 text-sm"
      >
        <option value="table">Table sugar (sucrose)</option>
        <option value="corn">Corn sugar (dextrose)</option>
        <option value="dme">Dry malt extract</option>
        <option value="honey">Honey</option>
      </select>
    </div>
    <div class="space-y-2">
      <Label for="pkg-sugar-g">Priming sugar (g)</Label>
      <Input
        id="pkg-sugar-g"
        v-model="raw.priming_sugar_g"
        type="number"
        inputmode="decimal"
        step="1"
        class="h-11"
        placeholder="e.g. 111"
      />
    </div>
    <div class="space-y-2">
      <Label for="pkg-priming-temp">{{ Noun }} temperature (C)</Label>
      <Input
        id="pkg-priming-temp"
        v-model="raw.priming_temp_c"
        type="number"
        inputmode="decimal"
        step="0.5"
        class="h-11"
        placeholder="e.g. 20"
      />
      <!--
        The label the API's own field means (a review point):
        the residual-CO2 term is set by the *highest* temperature the
        beer has reached since fermentation finished, not by whatever
        it happens to read now -- CO2 driven out of a beer that warmed
        up does not come back when it cools.
      -->
      <p class="text-xs text-muted-foreground">
        The highest temperature the {{ noun }} has reached since
        fermentation finished -- usually just its temperature now.
        That is what sets how much CO2 is already dissolved in it.
      </p>
    </div>
  </div>
</template>
