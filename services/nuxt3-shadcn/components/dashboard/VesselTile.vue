<script setup lang="ts">
/**
 * One fermenter, live: the beer, where it is in its plan, and whether it is on plan.
 *
 * Batch 34 (7 Dec 2026) runs in two FermZillas with an iSpindel in each, so the
 * dashboard shows one tile per hydrometer, not per batch. Presentational: the
 * numbers arrive computed from `GET /dashboard/summary`.
 */
import { computed } from 'vue'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import Sparkline from '@/components/dashboard/Sparkline.vue'
import type { DashboardVessel } from '@/composables/useDashboardSummary'
import { usePressureUnit } from '@/composables/usePressureUnit'
import { formatPressureFromBar } from '~/lib/pressure'
import { formatShortDate } from '@/lib/dates'
import { tx } from '@/lib/translate'

const props = defineProps<{ vessel: DashboardVessel; now?: number; colorIndex?: number }>()

// The fermentation chart's per-fermenter colours (SOURCE_COLORS in
// useFermentationSeries), spelled out as literal classes so Tailwind keeps them.
// The line colour itself, not `text-malt`, which is the shade for words.
// Gravity takes the vessel's colour; temperature is the colour of temperature
// everywhere, so the two lines of a tile are told apart at a glance.
const SLOT_CLASSES = [
  'text-[hsl(var(--malt))]',
  'text-[hsl(var(--water))]',
  'text-[hsl(var(--hop))]',
]
const slot = computed(() => Math.min(props.colorIndex ?? 0, SLOT_CLASSES.length - 1))
const lineClass = computed(() => SLOT_CLASSES[slot.value])
const gravityClass = computed(() => ['text-malt', 'text-water', 'text-hop'][slot.value])

const v = computed(() => props.vessel)
// The last gauge reading in psi and bar, the preferred unit first.
const pressureFirst = usePressureUnit()
const nowMs = computed(() => props.now ?? Date.now())

const stepLine = computed(() => {
  const step = v.value.step
  if (step) {
    const day = step.day && step.days ? tx(' · day {0} of {1}', [step.day, step.days]) : ''
    const ramp = step.phase === 'ramp' ? ' (ramping)' : ''
    return `${tx(step.name ?? 'Step')}${day}${ramp}`
  }
  if (v.value.plan_status === 'not_started') return tx('Plan not started — set the pitch time')
  if (v.value.plan_status === 'complete') return tx('Plan complete')
  return tx('No fermentation plan')
})

const deltaClass = computed(() => {
  const d = v.value.temperature_delta_c
  if (d == null) return 'text-muted-foreground'
  const a = Math.abs(d)
  if (a > 3) return 'text-bad'
  if (a > 1) return 'text-warn'
  return 'text-good'
})

const deltaText = computed(() => {
  const d = v.value.temperature_delta_c
  if (d == null) return null
  if (Math.abs(d) <= 1) return tx('on plan')
  return tx('{0}{1} °C vs plan', [d > 0 ? '+' : '−', Math.abs(d).toFixed(1)])
})

const gravityPoints = computed(() =>
  v.value.series.map((p) => ({ time: Date.parse(p.time), value: p.gravity }))
)
const temperaturePoints = computed(() =>
  v.value.series.map((p) => ({
    time: Date.parse(p.time),
    value: p.temperature,
    target: p.target_temperature_c,
  }))
)

function ago(iso: string | null): string {
  if (!iso) return 'never'
  const minutes = Math.max(0, Math.round((nowMs.value - Date.parse(iso)) / 60000))
  if (minutes < 120) return tx('{0} min ago', [minutes])
  const hours = Math.round(minutes / 60)
  return hours < 48 ? tx('{0} h ago', [hours]) : tx('{0} days ago', [Math.round(hours / 24)])
}

const fmt = (value: number | null, digits: number, unit = '') =>
  value == null ? '—' : `${value.toFixed(digits)}${unit}`

/**
 * "N% of the sugar gone". A reading at or a hair above the OG (sensor noise,
 * or a hydrometer that reads high) gave "-0%"; nothing can have gone below
 * zero, so it reads "No drop yet" until the gravity is really below the OG.
 */
const attenuationText = computed(() => {
  const pct = v.value.attenuation_pct
  if (pct == null) return null
  const whole = Math.round(pct)
  return whole <= 0 ? tx('No drop yet') : tx('{0}% of the sugar gone', [whole])
})

/** "Next: Free rise / clean-up · 11 Dec". */
const nextStepText = computed(() => {
  const step = v.value.next_step
  if (!step?.name) return null
  if (!step.starts_at) return tx('Next: {0}', [tx(step.name)])
  const day = formatShortDate(step.starts_at)
  return tx('Next: {0} · {1}', [tx(step.name), day])
})
</script>

<template>
  <Card data-testid="vessel-tile">
    <CardHeader class="pb-2">
      <div class="flex items-start justify-between gap-2">
        <div class="min-w-0">
          <CardTitle class="truncate text-ha-base">
            <NuxtLink :to="`/batches/${v.batch_id}`" class="hover:underline">
              {{ v.batch_name }}
            </NuxtLink>
          </CardTitle>
          <p class="truncate text-xs text-muted-foreground">{{ v.device_name }}</p>
        </div>
        <span
          v-if="v.quiet"
          class="inline-flex shrink-0 items-center gap-1 rounded-full border border-warn/50 px-2 py-0.5 text-xs text-warn"
        >
          <Icon name="mdi:alert" class="h-3 w-3" /> Not reporting
        </span>
      </div>
      <p class="text-sm" data-testid="vessel-step">{{ stepLine }}</p>
    </CardHeader>
    <CardContent class="grid gap-3">
      <div class="grid grid-cols-2 gap-3">
        <div>
          <p class="text-xs text-muted-foreground">Gravity</p>
          <p class="text-2xl font-semibold tabular-nums" :class="gravityClass" data-testid="vessel-gravity">
            {{ fmt(v.gravity, 3) }}
          </p>
          <p class="text-xs text-muted-foreground">
            <template v-if="v.attenuation_pct != null">
              {{ attenuationText }} · {{ fmt(v.abv_pct, 1, '%') }} ABV
            </template>
            <template v-else-if="v.og == null">No OG recorded</template>
            <template v-else>OG {{ v.og.toFixed(3) }}</template>
          </p>
        </div>
        <div>
          <p class="text-xs text-muted-foreground">Temperature</p>
          <p class="text-2xl font-semibold tabular-nums text-temperature" data-testid="vessel-temperature">
            {{ fmt(v.temperature_c, 1, ' °C') }}
          </p>
          <p class="text-xs" :class="deltaClass" data-testid="vessel-delta">
            <template v-if="v.target_temperature_c != null">
              target {{ v.target_temperature_c.toFixed(1) }} °C<template v-if="deltaText"> · {{ deltaText }}</template>
            </template>
            <template v-else>no target</template>
          </p>
        </div>
      </div>
      <div class="grid grid-cols-2 gap-3">
        <Sparkline
          :points="gravityPoints"
          label="Gravity, last 48 hours"
          :decimals="3"
          :color-class="lineClass"
        />
        <Sparkline
          :points="temperaturePoints"
          label="Temperature, last 48 hours"
          :decimals="1"
          unit=" °C"
          color-class="text-[hsl(var(--temperature))]"
        />
      </div>
      <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-xs text-muted-foreground">
        <span v-if="nextStepText" data-testid="vessel-next">{{ nextStepText }}</span>
        <span class="inline-flex items-center gap-2">
          <span v-if="v.pressure_bar != null" data-testid="vessel-pressure">{{ formatPressureFromBar(v.pressure_bar, pressureFirst) }}</span>
          <span v-if="v.battery_v != null" :class="v.battery_low ? 'text-warn' : ''">
            Battery {{ v.battery_v.toFixed(2) }} V
          </span>
          <span>Seen {{ ago(v.last_seen_at) }}</span>
        </span>
      </div>
    </CardContent>
  </Card>
</template>
