<script setup lang="ts">
/**
 * One of the two water profiles on the Water Adjust tab (source or target):
 * six ion boxes in ppm.
 *
 * Extracted from pages/tools.vue (#66), where the two blocks were copies of
 * each other. The profile is edited in place through `v-model:profile` (the
 * same object as before); `idPrefix` keeps the box ids the page has always
 * had (`srcCa`, `tgtSO4`, ...).
 */
import { Input } from '~/components/ui/input'
import { Label } from '~/components/ui/label'
import type { WaterIonProfile } from '@/composables/waterSalts'
import { tx } from '@/lib/translate'

defineProps<{
  /** The heading, e.g. "Source Water Profile (ppm)". */
  title: string
  /** `src` or `tgt`: the first part of each box id. */
  idPrefix: string
}>()

const profile = defineModel<WaterIonProfile>('profile', { required: true })

/** The boxes in the order they appear: ion, id suffix, label. */
const IONS: { ion: keyof WaterIonProfile; suffix: string; label: string }[] = [
  { ion: 'calcium', suffix: 'Ca', label: tx('Calcium (Ca²⁺)') },
  { ion: 'magnesium', suffix: 'Mg', label: tx('Magnesium (Mg²⁺)') },
  { ion: 'sodium', suffix: 'Na', label: tx('Sodium (Na⁺)') },
  { ion: 'chloride', suffix: 'Cl', label: tx('Chloride (Cl⁻)') },
  { ion: 'sulfate', suffix: 'SO4', label: tx('Sulfate (SO₄²⁻)') },
  { ion: 'bicarbonate', suffix: 'HCO3', label: tx('Bicarbonate (HCO₃⁻)') },
]
</script>

<template>
  <div>
    <h3 class="text-lg font-semibold mb-3">
      {{ title }}
    </h3>
    <div class="grid grid-cols-2 gap-3">
      <div v-for="box in IONS" :key="box.ion" class="space-y-2">
        <Label :for="`${idPrefix}${box.suffix}`">{{ box.label }}</Label>
        <Input
          :id="`${idPrefix}${box.suffix}`"
          v-model.number="profile[box.ion]"
          type="number"
          min="0"
        />
      </div>
    </div>
  </div>
</template>
