<script setup lang="ts">
/**
 * Equipment profile summary card for the batch planning phase (#21).
 *
 * Presentational: shows the selected equipment's key figures (capacity,
 * efficiency, losses), or an empty state. Extracted from the oversized
 * BatchPlanningPhase.vue (#66); emits `edit` when the user wants to open the
 * equipment selection dialog (which the parent owns).
 *
 * The loss figures are the ones the water plan uses, and the efficiency
 * follows the same rule (#457): measured on brews with this pot first, then
 * a typed value above 0, then a
 * default -- each with its source beside it, so a default is never mistaken
 * for a description of the pot. A typed 0 used to show as "10%/hr" here with
 * nothing to say it was made up.
 *
 * Under the efficiency, the recipe's OG at its own planned efficiency, as the
 * recipe has it, and -- once a brew on this pot has measured its brewhouse
 * efficiency -- the OG that efficiency would give (#457). Nothing about the
 * recipe changes; the second line is there to read, not to apply.
 */
import { computed } from 'vue'
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
} from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/components/ui/tooltip'
import type { EquipmentMeasured } from '@/composables/brewVolumes'
import {
  lossSourceLabel,
  measuredOgHint,
  planningLosses,
  type PlannedOgBasis,
} from '@/composables/useBatchEquipmentSelection'

interface Equipment {
  name?: string
  // What the vessel holds (#451). The card said "Max Capacity" over
  // `batch_size` all along -- which was never a capacity, it was whatever
  // batch the recipe this copy came from happened to be written for.
  max_volume?: number | null
  brewhouse_efficiency?: number | null
  evap_rate?: number | null
  trub_chiller_loss?: number | null
  measured_from_brews?: EquipmentMeasured | null
}

const props = defineProps<{
  equipment: Equipment | null
  /**
   * The batch's `planned_og_basis` (#457): the recipe's own OG and
   * efficiency, shown as they are, and what the backend worked out about
   * how that OG splits. Beside it, the OG at the efficiency this pot
   * measured, once a brew on it has.
   */
  plannedOg?: PlannedOgBasis | null
  /** A viewer: the pot is shown, not changed (#628). */
  readOnly?: boolean
}>()

const losses = computed(() => planningLosses(props.equipment))
const recipeOg = computed(() => {
  const og = props.plannedOg?.og
  return og != null && Number.isFinite(og) && og > 1 ? og : null
})
const ogHint = computed(() => measuredOgHint(props.plannedOg, props.equipment))

/** Whole numbers as they are, anything else to at most two decimals. */
function show(value: number): string {
  return String(Number(value.toFixed(2)))
}
defineEmits<{ (e: 'edit'): void }>()
</script>

<template>
  <Card>
    <CardHeader class="pb-3">
      <div class="flex items-center justify-between">
        <CardTitle class="flex items-center gap-2 text-base">
          <Icon name="mdi:kettle" class="h-5 w-5 text-stage-brewing" />
          Equipment
        </CardTitle>
        <Button v-if="!readOnly" variant="ghost" size="sm" @click="$emit('edit')">
          <Icon name="mdi:pencil" class="h-4 w-4" />
        </Button>
      </div>
    </CardHeader>
    <CardContent>
      <div v-if="equipment" class="space-y-2">
        <TooltipProvider :delay-duration="100">
          <div class="flex justify-between py-1 border-b border-dashed">
            <span class="text-sm text-muted-foreground">System</span>
            <span class="text-sm font-medium">{{ equipment.name }}</span>
          </div>
          <div class="flex justify-between py-1 border-b border-dashed">
            <span class="text-sm text-muted-foreground flex items-center gap-1">
              Max Capacity
              <Tooltip>
                <TooltipTrigger as-child>
                  <button type="button" class="inline-flex">
                    <Icon name="mdi:help-circle-outline" class="h-3.5 w-3.5 text-muted-foreground/70 cursor-help" />
                  </button>
                </TooltipTrigger>
                <TooltipContent>
                  <p class="text-xs">How much this vessel holds. The batch size you brew is set on the recipe.</p>
                </TooltipContent>
              </Tooltip>
            </span>
            <span class="text-sm font-medium">
              {{ equipment.max_volume == null ? 'Not set' : `${equipment.max_volume} L` }}
            </span>
          </div>
          <div class="flex justify-between py-1 border-b border-dashed">
            <span class="text-sm text-muted-foreground flex items-center gap-1">
              Brewhouse Eff.
              <Tooltip>
                <TooltipTrigger as-child>
                  <button type="button" class="inline-flex">
                    <Icon name="mdi:help-circle-outline" class="h-3.5 w-3.5 text-muted-foreground/70 cursor-help" />
                  </button>
                </TooltipTrigger>
                <TooltipContent>
                  <p class="text-xs">Overall efficiency from grain to fermenter (typically 65-80%)</p>
                </TooltipContent>
              </Tooltip>
            </span>
            <span class="text-sm font-medium text-right">
              {{ show(losses.brewhouseEfficiency.value) }}%
              <span class="block text-[10px] font-normal text-muted-foreground" data-testid="source-brewhouse-efficiency">{{ lossSourceLabel(losses.brewhouseEfficiency) }}</span>
            </span>
          </div>
          <!--
            The recipe's OG at its own planned efficiency, unchanged, and
            beside it the OG at the efficiency this pot measured (#457). Only
            a measured efficiency gets that second line: a typed or default
            one is no more a measurement than the recipe's own.
          -->
          <div v-if="recipeOg" class="flex justify-between gap-2 py-1 border-b border-dashed" data-testid="planned-og">
            <span class="text-sm text-muted-foreground">Recipe OG</span>
            <span class="text-sm font-medium text-right">
              {{ recipeOg.toFixed(3) }}<template v-if="plannedOg?.efficiency_pct != null">
                <span class="font-normal text-muted-foreground"> at {{ show(plannedOg.efficiency_pct) }}% planned</span>
              </template>
              <template v-if="ogHint">
                <span class="block text-xs font-normal" data-testid="og-at-measured">
                  At your measured {{ show(ogHint.efficiency.value) }}%: OG {{ ogHint.og.toFixed(3) }}
                </span>
                <span class="block text-[10px] font-normal text-muted-foreground" data-testid="source-og-at-measured">{{ lossSourceLabel(ogHint.efficiency) }}</span>
              </template>
            </span>
          </div>
          <div class="flex justify-between py-1 border-b border-dashed">
            <span class="text-sm text-muted-foreground flex items-center gap-1">
              Evaporation Rate
              <Tooltip>
                <TooltipTrigger as-child>
                  <button type="button" class="inline-flex">
                    <Icon name="mdi:help-circle-outline" class="h-3.5 w-3.5 text-muted-foreground/70 cursor-help" />
                  </button>
                </TooltipTrigger>
                <TooltipContent>
                  <p class="text-xs">Share of the pre-boil volume boiled off per hour</p>
                </TooltipContent>
              </Tooltip>
            </span>
            <span class="text-sm font-medium text-right">
              {{ show(losses.evapRate.value) }}%/hr
              <span class="block text-[10px] font-normal text-muted-foreground" data-testid="source-evap-rate">{{ lossSourceLabel(losses.evapRate) }}</span>
            </span>
          </div>
          <div class="flex justify-between py-1">
            <span class="text-sm text-muted-foreground flex items-center gap-1">
              Trub/Chiller Loss
              <Tooltip>
                <TooltipTrigger as-child>
                  <button type="button" class="inline-flex">
                    <Icon name="mdi:help-circle-outline" class="h-3.5 w-3.5 text-muted-foreground/70 cursor-help" />
                  </button>
                </TooltipTrigger>
                <TooltipContent>
                  <p class="text-xs">Volume lost to trub sediment and cooling equipment</p>
                </TooltipContent>
              </Tooltip>
            </span>
            <span class="text-sm font-medium text-right">
              {{ show(losses.trubLoss.value) }}L
              <span class="block text-[10px] font-normal text-muted-foreground" data-testid="source-trub-loss">{{ lossSourceLabel(losses.trubLoss) }}</span>
            </span>
          </div>
        </TooltipProvider>
        <!--
          The way to change the equipment on a phone.

          The header pencil is the only other one, and on a 390px screen the
          planning page's top row renders 476px wide inside a 358px track that
          an ancestor clips with `overflow-x-clip` -- measured on the preview,
          2026-10-25 -- so the pencil lands at x=450 and cannot be tapped at
          all. That went unnoticed while the restore was broken, because the
          card always fell back to the empty state below, whose button is
          centred and therefore still on screen. Fixing the restore made this
          the only state a brewer with equipment ever sees, so it needs its own
          way back in: full width, left-anchored, a real touch target (#303).

          The overflow itself is a separate, pre-existing layout bug -- it clips
          the Style and Water cards in the same row -- and is filed on its own.
        -->
        <Button
          v-if="!readOnly"
          variant="outline"
          size="sm"
          class="w-full mt-3"
          @click="$emit('edit')"
        >
          <Icon name="mdi:pencil" class="mr-2 h-4 w-4" />
          Change Equipment
        </Button>
      </div>
      <div v-else class="text-center py-4">
        <Icon name="mdi:kettle-outline" class="h-10 w-10 mx-auto mb-2 text-muted-foreground/50" />
        <p class="text-sm text-muted-foreground mb-3">No equipment selected</p>
        <Button v-if="!readOnly" variant="outline" size="sm" @click="$emit('edit')">
          <Icon name="mdi:plus" class="mr-2 h-4 w-4" />
          Select Equipment
        </Button>
      </div>
    </CardContent>
  </Card>
</template>
