<script setup lang="ts">
/**
 * One line above the conditioning chart, shaped like the fermentation page's
 * strip: what the beer is to be kept at, the latest reading typed in, and
 * the carbonation estimate as a keg that fills up. It wraps on a phone.
 *
 * - **Target**: the keg temperature and the regulator pressure that holds
 *   the target carbonation there (psi and bar, the preferred unit first);
 *   for bottles the 18-22 °C they carbonate at, and no pressure.
 * - **Latest**: the newest reading on the chart and how long ago it was
 *   taken. Hand readings only: a hydrometer still reporting from the empty
 *   fermenter says nothing about the keg.
 * - **Carbonation**: `CarbonationBattery`. Without a packaging record there
 *   is nothing to estimate from, and the strip asks for one instead. When
 *   the record lists its kegs the battery has a keg per keg, and takes a
 *   line of its own.
 */
import { computed } from 'vue'
import CarbonationBattery from '@/components/batch/conditioning/CarbonationBattery.vue'
import type { CarbonationEstimate } from '@/composables/fermentationSeries/conditioning'
import { timeAgo, type EstimateFormat } from '@/lib/carbonationEstimate'
import { barToPsi, formatBar, formatPressureFromBar, formatPsi, type PressureUnit } from '@/lib/pressure'

const props = defineProps<{
  estimate: CarbonationEstimate | null
  /** The newest reading on the chart, or null when there is none yet. */
  latest: { timestamp: string; temperature?: number | null; pressure_bar?: number | null } | null
  /** The batch has a packaging record. */
  hasRecord: boolean
  /** The beer is conditioning now (not a finished batch looked back at). */
  current: boolean
  format: EstimateFormat
  pressureFirst: PressureUnit
  /** For "2 h ago"; now by default. */
  now?: number
}>()

const emit = defineEmits<{
  /** The prompt for a packaging record: open the Setup view. */
  'open-setup': []
}>()

const target = computed(() => {
  const t = props.estimate?.target
  if (!t) return null
  const range = t.temperature_range_c
  if (range?.length === 2) {
    // "18–22 °C": the unit once.
    const top = props.format.temperature(range[1])
    return { temperature: `${Math.round(range[0] * 10) / 10}–${top}`, pressure: null }
  }
  return {
    temperature: t.temperature_c == null ? null : props.format.temperature(t.temperature_c),
    pressure: t.pressure_psi == null || t.pressure_psi <= 0 ? null : props.format.pressure(t.pressure_psi),
  }
})

const latestText = computed(() => {
  const r = props.latest
  if (!r) return null
  const parts: string[] = []
  if (r.temperature != null) parts.push(props.format.temperature(r.temperature))
  if (r.pressure_bar != null) {
    const psi = barToPsi(r.pressure_bar)
    parts.push(props.pressureFirst === 'bar' || psi == null ? formatBar(r.pressure_bar) : formatPsi(psi))
  }
  const then = new Date(r.timestamp).getTime()
  const ago = Number.isFinite(then) ? timeAgo(then, props.now ?? Date.now()) : ''
  return { values: parts.join(' · '), ago, both: formatPressureFromBar(r.pressure_bar, props.pressureFirst) }
})
</script>

<template>
  <div
    class="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm"
    data-testid="conditioning-strip"
  >
    <span v-if="target && (target.temperature || target.pressure)" data-testid="strip-target">
      <span class="text-muted-foreground">Target</span>
      {{ [target.temperature, target.pressure].filter(Boolean).join(' · ') }}
    </span>

    <span class="sm:border-l sm:pl-4" data-testid="strip-latest">
      <span class="text-muted-foreground">Latest</span>{{ ' ' }}
      <template v-if="latestText && latestText.values">
        <span class="font-medium tabular-nums" :title="latestText.both ?? undefined">{{
          latestText.values
        }}</span
        ><span v-if="latestText.ago" class="text-muted-foreground">, {{ latestText.ago }}</span>
      </template>
      <span v-else class="italic text-muted-foreground">no reading yet</span>
    </span>

    <!-- Kegs listed one by one: a line of their own under the two above. -->
    <span :class="estimate?.kegs?.length ? 'basis-full min-w-0' : 'sm:border-l sm:pl-4'" data-testid="strip-carbonation">
      <CarbonationBattery
        v-if="estimate?.available"
        :estimate="estimate"
        :format="format"
      />
      <!-- Nothing to estimate from: say what is missing, and where it goes. -->
      <button
        v-else-if="!hasRecord && current"
        type="button"
        class="text-left underline pointer-coarse:min-h-10"
        data-testid="strip-packaging-prompt"
        @click="emit('open-setup')"
      >
        How was it packaged? Record it in Setup to see the carbonation.
      </button>
      <span
        v-else-if="estimate?.reason === 'not_carbonated'"
        class="text-muted-foreground"
        data-testid="strip-not-carbonated"
      >
        Packaged still: no carbonation to follow.
      </span>
      <span v-else class="italic text-muted-foreground" data-testid="strip-no-estimate">
        {{ hasRecord ? 'No carbonation estimate.' : 'How it was packaged is not recorded.' }}
      </span>
    </span>
  </div>
</template>
