<template>
  <div
    v-if="equipment"
    class="bg-card rounded-lg border border-border p-6 shadow-sm"
  >
    <h3 class="text-lg font-semibold text-card-foreground mb-4">Brewed on</h3>

    <div class="p-4 bg-muted/50 rounded-lg">
      <h4 class="font-medium text-card-foreground mb-2">
        {{ equipment.name || 'Equipment Profile' }}
      </h4>
      <div class="grid grid-cols-2 gap-4 text-sm">
        <div>
          <span class="text-muted-foreground">Holds up to:</span>
          <span class="ml-2 font-medium text-card-foreground">
            {{ litres(equipment.max_volume) }}
          </span>
        </div>
        <div v-if="equipment.tun_volume != null">
          <span class="text-muted-foreground">Mash tun:</span>
          <span class="ml-2 font-medium text-card-foreground">
            {{ litres(equipment.tun_volume) }}
          </span>
        </div>
        <div v-if="equipment.brewhouse_efficiency != null">
          <span class="text-muted-foreground">Brewhouse efficiency:</span>
          <span class="ml-2 font-medium text-card-foreground"
            >{{ equipment.brewhouse_efficiency }}%</span
          >
        </div>
        <div v-if="equipment.trub_chiller_loss != null">
          <span class="text-muted-foreground">Trub loss:</span>
          <span class="ml-2 font-medium text-card-foreground">
            {{ litres(equipment.trub_chiller_loss) }}
          </span>
        </div>
      </div>
      <p v-if="batchSize != null" class="mt-3 text-xs text-muted-foreground">
        This recipe is written for {{ litres(batchSize) }}. The pot does not
        decide that -- the same pot brews a different size next time.
      </p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { tx } from '@/lib/translate'
/**
 * The brewhouse a recipe is written for (#451).
 *
 * This took an **array** before, from `recipe.equipment_profiles` -- a field
 * the backend's `Recipe` schema never declared, so `normalizeRecipePayload`
 * defaulted it to `[]` and this block rendered an empty card on every recipe
 * page the app has ever drawn. One profile, resolved by the API, is both the
 * right model and the first time this card has had anything in it.
 *
 * Batch size and boil size are deliberately not tiles here: they are the
 * recipe's own numbers, shown by the recipe, and copying them onto the
 * hardware is what made live hold 40 `equipment` rows for 5 actual pots.
 */
interface EquipmentProfile {
  name?: string
  max_volume?: number | null
  tun_volume?: number | null
  brewhouse_efficiency?: number | null
  trub_chiller_loss?: number | null
}

interface Props {
  equipment: EquipmentProfile | null
  /** The recipe's own batch size, for the sentence below the tiles. */
  batchSize?: number | null
}

defineProps<Props>()

/** Litres at one decimal, or "Not set" -- never 0 for a missing value. */
const litres = (value: number | null | undefined) =>
  value === null || value === undefined
    ? tx('Not set')
    : `${Math.round(value * 10) / 10} L`
</script>
