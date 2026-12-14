<script setup lang="ts">
/**
 * The water profile viewer: the ions, the radar chart with a style overlay
 * (#135), pH and alkalinity, the Cl:SO4 ratio and the notes. Extracted from
 * pages/profiles/water.vue (#66); the chosen style is the page's
 * (`v-model:style-key`), so it survives the dialog closing.
 */
import { Badge } from '@/components/ui/badge'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import WaterRadarChart from '@/components/WaterRadarChart.vue'
import {
  waterProfileCharacter,
  type WaterProfileRow,
  type WaterStyleTarget,
} from '@/composables/waterProfilePage'

const open = defineModel<boolean>('open', { default: false })
const styleKey = defineModel<string>('styleKey', { default: '' })
defineProps<{
  profile: WaterProfileRow | null
  styleTargets: Record<string, WaterStyleTarget>
  target: WaterStyleTarget | null
}>()
</script>

<template>
  <!-- View Dialog -->
  <Dialog v-model:open="open">
    <DialogContent class="max-w-2xl">
      <DialogHeader>
        <DialogTitle>{{ profile?.name }}</DialogTitle>
        <DialogDescription>
          <Badge
            :variant="
              profile?.profile_type === 'source'
                ? 'secondary'
                : 'default'
            "
          >
            {{ profile?.profile_type }}
          </Badge>
          <Badge
            v-if="profile?.is_default"
            variant="outline"
            class="ml-2"
            >Default</Badge
          >
        </DialogDescription>
      </DialogHeader>

      <div v-if="profile" class="space-y-4">
        <div>
          <h4 class="text-sm font-semibold text-muted-foreground mb-3">
            Ion Concentrations (ppm)
          </h4>
          <div class="grid grid-cols-3 gap-4">
            <div>
              <p class="text-xs text-muted-foreground">Calcium (Ca²⁺)</p>
              <p class="text-lg font-semibold">
                {{ profile.calcium }}
              </p>
            </div>
            <div>
              <p class="text-xs text-muted-foreground">Magnesium (Mg²⁺)</p>
              <p class="text-lg font-semibold">
                {{ profile.magnesium }}
              </p>
            </div>
            <div>
              <p class="text-xs text-muted-foreground">Sodium (Na⁺)</p>
              <p class="text-lg font-semibold">
                {{ profile.sodium }}
              </p>
            </div>
            <div>
              <p class="text-xs text-muted-foreground">Chloride (Cl⁻)</p>
              <p class="text-lg font-semibold">
                {{ profile.chloride }}
              </p>
            </div>
            <div>
              <p class="text-xs text-muted-foreground">Sulfate (SO₄²⁻)</p>
              <p class="text-lg font-semibold">
                {{ profile.sulfate }}
              </p>
            </div>
            <div>
              <p class="text-xs text-muted-foreground">Bicarbonate (HCO₃⁻)</p>
              <p class="text-lg font-semibold">
                {{ profile.bicarbonate }}
              </p>
            </div>
          </div>
        </div>

        <!-- Ion radar / star chart with optional style overlay (#135) -->
        <div class="border-t pt-4">
          <div class="flex items-center justify-between mb-2">
            <h4 class="text-sm font-semibold text-muted-foreground">
              Ion profile
            </h4>
            <select
              v-model="styleKey"
              class="text-sm border rounded px-2 py-1 bg-background"
            >
              <option value="">Compare to style…</option>
              <option v-for="(fam, key) in styleTargets" :key="key" :value="key">
                {{ fam.label }}
              </option>
            </select>
          </div>
          <div class="flex justify-center">
            <WaterRadarChart
              :ions="profile"
              :target="target"
              :size="280"
            />
          </div>
          <p
            v-if="target"
            class="text-xs text-muted-foreground mt-2 text-center"
          >
            {{ target.label }} — recommended SO₄:Cl
            {{ target.so4_cl.min }}–{{ target.so4_cl.max }}
            ({{ target.so4_cl.balance }})
          </p>
        </div>

        <div
          v-if="profile.ph || profile.total_alkalinity"
          class="grid grid-cols-2 gap-4"
        >
          <div v-if="profile.ph">
            <h4 class="text-sm font-semibold text-muted-foreground">pH</h4>
            <p class="text-lg">{{ profile.ph }}</p>
          </div>
          <div v-if="profile.total_alkalinity">
            <h4 class="text-sm font-semibold text-muted-foreground">
              Alkalinity
            </h4>
            <p class="text-lg">{{ profile.total_alkalinity }} ppm</p>
          </div>
        </div>

        <!-- Calculated Ratios -->
        <div v-if="profile.chloride && profile.sulfate">
          <h4 class="text-sm font-semibold text-muted-foreground mb-2">
            Water Ratios
          </h4>
          <div class="grid grid-cols-2 gap-4">
            <div>
              <p class="text-xs text-muted-foreground">Cl⁻ : SO₄²⁻ Ratio</p>
              <p class="text-lg font-semibold">
                {{
                  (
                    profile.chloride / profile.sulfate
                  ).toFixed(2)
                }}
              </p>
              <p class="text-xs text-muted-foreground mt-1">
                {{
                  waterProfileCharacter(
                    profile.chloride / profile.sulfate
                  )
                }}
              </p>
            </div>
          </div>
        </div>

        <div v-if="profile.notes">
          <h4 class="text-sm font-semibold text-muted-foreground mb-2">
            Notes
          </h4>
          <p class="text-sm whitespace-pre-wrap">
            {{ profile.notes }}
          </p>
        </div>
      </div>
    </DialogContent>
  </Dialog>
</template>
