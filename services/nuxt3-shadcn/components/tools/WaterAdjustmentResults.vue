<script setup lang="ts">
/**
 * The results block of the Water Adjust tab: salt additions, the final water,
 * the key ratios and the mash pH estimate -- or, while a box is empty, the
 * line naming it.
 *
 * Extracted from pages/tools.vue (#66). Presentational: everything shown
 * comes from the page's useWaterAdjustment.
 */
import CalculatorStatus from '~/components/tools/CalculatorStatus.vue'
import {
  BREWING_SALTS as salts,
  type WaterAdjustmentResult,
} from '@/composables/waterSalts'
import type { MashPhResponse } from '@/composables/useWaterAdjustment'

defineProps<{
  /** Label of the first empty box; the results are held back while set. */
  waterMissing: string | null
  waterAdjustments: WaterAdjustmentResult
  waterVolume: number
  /** The estimate as printed: a number, or a dash. */
  mashPhFigure: string
  mashPhResult: MashPhResponse | null
  mashPhLoading: boolean
  mashPhError: string | null
  mashPhVerdict: string
}>()
</script>

<template>
  <p
    v-if="waterMissing"
    class="pt-4 border-t text-sm text-muted-foreground"
    data-testid="water-missing"
  >
    Enter {{ waterMissing }} to get a result.
  </p>
  <div v-else class="pt-4 border-t space-y-4" data-testid="water-results">
    <h3 class="text-lg font-semibold">Salt Additions Required</h3>

    <!-- Salt Additions Table -->
    <div class="bg-gray-50 p-4 rounded-lg">
      <div
        class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4"
      >
        <div
          v-for="(amount, salt) in waterAdjustments.salts"
          :key="salt"
          class="bg-white p-3 rounded border"
        >
          <div class="font-semibold text-sm">
            {{ salts[salt as keyof typeof salts].name }}
          </div>
          <div class="text-2xl font-bold text-primary">
            {{ amount.toFixed(2) }} g
          </div>
          <div class="text-sm text-muted-foreground">
            {{ ((amount * 1000) / waterVolume).toFixed(1) }} mg/L
          </div>
        </div>
      </div>
    </div>

    <!-- Final Water Profile -->
    <div class="space-y-3">
      <h4 class="font-semibold">Calculated Final Water Profile</h4>
      <div
        class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4 text-sm"
      >
        <div class="text-center p-2 bg-blue-50 rounded">
          <div class="font-medium">Ca²⁺</div>
          <div class="text-xl font-bold">
            {{ waterAdjustments.finalWater.calcium.toFixed(0) }}
          </div>
          <div class="text-xs text-muted-foreground">ppm</div>
        </div>
        <div class="text-center p-2 bg-green-50 rounded">
          <div class="font-medium">Mg²⁺</div>
          <div class="text-xl font-bold">
            {{ waterAdjustments.finalWater.magnesium.toFixed(0) }}
          </div>
          <div class="text-xs text-muted-foreground">ppm</div>
        </div>
        <div class="text-center p-2 bg-yellow-50 rounded">
          <div class="font-medium">Na⁺</div>
          <div class="text-xl font-bold">
            {{ waterAdjustments.finalWater.sodium.toFixed(0) }}
          </div>
          <div class="text-xs text-muted-foreground">ppm</div>
        </div>
        <div class="text-center p-2 bg-orange-50 rounded">
          <div class="font-medium">Cl⁻</div>
          <div class="text-xl font-bold">
            {{ waterAdjustments.finalWater.chloride.toFixed(0) }}
          </div>
          <div class="text-xs text-muted-foreground">ppm</div>
        </div>
        <div class="text-center p-2 bg-red-50 rounded">
          <div class="font-medium">SO₄²⁻</div>
          <div class="text-xl font-bold">
            {{ waterAdjustments.finalWater.sulfate.toFixed(0) }}
          </div>
          <div class="text-xs text-muted-foreground">ppm</div>
        </div>
        <div class="text-center p-2 bg-purple-50 rounded">
          <div class="font-medium">HCO₃⁻</div>
          <div class="text-xl font-bold">
            {{ waterAdjustments.finalWater.bicarbonate.toFixed(0) }}
          </div>
          <div class="text-xs text-muted-foreground">ppm</div>
        </div>
      </div>

      <!-- Key Ratios & pH -->
      <div class="grid grid-cols-1 md:grid-cols-3 gap-4 mt-4">
        <div
          class="text-center p-3 bg-gradient-to-br from-blue-50 to-blue-100 rounded-lg"
        >
          <div class="font-medium text-sm">SO₄:Cl Ratio</div>
          <div class="text-2xl font-bold text-blue-700">
            {{
              waterAdjustments.finalWater.chloride > 0
                ? (
                    waterAdjustments.finalWater.sulfate /
                    waterAdjustments.finalWater.chloride
                  ).toFixed(2)
                : '∞'
            }}
          </div>
          <div class="text-xs text-blue-600">
            {{
              waterAdjustments.finalWater.sulfate /
                waterAdjustments.finalWater.chloride >
              1.5
                ? 'Hoppy/Bitter'
                : waterAdjustments.finalWater.sulfate /
                      waterAdjustments.finalWater.chloride <
                    0.6
                  ? 'Malty/Sweet'
                  : 'Balanced'
            }}
          </div>
        </div>
        <div
          class="text-center p-3 bg-gradient-to-br from-green-50 to-green-100 rounded-lg"
        >
          <div class="font-medium text-sm">Estimated Mash pH</div>
          <div
            class="text-2xl font-bold text-green-700 transition-opacity"
            :class="{ 'opacity-50': mashPhLoading }"
            data-testid="mash-ph"
          >
            {{ mashPhFigure
            }}<span
              v-if="mashPhResult"
              class="text-sm font-normal"
            >
              ± {{ mashPhResult.uncertainty_ph.toFixed(2) }}</span
            >
          </div>
          <div class="text-xs text-green-600" data-testid="mash-ph-verdict">
            {{ mashPhVerdict }}
          </div>
        </div>
        <div
          class="text-center p-3 bg-gradient-to-br from-amber-50 to-amber-100 rounded-lg"
        >
          <div class="font-medium text-sm">Total Hardness</div>
          <div class="text-2xl font-bold text-amber-700">
            {{
              (
                waterAdjustments.finalWater.calcium * 2.5 +
                waterAdjustments.finalWater.magnesium * 4.1
              ).toFixed(0)
            }}
          </div>
          <div class="text-xs text-amber-600">ppm CaCO₃</div>
        </div>
      </div>

      <!-- Where the pH figure comes from, and how far to trust it. -->
      <div
        v-if="mashPhResult"
        class="text-xs text-muted-foreground space-y-1"
        data-testid="mash-ph-detail"
      >
        <p>
          Mash pH at room temperature, estimated from the grain bill
          ({{ mashPhResult.grist_ph.toFixed(2) }} in distilled water)
          and the water's residual alkalinity ({{
            mashPhResult.residual_alkalinity_meq_l.toFixed(2)
          }}
          mEq/L) at
          {{ mashPhResult.mash_thickness_l_per_kg.toFixed(1) }} L/kg.
          It is an estimate: malts of the same type vary between
          maltsters, so measure the mash and trust the meter.
        </p>
        <p v-for="note in mashPhResult.notes" :key="note">
          {{ note }}
        </p>
      </div>
      <CalculatorStatus
        name="mash-ph"
        :error="mashPhError"
        :stale="!!mashPhResult"
      />
    </div>
  </div>
</template>
