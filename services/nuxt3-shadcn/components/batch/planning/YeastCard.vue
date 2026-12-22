<script setup lang="ts">
/**
 * The Yeast card of the planning phase (#26, #27) and its calculator dialog.
 *
 * Extracted from BatchPlanningPhase.vue (#66) together with everything only
 * this card used: the yeast rows, the pitch calculator, its defaults, and its
 * restore (DB-backed `yeast_calc_settings`, with the localStorage fallback).
 * The restore runs in this card's own `onMounted`, which Vue runs just before
 * the parent's; nothing else on the page reads the calculator. Saving emits
 * `update-batch` with the same payload as before.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { planningStorageKey } from '@/composables/batchPlanningStorage'
import { beverageTypeDefinition } from '@/lib/beverageTypes'
import type { Batch } from '@/composables/useBatches'
import type { InventoryYeast } from '~/types/inventory'

/**
 * A batch yeast as this card reads it. `amount_is_weight` is on the API's
 * yeast; the other keys are older spellings the card still falls back to.
 */
type YeastSource = InventoryYeast & {
  amount_is_weight?: boolean | null
  lab?: string
  tempMin?: number
  tempMax?: number
  target_temperature?: number
  targetTemp?: number
}

/** The calculator's inputs, as saved in `yeast_calc_settings`. */
type YeastCalcSettings = {
  volumeL: number
  og: number
  pitchRate: number
  viabilityPct: number
  cellsPerPackB: number
}
type SavedYeastCalc = Partial<YeastCalcSettings> & { useBatchValues?: unknown }

const props = defineProps<{
  batch: Batch
  /** The target batch size in litres (the calculator's "batch value"). */
  batchSize: number
  /** The recipe's OG (the calculator's other "batch value"). */
  og: number
  /** A viewer: the calculator works, its settings are not saved (#628). */
  readOnly?: boolean
}>()

const emit = defineEmits<{
  'update-batch': [data: Partial<Batch>]
}>()

// Whether this drink's yeast is pitched by the calculator's rates at all, and
// what the card says when it is not (`pitching` in lib/beverageTypes.ts). A
// cider's is not: the card shows the note in the calculator's place.
const pitching = computed(() => beverageTypeDefinition(props.batch?.beverage_type).pitching)

// Yeast calculator (per-batch, stored locally for now)
const yeastCalcOpen = ref(false)
const yeastCalcUseBatchValues = ref(true)

const primaryInventoryYeast = computed(() => {
  const list: YeastSource[] = Array.isArray(props.batch?.inventory_yeasts)
    ? props.batch.inventory_yeasts
    : []
  return list.length > 0 ? list[0] : null
})

function inferDefaultPitchRateMCellsPerMlPerP(): number {
  const yeast = primaryInventoryYeast.value
  const yeastType = String(yeast?.type || '').toLowerCase()
  if (yeastType.includes('lager')) return 1.5
  return 0.75
}

function inferDefaultCellsPerPackB(): number {
  const yeast = primaryInventoryYeast.value
  const form = String(yeast?.form || '').toLowerCase()

  // Dry yeast: approximate 20B cells per gram is a common rule of thumb.
  // If the recipe amount is given as weight (often one 11.5g sachet), use that as a pack estimate.
  if (form.includes('dry')) {
    const amountIsWeight = Boolean(yeast?.amount_is_weight)
    const grams = Number(yeast?.amount)
    if (amountIsWeight && Number.isFinite(grams) && grams > 0) {
      return Math.max(50, Math.round(grams * 20))
    }
    return 200
  }

  // Liquid pack default
  return 100
}

const yeastCalc = ref<YeastCalcSettings>({
  volumeL: props.batchSize || 20,
  og: props.og || 1.050,
  pitchRate: inferDefaultPitchRateMCellsPerMlPerP(), // M cells / mL / °P
  viabilityPct: 100,
  cellsPerPackB: inferDefaultCellsPerPackB(),
})

function yeastCalcStorageKey() {
  return planningStorageKey(props.batch?.id, 'yeastCalc')
}

function yeastOgToPlato(og: number): number {
  if (!Number.isFinite(og) || og <= 1) return 0
  // More accurate SG->Plato approximation (typical homebrew calculators).
  // Reference: commonly used polynomial (e.g. Brewer's Friend).
  return (
    -616.868 +
    1111.14 * og +
    -630.272 * og * og +
    135.997 * og * og * og
  )
}

const yeastCalcSummary = computed(() => {
  const volumeL = Number(yeastCalc.value.volumeL || 0)
  const og = Number(yeastCalc.value.og || 0)
  const pitchRate = Number(yeastCalc.value.pitchRate || 0)
  const viabilityPct = Math.min(100, Math.max(1, Number(yeastCalc.value.viabilityPct || 100)))
  const cellsPerPackB = Math.max(1, Number(yeastCalc.value.cellsPerPackB || 100))

  const plato = yeastOgToPlato(og)
  const cellsNeededB = Math.max(0, pitchRate * volumeL * plato)
  const effectiveCellsPerPack = cellsPerPackB * (viabilityPct / 100)
  const packagesNeeded = Math.max(1, Math.ceil(cellsNeededB / effectiveCellsPerPack))

  return {
    volumeL: Number.isFinite(volumeL) ? volumeL.toFixed(1) : '0.0',
    og: Number.isFinite(og) ? og.toFixed(3) : '1.000',
    plato: Number.isFinite(plato) ? plato.toFixed(1) : '0.0',
    pitchRate: Number.isFinite(pitchRate) ? pitchRate.toFixed(2) : '0.00',
    cellsNeededB: Number.isFinite(cellsNeededB) ? Math.round(cellsNeededB).toString() : '0',
    packagesNeeded,
  }
})

watch(
  [() => props.batchSize, () => props.og],
  ([volumeL, og]) => {
    if (!yeastCalcUseBatchValues.value) return
    if (Number.isFinite(volumeL) && volumeL > 0) {
      yeastCalc.value.volumeL = volumeL
    }
    if (Number.isFinite(og) && og > 1) {
      yeastCalc.value.og = og
    }
  },
  { immediate: true }
)

function resetYeastCalcToDefaults() {
  yeastCalcUseBatchValues.value = true
  yeastCalc.value = {
    volumeL: props.batchSize || 20,
    og: props.og || 1.050,
    pitchRate: inferDefaultPitchRateMCellsPerMlPerP(),
    viabilityPct: 100,
    cellsPerPackB: inferDefaultCellsPerPackB(),
  }
}

function saveYeastCalc() {
  emit('update-batch', {
    yeast_calc_settings: {
      ...yeastCalc.value,
      useBatchValues: yeastCalcUseBatchValues.value,
    },
  })
  try {
    if (typeof window !== 'undefined') {
      window.localStorage.setItem(
        yeastCalcStorageKey(),
        JSON.stringify({
          ...yeastCalc.value,
          useBatchValues: yeastCalcUseBatchValues.value,
        })
      )
    }
  } catch {
    // ignore localStorage errors
  }
  yeastCalcOpen.value = false
}

watch(
  () => props.batch?.yeast_calc_settings,
  (settings) => {
    if (!settings || typeof settings !== 'object') return
    yeastCalc.value = {
      ...yeastCalc.value,
      ...(settings as SavedYeastCalc),
    }
    if ((settings as SavedYeastCalc).useBatchValues != null) {
      yeastCalcUseBatchValues.value = Boolean((settings as SavedYeastCalc).useBatchValues)
    }
  },
  { deep: true }
)

onMounted(() => {
  // Restore yeast calculator state (DB-backed; fallback to localStorage).
  try {
    const fromBatch = props.batch?.yeast_calc_settings
    if (fromBatch && typeof fromBatch === 'object') {
      yeastCalc.value = {
        ...yeastCalc.value,
        ...(fromBatch as SavedYeastCalc),
      }
      if ((fromBatch as SavedYeastCalc).useBatchValues != null) {
        yeastCalcUseBatchValues.value = Boolean((fromBatch as SavedYeastCalc).useBatchValues)
      }
    } else if (typeof window !== 'undefined') {
      const raw = window.localStorage.getItem(yeastCalcStorageKey())
      if (raw) {
        const parsed = JSON.parse(raw)
        yeastCalc.value = {
          ...yeastCalc.value,
          ...parsed,
        }
        if (parsed?.useBatchValues != null) {
          yeastCalcUseBatchValues.value = Boolean(parsed.useBatchValues)
        }
      } else {
        resetYeastCalcToDefaults()
      }
    } else {
      resetYeastCalcToDefaults()
    }
  } catch {
    resetYeastCalcToDefaults()
  }
})

const yeasts = computed(() => {
  const batchYeasts: YeastSource[] = Array.isArray(props.batch?.inventory_yeasts)
    ? props.batch.inventory_yeasts
    : []

  return batchYeasts.map((yeast) => ({
    name: String(yeast.name || ''),
    lab: String(yeast.laboratory || yeast.lab || ''),
    type: String(yeast.type || ''),
    form: String(yeast.form || ''),
    attenuation: yeast.attenuation ?? null,
    flocculation: yeast.flocculation ?? null,
    tempMin: yeast.min_temperature ?? yeast.tempMin ?? null,
    tempMax: yeast.max_temperature ?? yeast.tempMax ?? null,
    targetTemp: yeast.target_temperature ?? yeast.targetTemp ?? null,
  }))
})
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <div class="flex items-center justify-between">
        <CardTitle class="flex items-center gap-2 text-base">
          <Icon name="mdi:bacteria" class="h-5 w-5 text-purple-600" />
          Yeast
        </CardTitle>
        <div v-if="pitching.calculator" class="flex items-center gap-1">
          <DropdownMenu>
            <DropdownMenuTrigger as-child>
              <Button variant="ghost" size="icon" class="h-7 w-7" title="Yeast help">
                <Icon name="mdi:help-circle-outline" class="h-4 w-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" class="w-80">
              <DropdownMenuLabel>Yeast Pitching Help</DropdownMenuLabel>
              <DropdownMenuSeparator />
              <div class="px-3 py-2 text-sm space-y-2">
                <p class="text-muted-foreground">
                  The calculator shows a recommended total pitch for the full batch volume.
                </p>
                <ul class="list-disc pl-5 space-y-1 text-muted-foreground">
                  <li>
                    Dry yeast defaults are inferred from the batch yeast (≈20B cells per gram).
                  </li>
                  <li>
                    If you split 50L into 2×25L fermenters and pitch 1 sachet each, that’s 2 packs total.
                  </li>
                  <li>
                    Recommended packs may be higher at higher OG; underpitching often “works” but can stress yeast.
                  </li>
                </ul>
                <p class="text-muted-foreground">
                  Use the calculator to adjust pitch rate/viability or confirm your process.
                </p>
              </div>
            </DropdownMenuContent>
          </DropdownMenu>

          <Button
            variant="ghost"
            size="sm"
            class="h-7 px-2 text-xs"
            @click="yeastCalcOpen = true"
            title="Open yeast calculator"
          >
            <Icon name="mdi:calculator" class="h-4 w-4 mr-1" />
            Calculator
          </Button>
        </div>
      </div>
    </CardHeader>
    <CardContent>
      <p
        v-if="!pitching.calculator && pitching.note"
        class="mb-4 rounded-lg bg-purple-50 p-3 text-sm text-muted-foreground dark:bg-purple-900/30"
        data-testid="yeast-pitching-note"
      >
        {{ pitching.note }}
      </p>
      <div v-if="pitching.calculator" class="p-3 bg-purple-50 dark:bg-purple-900/30 rounded-lg space-y-2 mb-4" data-testid="yeast-pitch-summary">
        <div class="flex justify-between text-sm">
          <span class="text-muted-foreground">Pitch Rate</span>
          <span class="font-medium">{{ yeastCalcSummary.pitchRate }} M cells/mL/°P</span>
        </div>
        <div class="flex justify-between text-sm">
          <span class="text-muted-foreground">Cells Needed</span>
          <span class="font-medium">{{ yeastCalcSummary.cellsNeededB }}B</span>
        </div>
        <div class="flex justify-between text-sm">
          <span class="text-muted-foreground">Packages Needed</span>
          <span class="font-semibold text-purple-700 dark:text-purple-400">{{ yeastCalcSummary.packagesNeeded }}</span>
        </div>
      </div>
      <div v-if="yeasts.length === 0" class="text-sm text-muted-foreground">
        No yeasts in this batch yet.
      </div>
      <div
        v-for="(yeast, idx) in yeasts"
        :key="idx"
        class="space-y-3"
      >
        <div class="flex items-start justify-between">
          <div>
            <p class="font-medium">{{ yeast.name }}</p>
            <p class="text-xs text-muted-foreground">{{ yeast.lab }} • {{ yeast.type }}</p>
          </div>
          <Badge variant="outline" class="text-xs">{{ yeast.form }}</Badge>
        </div>

        <div class="grid grid-cols-2 gap-2 text-sm">
          <div class="flex justify-between">
            <span class="text-muted-foreground">Attenuation</span>
            <span class="font-medium">{{ yeast.attenuation ?? '—' }}<span v-if="yeast.attenuation != null">%</span></span>
          </div>
          <div class="flex justify-between">
            <span class="text-muted-foreground">Flocculation</span>
            <span class="font-medium">{{ yeast.flocculation ?? '—' }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-muted-foreground">Temp Range</span>
            <span class="font-medium">
              <template v-if="yeast.tempMin != null && yeast.tempMax != null">
                {{ yeast.tempMin }}-{{ yeast.tempMax }}°C
              </template>
              <template v-else>—</template>
            </span>
          </div>
          <div class="flex justify-between">
            <span class="text-muted-foreground">Target</span>
            <span class="font-medium">
              <template v-if="yeast.targetTemp != null">{{ yeast.targetTemp }}°C</template>
              <template v-else>—</template>
            </span>
          </div>
        </div>
      </div>
    </CardContent>
  </Card>

  <!-- Yeast Calculator Dialog -->
  <Dialog v-model:open="yeastCalcOpen">
    <DialogContent class="sm:max-w-lg">
      <DialogHeader>
        <DialogTitle>Yeast Calculator</DialogTitle>
        <DialogDescription>
          Adjust pitching parameters. The summary on the batch page updates automatically.
        </DialogDescription>
      </DialogHeader>

      <div class="space-y-4 py-2">
        <div class="grid grid-cols-2 gap-3">
          <div class="space-y-1">
            <Label for="yc-volume">Batch Volume</Label>
            <div class="flex items-center gap-2">
              <Input
                id="yc-volume"
                v-model.number="yeastCalc.volumeL"
                type="number"
                min="1"
                step="0.5"
                @input="yeastCalcUseBatchValues = false"
              />
              <span class="text-sm text-muted-foreground">L</span>
            </div>
          </div>
          <div class="space-y-1">
            <Label for="yc-og">Original Gravity</Label>
            <Input
              id="yc-og"
              v-model.number="yeastCalc.og"
              type="number"
              min="1.000"
              step="0.001"
              @input="yeastCalcUseBatchValues = false"
            />
          </div>
          <div class="space-y-1">
            <Label for="yc-pitch">Pitch Rate</Label>
            <div class="flex items-center gap-2">
              <Input id="yc-pitch" v-model.number="yeastCalc.pitchRate" type="number" min="0.1" step="0.05" />
              <span class="text-sm text-muted-foreground">M/mL/°P</span>
            </div>
          </div>
          <div class="space-y-1">
            <Label for="yc-viability">Viability</Label>
            <div class="flex items-center gap-2">
              <Input id="yc-viability" v-model.number="yeastCalc.viabilityPct" type="number" min="1" max="100" step="1" />
              <span class="text-sm text-muted-foreground">%</span>
            </div>
          </div>
          <div class="space-y-1 col-span-2">
            <Label for="yc-pack">Cells per Pack</Label>
            <div class="flex items-center gap-2">
              <Input id="yc-pack" v-model.number="yeastCalc.cellsPerPackB" type="number" min="1" step="10" />
              <span class="text-sm text-muted-foreground">B cells</span>
            </div>
            <p v-if="primaryInventoryYeast" class="text-xs text-muted-foreground">
              Defaults inferred from batch yeast: {{ primaryInventoryYeast.name }} ({{ primaryInventoryYeast.form }}).
            </p>
          </div>
        </div>

        <div class="p-3 bg-muted/50 rounded-lg space-y-1 text-sm">
          <div class="flex justify-between">
            <span class="text-muted-foreground">Estimated °P</span>
            <span class="font-medium">{{ yeastCalcSummary.plato }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-muted-foreground">Cells Needed (B)</span>
            <span class="font-medium">{{ yeastCalcSummary.cellsNeededB }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-muted-foreground">Packages Needed</span>
            <span class="font-semibold">{{ yeastCalcSummary.packagesNeeded }}</span>
          </div>
        </div>
      </div>

      <DialogFooter>
        <Button
          variant="outline"
          @click="yeastCalcUseBatchValues = true"
          title="Use the batch's size and OG for the calculator"
        >
          Use Batch Values
        </Button>
        <Button variant="outline" @click="resetYeastCalcToDefaults">Reset</Button>
        <Button variant="outline" @click="yeastCalcOpen = false">Close</Button>
        <Button v-if="!readOnly" @click="saveYeastCalc">Save</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
