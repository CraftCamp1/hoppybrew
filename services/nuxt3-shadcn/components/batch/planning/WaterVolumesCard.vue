<script setup lang="ts">
/**
 * The Water card in the top row of the planning phase (#22): mash, sparge
 * and total water, and the loss parameters they come from.
 *
 * Extracted from BatchPlanningPhase.vue (#66). Presentational: the sums live
 * in `useBatchWaterVolumes`, which the parent owns. Every field is a
 * `v-model`, and each `*-input` event fires on the field's `input`, exactly
 * where the parent's handler used to be bound.
 */
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/components/ui/tooltip'

/** Where each loss figure came from (#457), e.g. "measured over 3 brews". */
interface LossSources {
  grainAbsorption?: { label: string }
  evapRate?: { label: string }
  trubLoss?: { label: string }
}

defineProps<{
  manuallyEdited: boolean
  estimatedFinalVolume: string
  sources?: LossSources
}>()

const mashWater = defineModel<number>('mashWater')
const spargeWater = defineModel<number>('spargeWater')
const totalWater = defineModel<number>('totalWater')
const mashThickness = defineModel<number>('mashThickness')
const grainAbsorption = defineModel<number>('grainAbsorption')
const evapRate = defineModel<number>('evapRate')
const trubLoss = defineModel<number>('trubLoss')

const emit = defineEmits<{
  'mash-water-input': []
  'sparge-water-input': []
  'total-water-input': []
  /** One of the four loss parameters changed. */
  'loss-input': []
  reset: []
}>()
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <div class="flex items-center justify-between">
        <CardTitle class="flex items-center gap-2 text-base">
          <Icon name="mdi:water" class="h-5 w-5 text-cyan-600" />
          Water
        </CardTitle>
        <div class="flex items-center gap-2">
          <TooltipProvider :delay-duration="100">
            <Tooltip>
              <TooltipTrigger asChild>
                <button type="button" class="inline-flex items-center justify-center pointer-coarse:min-h-10 pointer-coarse:min-w-10">
                  <Icon name="mdi:information-outline" class="h-4 w-4 text-muted-foreground cursor-help" />
                </button>
              </TooltipTrigger>
              <TooltipContent side="left" class="max-w-xs">
                <p class="text-xs">Total water &gt; batch size because of grain absorption (~1L/kg), boil evaporation, and equipment losses.</p>
              </TooltipContent>
            </Tooltip>
          </TooltipProvider>
          <Button
            variant="ghost"
            size="sm"
            class="h-6 px-2 text-xs"
            @click="emit('reset')"
            v-if="manuallyEdited"
          >
            <Icon name="mdi:refresh" class="h-3 w-3 mr-1" />
            Reset
          </Button>
        </div>
      </div>
    </CardHeader>
    <CardContent>
      <TooltipProvider :delay-duration="100">
      <div class="space-y-3">
        <!-- Mash Water -->
        <div class="flex items-center justify-between gap-2">
          <span class="text-sm text-muted-foreground flex items-center gap-1">
            Mash Water
            <Tooltip>
              <TooltipTrigger asChild>
                <button type="button" class="relative inline-flex pointer-coarse:after:absolute pointer-coarse:after:-inset-3.5">
                  <Icon name="mdi:help-circle-outline" class="h-3.5 w-3.5 text-muted-foreground/70 cursor-help" />
                </button>
              </TooltipTrigger>
              <TooltipContent>
                <p class="text-xs">Water for mashing = grain weight × mash thickness</p>
              </TooltipContent>
            </Tooltip>
          </span>
          <div class="flex items-center gap-1">
            <Input
              v-model.number="mashWater"
              type="number"
              step="0.5"
              min="0"
              class="h-8 w-24 text-sm text-right [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
              @input="emit('mash-water-input')"
            />
            <span class="text-sm text-muted-foreground w-6 text-right">L</span>
          </div>
        </div>

        <!-- Sparge Water -->
        <div class="flex items-center justify-between gap-2">
          <span class="text-sm text-muted-foreground flex items-center gap-1">
            Sparge Water
            <Tooltip>
              <TooltipTrigger asChild>
                <button type="button" class="relative inline-flex pointer-coarse:after:absolute pointer-coarse:after:-inset-3.5">
                  <Icon name="mdi:help-circle-outline" class="h-3.5 w-3.5 text-muted-foreground/70 cursor-help" />
                </button>
              </TooltipTrigger>
              <TooltipContent>
                <p class="text-xs">Water to rinse sugars from grains after mashing (heat to 78°C)</p>
              </TooltipContent>
            </Tooltip>
          </span>
          <div class="flex items-center gap-1">
            <Input
              v-model.number="spargeWater"
              type="number"
              step="0.5"
              min="0"
              class="h-8 w-24 text-sm text-right [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
              @input="emit('sparge-water-input')"
            />
            <span class="text-sm text-muted-foreground w-6 text-right">L</span>
          </div>
        </div>

        <!-- Total Water -->
        <div class="flex items-center justify-between gap-2 pt-2 border-t">
          <span class="text-sm font-semibold text-cyan-700 dark:text-cyan-400 flex items-center gap-1">
            Total Water
            <Tooltip>
              <TooltipTrigger asChild>
                <button type="button" class="relative inline-flex pointer-coarse:after:absolute pointer-coarse:after:-inset-3.5">
                  <Icon name="mdi:help-circle-outline" class="h-3.5 w-3.5 text-muted-foreground/70 cursor-help" />
                </button>
              </TooltipTrigger>
              <TooltipContent class="max-w-xs">
                <p class="text-xs">Mash + Sparge water. Exceeds batch size due to grain absorption, evaporation, and trub loss.</p>
              </TooltipContent>
            </Tooltip>
          </span>
          <div class="flex items-center gap-1">
            <Input
              v-model.number="totalWater"
              type="number"
              step="0.5"
              min="0"
              class="h-8 w-24 text-sm text-right font-semibold bg-cyan-50/70 dark:bg-cyan-950/30 border-cyan-200 dark:border-cyan-800 [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
              @input="emit('total-water-input')"
            />
            <span class="text-sm font-semibold text-cyan-700 dark:text-cyan-400 w-6 text-right">L</span>
          </div>
        </div>

        <!-- Water Breakdown Info - Editable -->
        <div class="pt-3 border-t space-y-3">
          <div class="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
            <span class="text-sm text-muted-foreground">Mash Thickness</span>
            <div class="ml-auto flex items-center gap-1">
              <Input
                v-model.number="mashThickness"
                type="number"
                step="0.1"
                min="1"
                max="5"
                class="h-8 w-24 text-sm text-right [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                @input="emit('loss-input')"
              />
              <span class="text-sm text-muted-foreground w-10 text-right">L/kg</span>
            </div>
          </div>
          <div class="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
            <span class="flex flex-col">
              <span class="text-sm text-muted-foreground">Grain Absorption</span>
              <span
                v-if="sources?.grainAbsorption"
                class="text-[10px] text-muted-foreground/80 dark:text-muted-foreground"
                data-testid="loss-source-grain-absorption"
              >{{ sources.grainAbsorption.label }}</span>
            </span>
            <div class="ml-auto flex items-center gap-1">
              <Input
                v-model.number="grainAbsorption"
                type="number"
                step="0.1"
                min="0"
                class="h-8 w-24 text-sm text-right [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                @input="emit('loss-input')"
              />
              <span class="text-sm text-muted-foreground w-10 text-right">L/kg</span>
            </div>
          </div>
          <div class="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
            <span class="flex flex-col">
              <span class="text-sm text-muted-foreground flex items-center gap-1">
                Boil Evaporation
                <Tooltip>
                  <TooltipTrigger as-child>
                    <button type="button" class="relative inline-flex pointer-coarse:after:absolute pointer-coarse:after:-inset-3.5">
                      <Icon name="mdi:help-circle-outline" class="h-3.5 w-3.5 text-muted-foreground/70 cursor-help" />
                    </button>
                  </TooltipTrigger>
                  <TooltipContent class="max-w-xs">
                    <p class="text-xs">Per hour, as a share of the pre-boil volume: the same way a brew day measures it.</p>
                  </TooltipContent>
                </Tooltip>
              </span>
              <span
                v-if="sources?.evapRate"
                class="text-[10px] text-muted-foreground/80 dark:text-muted-foreground"
                data-testid="loss-source-evap-rate"
              >{{ sources.evapRate.label }}</span>
            </span>
            <div class="ml-auto flex items-center gap-1">
              <Input
                v-model.number="evapRate"
                type="number"
                step="1"
                min="0"
                max="30"
                class="h-8 w-24 text-sm text-right [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                @input="emit('loss-input')"
              />
              <span class="text-sm text-muted-foreground w-10 text-right">%/hr</span>
            </div>
          </div>
          <div class="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
            <span class="flex flex-col">
              <span class="text-sm text-muted-foreground">Trub/Losses</span>
              <span
                v-if="sources?.trubLoss"
                class="text-[10px] text-muted-foreground/80 dark:text-muted-foreground"
                data-testid="loss-source-trub-loss"
              >{{ sources.trubLoss.label }}</span>
            </span>
            <div class="ml-auto flex items-center gap-1">
              <Input
                v-model.number="trubLoss"
                type="number"
                step="0.5"
                min="0"
                class="h-8 w-24 text-sm text-right [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                @input="emit('loss-input')"
              />
              <span class="text-sm text-muted-foreground w-10 text-right">L</span>
            </div>
          </div>
          <div class="flex justify-between font-medium pt-1 border-t text-sm">
            <span class="text-muted-foreground">→ Final in Fermenter:</span>
            <span class="text-cyan-700 dark:text-cyan-400">~{{ estimatedFinalVolume }}L</span>
          </div>
        </div>
      </div>
      </TooltipProvider>
    </CardContent>
  </Card>
</template>
