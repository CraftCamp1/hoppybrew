<template>
  <Dialog v-model:open="isOpen">
    <DialogTrigger as-child>
      <slot>
        <Button variant="outline" size="sm" class="gap-1">
          <Icon name="lucide:calculator" class="h-4 w-4" />
          CALC
        </Button>
      </slot>
    </DialogTrigger>
    <DialogContent class="sm:max-w-[500px]">
      <DialogHeader>
        <DialogTitle>Yeast Pitch Rate Calculator</DialogTitle>
        <DialogDescription>
          Calculate the optimal yeast pitch rate for your batch
        </DialogDescription>
      </DialogHeader>

      <div class="space-y-4 py-4">
        <!-- Input Parameters -->
        <div class="grid grid-cols-2 gap-4">
          <div class="space-y-2">
            <Label for="batch-size">Batch Size (L)</Label>
            <Input
              id="batch-size"
              v-model.number="batchSize"
              type="number"
              step="0.1"
              min="1"
            />
          </div>
          <div class="space-y-2">
            <Label for="og">Original Gravity</Label>
            <Input
              id="og"
              v-model.number="og"
              type="number"
              step="0.001"
              min="1.000"
              max="1.200"
            />
          </div>
        </div>

        <div class="space-y-2">
          <Label for="pitch-rate">Pitch Rate (million cells/mL/°P)</Label>
          <Select v-model="selectedPitchRate">
            <SelectTrigger>
              <SelectValue placeholder="Select pitch rate" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="0.35">0.35 - Low (Saisons, some Belgian styles)</SelectItem>
              <SelectItem value="0.5">0.5 - Normal (Standard Ales)</SelectItem>
              <SelectItem value="0.75">0.75 - Higher (Ales, Ale repitch)</SelectItem>
              <SelectItem value="1.0">1.0 - Normal (Lagers)</SelectItem>
              <SelectItem value="1.5">1.5 - High Gravity Lagers</SelectItem>
              <SelectItem value="2.0">2.0 - Very High Gravity</SelectItem>
            </SelectContent>
          </Select>
        </div>

        <div class="space-y-2">
          <Label for="yeast-type">Yeast Type</Label>
          <Select v-model="yeastType">
            <SelectTrigger>
              <SelectValue placeholder="Select yeast type" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="liquid">Liquid Yeast (100B cells/pack)</SelectItem>
              <SelectItem value="liquid_xl">Liquid Yeast XL (200B cells/pack)</SelectItem>
              <SelectItem value="dry">Dry Yeast (200B cells/11.5g pack)</SelectItem>
            </SelectContent>
          </Select>
        </div>

        <!-- Results -->
        <div class="mt-6 p-4 bg-muted rounded-lg space-y-3">
          <h4 class="font-semibold text-card-foreground">Calculated Results</h4>

          <div
            class="grid grid-cols-2 gap-4 text-sm transition-opacity"
            :class="{ 'opacity-50': pitchLoading }"
          >
            <div>
              <span class="text-muted-foreground">Plato:</span>
              <span class="ml-2 font-medium" data-testid="pitch-plato">{{ plato }}°P</span>
            </div>
            <div>
              <span class="text-muted-foreground">Volume:</span>
              <span class="ml-2 font-medium">{{ batchMl }} mL</span>
            </div>
          </div>

          <div
            class="pt-2 border-t border-border transition-opacity"
            :class="{ 'opacity-50': pitchLoading }"
          >
            <div class="flex items-center justify-between">
              <span class="text-muted-foreground">Total Cells Needed:</span>
              <span class="font-bold text-lg text-primary" data-testid="pitch-cells">
                {{ cellsBillion }} billion
              </span>
            </div>
            <CalculatorStatus
              name="pitch"
              class="mt-1"
              :missing="pitchMissing"
              :error="pitchError"
              :stale="!!pitch"
            />
          </div>

          <div
            class="pt-2 border-t border-border transition-opacity"
            :class="{ 'opacity-50': pitchLoading }"
          >
            <div class="flex items-center justify-between">
              <span class="text-muted-foreground">Packs Needed:</span>
              <span class="font-bold text-2xl" :class="packages > 2 ? 'text-warn' : 'text-good'" data-testid="pitch-packs">
                {{ answer ? answer.packages : '-' }}
              </span>
            </div>
            <p v-if="packages > 2" class="text-xs text-warn mt-1">
              Consider making a yeast starter to reduce cost
            </p>
          </div>

          <!-- Starter Recommendation -->
          <div
            v-if="starterMl > 0"
            class="pt-2 border-t border-border transition-opacity"
            :class="{ 'opacity-50': pitchLoading }"
          >
            <div class="text-sm">
              <span class="text-muted-foreground">With 1 pack + starter:</span>
              <span class="ml-2 font-medium text-yeast" data-testid="pitch-starter">
                {{ starterLitres }} L starter recommended
              </span>
            </div>
          </div>
        </div>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="isOpen = false">Close</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { uiLocale } from '@/lib/translate'
import CalculatorStatus from '@/components/tools/CalculatorStatus.vue'
import { useCalculatorRequest } from '@/composables/useCalculatorRequest'
import { formatResult, missingInput } from '@/composables/useCalculators'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'

interface Props {
  initialBatchSize?: number
  initialOG?: number
  yeastName?: string
}

const props = withDefaults(defineProps<Props>(), {
  initialBatchSize: 20,
  initialOG: 1.050,
  yeastName: '',
})

const isOpen = ref(false)
const batchSize = ref(props.initialBatchSize)
const og = ref(props.initialOG)
const selectedPitchRate = ref('0.75')

// Viable cells in a fresh pack of each kind, in billions: what the choice
// means, sent to the backend as the package size. Dry is ~200 billion per
// 11.5 g pack (varies by strain).
const PACK_BILLIONS = { liquid: 100, liquid_xl: 200, dry: 200 } as const
type YeastType = keyof typeof PACK_BILLIONS
const yeastType = ref<YeastType>('liquid')

// Watch for prop changes to update values
watch(() => props.initialBatchSize, (val) => {
  if (val) batchSize.value = val
})
watch(() => props.initialOG, (val) => {
  if (val) og.value = val
})

// Cells needed, and the Plato they were worked out from: the backend's answer
// (#428). This dialog used to carry the pitch-rate formula a third time, with
// its own gravity-to-Plato conversion, so for 20 L at 1.050 it said 185 billion
// where the Tools tab and the API said 188. Nothing is asked while the dialog
// is closed -- it sits on every recipe page -- or while a box is empty.
//
// Packs and the "1 pack + starter" are the backend's too, for the pack size
// chosen below. The dialog used to work them out itself, in cells, with a
// starter loop of its own that disagreed with the API: for 23 L at 1.048 and
// 1.0 it said 1.5 L where the API says 1740 mL.
const pitchMissing = computed(() =>
  missingInput({ 'Batch Size': batchSize.value, 'Original Gravity': og.value })
)
const {
  result: pitch,
  loading: pitchLoading,
  error: pitchError,
} = useCalculatorRequest<{
  cells_needed_billions: number
  packages: number
  starter_size_ml: number
  gravity_plato: number
}>('/api/calculators/yeast-starter', () =>
  !isOpen.value || pitchMissing.value
    ? null
    : {
        og: og.value,
        volume_l: batchSize.value,
        yeast_age_months: 0,
        pitch_rate: parseFloat(selectedPitchRate.value),
        cells_per_package_billions: PACK_BILLIONS[yeastType.value],
      }
)

const plato = computed(() =>
  pitchMissing.value ? '-' : formatResult(pitch.value?.gravity_plato, 1)
)
const batchMl = computed(() =>
  pitchMissing.value ? '-' : (batchSize.value * 1000).toLocaleString(uiLocale())
)

// The answer on screen: none while a box is empty, so a stale one is not shown
// against inputs it was not worked out from.
const answer = computed(() => (pitchMissing.value ? null : pitch.value))

const cellsBillion = computed(() =>
  formatResult(answer.value?.cells_needed_billions, 0)
)

// Whole packs to pitch straight, and the starter that grows one pack to the
// count instead: both the backend's. Zero until there is an answer, so neither
// the "consider a starter" hint nor the starter line shows on an empty panel.
const packages = computed(() => answer.value?.packages ?? 0)
const starterMl = computed(() => answer.value?.starter_size_ml ?? 0)
const starterLitres = computed(() => formatResult(starterMl.value / 1000, 1))
</script>
