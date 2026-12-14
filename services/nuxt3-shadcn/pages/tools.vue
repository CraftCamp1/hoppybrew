<script setup lang="ts">
import { reactive } from 'vue'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '~/components/ui/tabs'
import HopScheduleOptimizer from '~/components/tools/HopScheduleOptimizer.vue'
import AbvCalculator from '~/components/tools/AbvCalculator.vue'
import IbuCalculator from '~/components/tools/IbuCalculator.vue'
import ColourCalculator from '~/components/tools/ColourCalculator.vue'
import PrimingSugarCalculator from '~/components/tools/PrimingSugarCalculator.vue'
import StrikeWaterCalculator from '~/components/tools/StrikeWaterCalculator.vue'
import DilutionCalculator from '~/components/tools/DilutionCalculator.vue'
import PitchRateCalculator from '~/components/tools/PitchRateCalculator.vue'
import WaterAdjustmentCalculator from '~/components/tools/WaterAdjustmentCalculator.vue'
import HopDecayCalculator from '~/components/tools/HopDecayCalculator.vue'
// One implementation per calculator (#428).
//
// This page has carried its own copy of the brewing maths three times over:
// an imperial copy until T12 (#401), a metric copy in useCalculators.ts after
// it, and a priming formula that was simply wrong (#398). Each time the
// backend had the same formula behind an endpoint nothing called. Every tab
// here now asks its endpoint, the way the Priming tab has since #398, and
// there is no brewing formula left in this file or in the composable. What
// remains in the browser is the salt bookkeeping on the Water tab, which has
// no backend counterpart (composables/waterSalts.ts).
//
// Imported rather than left to Nuxt's auto-import, matching the other pages
// that call the API, so a plain vitest mount of this page resolves them.
//
// Each tab's state and request live in its own composable and each tab's card
// in its own component under components/tools/ (#66). The composables are
// called here, not in the cards, because Radix unmounts the tabs that are not
// showing: state kept in a card would be lost on every tab switch, and the
// page would stop asking every calculator on load. The page names each
// endpoint, because the shared calculator contract names this page for them.
import { useAbvCalculator } from '@/composables/useAbvCalculator'
import { useHopDecayCalculator } from '@/composables/useHopDecayCalculator'
import { useIbuCalculator } from '@/composables/useIbuCalculator'
import { useColourCalculator } from '@/composables/useColourCalculator'
import { usePrimingSugarCalculator } from '@/composables/usePrimingSugarCalculator'
import { useStrikeWaterCalculator } from '@/composables/useStrikeWaterCalculator'
import { useDilutionCalculator } from '@/composables/useDilutionCalculator'
import { usePitchRateCalculator } from '@/composables/usePitchRateCalculator'
import { useWaterAdjustment } from '@/composables/useWaterAdjustment'

// An emptied number box is not a number (#431).
//
// Every box on this page is `v-model.number`, and an empty one holds `''`
// rather than 0. Each tab therefore asks `missingInput` first: while a box is
// empty the answer is a dash and a line naming the box, and nothing is sent
// (the request body is `null`), instead of a 422 at someone who is mid-edit.
//
// Called in the order the page has always set them up, so the requests on
// load go out in the same order. Each is wrapped in `reactive` so the template
// reads and writes `abvCalc.og` without `.value`.
const abvCalc = reactive(useAbvCalculator('/api/calculators/abv'))
const hopDecay = reactive(useHopDecayCalculator('/api/calculators/hop-decay'))
const ibuCalc = reactive(useIbuCalculator('/api/calculators/ibu'))
const colourCalc = reactive(useColourCalculator('/api/calculators/srm'))
const priming = reactive(usePrimingSugarCalculator('/api/calculators/priming-sugar'))
const strike = reactive(useStrikeWaterCalculator('/api/calculators/strike-water'))
const dilution = reactive(useDilutionCalculator('/api/calculators/dilution'))
const pitch = reactive(usePitchRateCalculator('/api/calculators/yeast-starter'))
const water = reactive(useWaterAdjustment('/api/calculators/water-chemistry'))
</script>

<template>
  <div class="w-full py-6 space-y-6">
    <div class="flex items-center justify-between">
      <div>
        <h1 class="text-3xl font-bold tracking-tight">Brewing Calculators</h1>
        <p class="text-muted-foreground">
          Essential tools for recipe design and brew day
        </p>
      </div>
    </div>

    <Tabs default-value="abv" class="w-full">
      <!-- GitHub #401: ten triggers in four columns is three rows, and the
           shared TabsList was pinned to h-10, so rows two and three were drawn
           over the card below. Three columns on a phone (four rows, every
           label legible and a full-width target at least 40px tall), five on a
           tablet, all ten on one row from lg up, where the desktop layout is
           unchanged. The height comes from the content now: see
           components/ui/tabs/TabsList.vue. -->
      <TabsList
        class="grid w-full h-auto grid-cols-3 sm:grid-cols-5 lg:grid-cols-10 gap-1"
      >
        <TabsTrigger value="abv" class="w-full min-h-10">ABV</TabsTrigger>
        <TabsTrigger value="ibu" class="w-full min-h-10">IBU</TabsTrigger>
        <TabsTrigger value="srm" class="w-full min-h-10">Colour</TabsTrigger>
        <TabsTrigger value="priming" class="w-full min-h-10"
          >Priming</TabsTrigger
        >
        <TabsTrigger value="strike" class="w-full min-h-10"
          >Strike Water</TabsTrigger
        >
        <TabsTrigger value="dilution" class="w-full min-h-10"
          >Dilution</TabsTrigger
        >
        <TabsTrigger value="yeast" class="w-full min-h-10">Yeast</TabsTrigger>
        <TabsTrigger value="water" class="w-full min-h-10"
          >Water Adjust</TabsTrigger
        >
        <TabsTrigger value="hop-schedule" class="w-full min-h-10"
          >Hop Schedule</TabsTrigger
        >
        <TabsTrigger value="hop-decay" class="w-full min-h-10"
          >Hop Decay</TabsTrigger
        >
      </TabsList>

      <!-- ABV Calculator -->
      <TabsContent value="abv">
        <AbvCalculator
          v-model:og="abvCalc.og"
          v-model:fg="abvCalc.fg"
          :abv="abvCalc.abv"
          :loading="abvCalc.abvLoading"
          :missing="abvCalc.abvMissing"
          :error="abvCalc.abvError"
          :stale="!!abvCalc.abvResult"
        />
      </TabsContent>

      <!-- IBU Calculator -->
      <TabsContent value="ibu">
        <IbuCalculator
          v-model:alpha-acid="ibuCalc.alphaAcid"
          v-model:hop-weight="ibuCalc.hopWeight"
          v-model:boil-time="ibuCalc.boilTime"
          v-model:batch-size="ibuCalc.batchSize"
          v-model:boil-gravity="ibuCalc.boilGravity"
          :ibu="ibuCalc.ibu"
          :loading="ibuCalc.ibuLoading"
          :missing="ibuCalc.ibuMissing"
          :error="ibuCalc.ibuError"
          :stale="!!ibuCalc.ibuResult"
        />
      </TabsContent>

      <!-- Colour Calculator (Morey) -->
      <TabsContent value="srm">
        <ColourCalculator
          v-model:grain-color="colourCalc.grainColor"
          v-model:grain-color-unit="colourCalc.grainColorUnit"
          v-model:grain-weight="colourCalc.grainWeight"
          v-model:batch-size-srm="colourCalc.batchSizeSRM"
          :ebc="colourCalc.ebc"
          :srm="colourCalc.srm"
          :srm-color="colourCalc.srmColor"
          :loading="colourCalc.colourLoading"
          :missing="colourCalc.colourMissing"
          :error="colourCalc.colourError"
          :stale="!!colourCalc.colourResult"
        />
      </TabsContent>

      <!-- Priming Sugar Calculator -->
      <TabsContent value="priming">
        <PrimingSugarCalculator
          v-model:batch-volume="priming.batchVolume"
          v-model:desired-co2="priming.desiredCO2"
          v-model:temperature="priming.temperature"
          v-model:sugar-type="priming.sugarType"
          :result="priming.primingSugar"
          :grams="priming.primingGrams"
          :oz="priming.primingOz"
          :note="priming.primingNote"
          :loading="priming.primingLoading"
          :error="priming.primingError"
        />
      </TabsContent>

      <!-- Strike Water Calculator -->
      <TabsContent value="strike">
        <StrikeWaterCalculator
          v-model:grain-temp="strike.grainTemp"
          v-model:target-temp="strike.targetTemp"
          v-model:grain-weight-kg="strike.grainWeightKg"
          v-model:water-to-grain-ratio="strike.waterToGrainRatio"
          :strike-water="strike.strikeWater"
          :loading="strike.strikeLoading"
          :missing="strike.strikeMissing"
          :error="strike.strikeError"
          :stale="!!strike.strikeResult"
        />
      </TabsContent>

      <!-- Dilution Calculator -->
      <TabsContent value="dilution">
        <DilutionCalculator
          v-model:current-gravity="dilution.currentGravity"
          v-model:current-volume="dilution.currentVolume"
          v-model:target-gravity-dilute="dilution.targetGravityDilute"
          :dilution-water="dilution.dilutionWater"
          :impossible="dilution.dilutionImpossible"
          :loading="dilution.dilutionLoading"
          :missing="dilution.dilutionMissing"
          :error="dilution.dilutionError"
          :stale="!!dilution.dilutionResult"
        />
      </TabsContent>

      <!-- Yeast Pitch Rate Calculator -->
      <TabsContent value="yeast">
        <PitchRateCalculator
          v-model:target-gravity="pitch.targetGravity"
          v-model:batch-volume-yeast="pitch.batchVolumeYeast"
          v-model:yeast-type="pitch.yeastType"
          :yeast-cells="pitch.yeastCells"
          :loading="pitch.yeastLoading"
          :missing="pitch.yeastMissing"
          :error="pitch.yeastError"
          :stale="!!pitch.yeastResult"
        />
      </TabsContent>

      <!-- Water Adjustment Calculator -->
      <TabsContent value="water">
        <WaterAdjustmentCalculator
          v-model:source-water="water.sourceWater"
          v-model:target-water="water.targetWater"
          v-model:water-volume="water.waterVolume"
          v-model:mash-grist="water.mashGrist"
          :water-missing="water.waterMissing"
          :water-adjustments="water.waterAdjustments"
          :mash-ph-figure="water.mashPH"
          :mash-ph-result="water.mashPhResult"
          :mash-ph-loading="water.mashPhLoading"
          :mash-ph-error="water.mashPhError"
          :mash-ph-verdict="water.mashPhVerdict"
          @add-malt="water.addMashMalt"
          @remove-malt="water.removeMashMalt"
        />
      </TabsContent>

      <!-- Hop Schedule Optimizer -->
      <TabsContent value="hop-schedule">
        <HopScheduleOptimizer />
      </TabsContent>

      <!-- Hop Alpha-Acid Decay (#42) -->
      <TabsContent value="hop-decay">
        <HopDecayCalculator
          v-model:original-alpha="hopDecay.hopOriginalAlpha"
          v-model:hsi="hopDecay.hopHsi"
          v-model:days-stored="hopDecay.hopDaysStored"
          v-model:storage-temp="hopDecay.hopStorageTemp"
          v-model:recipe-weight="hopDecay.hopRecipeWeight"
          v-model:ref-alpha="hopDecay.hopRefAlpha"
          :current-alpha="hopDecay.hopCurrentAlpha"
          :remaining="hopDecay.hopRemaining"
          :dose="hopDecay.hopDose"
          :loading="hopDecay.hopLoading"
          :missing="hopDecay.hopMissing"
          :error="hopDecay.hopError"
          :stale="!!hopDecay.hopResult"
        />
      </TabsContent>
    </Tabs>
  </div>
</template>
