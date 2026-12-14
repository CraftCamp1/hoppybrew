<script setup lang="ts">
/**
 * A small, single-series line with an optional dashed target, and a hover read-out.
 *
 * One measure per sparkline, on purpose: gravity and temperature have different
 * scales, and two scales in one box is the dual-axis chart nobody can read. A
 * vessel tile therefore shows two of these. The target (the fermentation plan)
 * shares the series' unit and axis, so it may share the box.
 *
 * Plain SVG, no chart library: a tile on a dashboard has to be cheap, the
 * dashboard must not download the chart library (it loads only with the
 * pages that draw a full chart, lib/echarts.ts), and it has to render in a
 * test without one.
 */
import { computed, ref } from 'vue'

export interface SparkPoint {
  time: number
  value: number | null
  target?: number | null
}

const props = withDefaults(
  defineProps<{
    points: SparkPoint[]
    /** Accessible name, e.g. "Gravity, last 48 hours". */
    label: string
    /** Tailwind text classes carrying the line colour (stroke = currentColor). */
    colorClass?: string
    decimals?: number
    unit?: string
    height?: number
  }>(),
  { colorClass: 'text-[#257de0] dark:text-[#338ced]', decimals: 1, unit: '', height: 40 }
)

const WIDTH = 160
const PAD = 3

const values = computed(() =>
  props.points.filter((p) => p.value != null).map((p) => p.value as number)
)
const targets = computed(() =>
  props.points.filter((p) => p.target != null).map((p) => p.target as number)
)

const domain = computed(() => {
  const all = [...values.value, ...targets.value]
  if (!all.length) return null
  let min = Math.min(...all)
  let max = Math.max(...all)
  if (max - min < 1e-9) {
    min -= 0.5
    max += 0.5
  }
  const times = props.points.map((p) => p.time)
  return { min, max, t0: Math.min(...times), t1: Math.max(...times) }
})

const x = (t: number) => {
  const d = domain.value!
  return d.t1 === d.t0 ? WIDTH / 2 : PAD + ((t - d.t0) / (d.t1 - d.t0)) * (WIDTH - 2 * PAD)
}
const y = (v: number) => {
  const d = domain.value!
  return PAD + (1 - (v - d.min) / (d.max - d.min)) * (props.height - 2 * PAD)
}

/** A path that breaks at missing values instead of bridging them. */
function pathFor(key: 'value' | 'target'): string {
  if (!domain.value) return ''
  let d = ''
  let pen = false
  for (const p of props.points) {
    const v = p[key]
    if (v == null) {
      pen = false
      continue
    }
    d += `${pen ? 'L' : 'M'}${x(p.time).toFixed(1)},${y(v).toFixed(1)}`
    pen = true
  }
  return d
}

const line = computed(() => pathFor('value'))
const targetLine = computed(() => pathFor('target'))
const last = computed(() => {
  for (let i = props.points.length - 1; i >= 0; i--) {
    if (props.points[i].value != null) return props.points[i]
  }
  return null
})

const hover = ref<SparkPoint | null>(null)
function onMove(event: PointerEvent) {
  const svg = event.currentTarget as SVGSVGElement
  const box = svg.getBoundingClientRect()
  if (!box.width || !domain.value) return
  const t =
    domain.value.t0 +
    ((event.clientX - box.left) / box.width) * (domain.value.t1 - domain.value.t0)
  let best: SparkPoint | null = null
  for (const p of props.points) {
    if (p.value == null) continue
    if (!best || Math.abs(p.time - t) < Math.abs(best.time - t)) best = p
  }
  hover.value = best
}

/**
 * The read-out sits inside the sparkline's own box, on the side away from the
 * hovered point, so it covers neither that point nor the text above the
 * sparkline (#695: above the box, it hid that text once it wrapped).
 */
const readoutSide = computed(() =>
  hover.value && domain.value && x(hover.value.time) > WIDTH / 2 ? 'left' : 'right'
)

const fmt = (v: number | null | undefined) =>
  v == null ? '—' : `${v.toFixed(props.decimals)}${props.unit}`
const fmtTime = (t: number) =>
  new Date(t).toLocaleString(undefined, { weekday: 'short', hour: '2-digit', minute: '2-digit' })
</script>

<template>
  <div class="relative" data-testid="sparkline">
    <svg
      v-if="domain && values.length"
      :viewBox="`0 0 ${WIDTH} ${height}`"
      preserveAspectRatio="none"
      class="block w-full overflow-visible touch-pan-y"
      :style="{ height: `${height}px` }"
      role="img"
      :aria-label="`${label}: latest ${fmt(last?.value)}`"
      @pointermove="onMove"
      @pointerleave="hover = null"
    >
      <path
        v-if="targetLine"
        :d="targetLine"
        fill="none"
        class="text-[#666666] dark:text-[#9c9c9c]"
        stroke="currentColor"
        stroke-width="1"
        stroke-dasharray="3 3"
        vector-effect="non-scaling-stroke"
      />
      <path
        :d="line"
        fill="none"
        :class="colorClass"
        stroke="currentColor"
        stroke-width="2"
        stroke-linejoin="round"
        stroke-linecap="round"
        vector-effect="non-scaling-stroke"
      />
      <circle
        v-if="last"
        :cx="x(last.time)"
        :cy="y(last.value as number)"
        r="2.5"
        :class="colorClass"
        fill="currentColor"
      />
      <line
        v-if="hover"
        :x1="x(hover.time)"
        :x2="x(hover.time)"
        y1="0"
        :y2="height"
        class="text-[#c2c2c2] dark:text-[#474747]"
        stroke="currentColor"
        stroke-width="1"
        vector-effect="non-scaling-stroke"
      />
    </svg>
    <p v-else class="text-xs text-muted-foreground" :style="{ height: `${height}px` }">
      No readings in the last 48 h
    </p>
    <div
      v-if="hover"
      data-testid="sparkline-readout"
      :data-side="readoutSide"
      class="pointer-events-none absolute top-0 max-w-full rounded border bg-popover px-1.5 py-0.5 text-[11px] leading-tight text-popover-foreground shadow-sm"
      :class="readoutSide === 'left' ? 'left-0' : 'right-0'"
    >
      {{ fmtTime(hover.time) }} · {{ fmt(hover.value) }}
      <span v-if="hover.target != null" class="text-muted-foreground">(target {{ fmt(hover.target) }})</span>
    </div>
  </div>
</template>
