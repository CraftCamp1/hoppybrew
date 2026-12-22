<script setup lang="ts">
/**
 * The carbonation "battery" in the conditioning page's header: a small keg
 * (or bottle) that fills from the bottom as the beer takes up CO2, with the
 * estimate beside it -- "≈ 1.6 of 2.5 vol · 64 % · ready ~29 Dec".
 *
 * Nothing measures the CO2 in a keg, so this is an estimate and says so: "≈"
 * before the amount, "~" before the date, and what it is made from in a
 * popover that opens while the glyph is hovered or after a tap (a phone has
 * no hover). Out of the flow, like the fermentation strip's step notes, so
 * opening it moves nothing.
 *
 * When the conditions will not bring the beer to its target (the regulator
 * is set too low, the bottles are too cold), there is no date: the line says
 * where it settles instead, in amber.
 *
 * A packaging record that lists its kegs gets one keg drawn per keg, each
 * filled by its own carbonation: a keg with less beer in it is ahead of a
 * full one. The filling still means carbonation, not beer level, so each
 * line of figures starts with the litres ("2 × 19 L", "9.5 L"); kegs that
 * are equally full share a line.
 */
import { computed, ref, useId } from 'vue'
import CarbonationGlyph from '@/components/batch/conditioning/CarbonationGlyph.vue'
import type { CarbonationEstimate } from '@/composables/fermentationSeries/conditioning'
import {
  carbonationBasis,
  carbonationFill,
  carbonationHeadline,
  carbonationKegGroups,
  sharedKegOutlook,
  type CarbonationHeadline,
  type EstimateFormat,
} from '@/lib/carbonationEstimate'
import { formatVolumes } from '@/lib/carbonationGuide'
import { useBeverageNoun } from '@/composables/useBeverageNoun'

const props = defineProps<{
  estimate: CarbonationEstimate
  /** How a date, a temperature and a pressure are written on this page. */
  format: EstimateFormat
}>()

const uid = useId()
const bottles = computed(() => props.estimate.method === 'bottles')
const fill = computed(() => carbonationFill(props.estimate))
const headline = computed(() => carbonationHeadline(props.estimate, props.format))
const { noun } = useBeverageNoun()
const basis = computed(() => carbonationBasis(props.estimate, props.format, noun.value))

/** The kegs by fill level; empty when the record does not list them. */
const groups = computed(() => carbonationKegGroups(props.estimate, props.format))
/** What every group's outlook says alike ("settles short"), said once. */
const sharedOutlook = computed(() => sharedKegOutlook(groups.value))
const targetText = computed(() =>
  props.estimate.target ? formatVolumes(props.estimate.target.volumes) : ''
)

const pinned = ref(false)
const hovering = ref(false)
const open = computed(() => pinned.value || hovering.value)

const toneOf = (tone: CarbonationHeadline['tone'] | undefined) => {
  switch (tone) {
    case 'ready':
      return 'text-emerald-700 dark:text-emerald-400'
    case 'warn':
      return 'text-amber-700 dark:text-amber-400'
    default:
      return 'text-teal-700 dark:text-teal-400'
  }
}
const toneClass = computed(() => toneOf(headline.value?.tone))
const outlookClass = (tone: CarbonationHeadline['tone'] | undefined) =>
  tone === 'warn' ? 'text-amber-700 dark:text-amber-400' : 'text-muted-foreground'
</script>

<template>
  <span
    v-if="headline"
    class="relative inline-flex max-w-full flex-wrap items-center gap-x-1.5"
    data-testid="carbonation-battery"
    :data-outcome="estimate.outcome"
  >
    <button
      type="button"
      class="inline-flex max-w-full flex-wrap items-center gap-x-3 gap-y-0.5 rounded-md px-1 py-0.5 text-left hover:bg-muted/60 pointer-coarse:min-h-10"
      :aria-expanded="open"
      :aria-describedby="`${uid}-basis`"
      aria-label="Estimated carbonation: what it is based on"
      data-testid="carbonation-battery-button"
      @click="pinned = !pinned"
      @mouseenter="hovering = true"
      @mouseleave="hovering = false"
    >
      <!-- The record lists its kegs: one glyph per keg, one line per fill level. -->
      <template v-if="groups.length">
        <span
          v-for="group in groups"
          :key="group.curve"
          class="inline-flex max-w-full items-center gap-1.5 tabular-nums"
          data-testid="carbonation-keg-group"
          :data-outcome="group.kegs[0]?.outcome"
        >
          <span class="inline-flex shrink-0 items-center gap-0.5" :class="toneOf(group.headline.tone)">
            <CarbonationGlyph
              v-for="keg in group.kegs"
              :key="keg.position"
              :fill="group.fill"
              :label="`Keg ${keg.position}: ${Math.round(group.fill * 100)} % of the target`"
            />
          </span>
          <!-- The figures stay in one piece; on a phone the outlook wraps
               under them, after the comma. -->
          <span class="min-w-0">
            <span class="whitespace-nowrap">
              <span class="font-medium" data-testid="carbonation-keg-litres">{{ group.litres }}</span>
              {{ ' ' }}
              <span data-testid="carbonation-amount">{{ group.amount }}</span>
              <template v-if="group.headline.percent">
                <span class="text-muted-foreground"> · {{ group.headline.percent }}</span>
              </template>
              <span v-if="!sharedOutlook" class="text-muted-foreground">,</span>
            </span>
            <template v-if="!sharedOutlook">
              {{ ' ' }}
              <span :class="outlookClass(group.headline.tone)" data-testid="carbonation-keg-outlook">{{
                group.headline.outlook
              }}</span>
            </template>
          </span>
        </span>
      </template>
      <template v-else>
        <span class="inline-flex items-center gap-1.5">
          <CarbonationGlyph :fill="fill" :bottles="bottles" :class="toneClass" />
          <!-- One piece: on a phone the outlook wraps under it, not the "%". -->
          <span class="whitespace-nowrap tabular-nums">
            <span class="font-medium" data-testid="carbonation-amount">{{ headline.amount }}</span>
            <template v-if="headline.percent">
              <span class="text-muted-foreground"> · {{ headline.percent }}</span>
            </template>
          </span>
        </span>
      </template>
    </button>
    <span
      v-if="!groups.length || sharedOutlook"
      :class="outlookClass(headline.tone)"
      data-testid="carbonation-outlook"
    >{{ groups.length ? sharedOutlook : headline.outlook }}</span>
    <span class="text-xs text-muted-foreground" data-testid="carbonation-estimate-note">{{
      groups.length ? `(estimate, target ${targetText} vol)` : '(estimate)'
    }}</span>
    <!-- Out of the flow: opening it moves nothing. Pointer events off, so it
         never steals the hover from the chart under it. -->
    <span
      v-if="open"
      :id="`${uid}-basis`"
      role="tooltip"
      class="pointer-events-none absolute right-0 top-full z-30 mt-1 w-max max-w-[min(26rem,85vw)] space-y-1 rounded-md border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md sm:left-0 sm:right-auto"
      data-testid="carbonation-basis"
    >
      <span class="block font-medium">Estimated carbonation</span>
      <span v-for="line in basis" :key="line" class="block">{{ line }}</span>
    </span>
  </span>
</template>
