<script setup lang="ts">
import { computed } from 'vue'
import { useColorMode } from '@vueuse/core'
import { waterStatusColor, type WaterStatus } from '@/composables/waterRadarChart'

// Dependency-free SVG radar/star chart for the six water ions (issue #135).
// No chart library: six spokes are cheaper drawn by hand than downloaded.
// No background and no tooltip of its own: the card shows through, in light
// and dark mode alike (#716).

interface IonRange {
  min: number
  max: number
}

interface StyleTarget {
  label?: string
  ions?: Partial<Record<IonKey, IonRange>>
}

type IonKey =
  | 'calcium'
  | 'magnesium'
  | 'sodium'
  | 'chloride'
  | 'sulfate'
  | 'bicarbonate'

const props = withDefaults(
  defineProps<{
    ions: Partial<Record<IonKey, number | string | null>>
    target?: StyleTarget | null
    size?: number
  }>(),
  { target: null, size: 240 }
)

// Per-ion full-scale maxima (ppm). Each axis is normalised independently
// because the ions differ by an order of magnitude (e.g. Mg vs SO4).
const AXES: { key: IonKey; abbr: string; scaleMax: number }[] = [
  { key: 'calcium', abbr: 'Ca²⁺', scaleMax: 200 },
  { key: 'magnesium', abbr: 'Mg²⁺', scaleMax: 60 },
  { key: 'sodium', abbr: 'Na⁺', scaleMax: 200 },
  { key: 'chloride', abbr: 'Cl⁻', scaleMax: 250 },
  { key: 'sulfate', abbr: 'SO₄²⁻', scaleMax: 400 },
  { key: 'bicarbonate', abbr: 'HCO₃⁻', scaleMax: 300 },
]

const PADDING = 48
const radius = computed(() => props.size / 2 - PADDING)
const center = computed(() => props.size / 2)

const num = (v: number | string | null | undefined) => {
  const n = typeof v === 'string' ? parseFloat(v) : v
  return Number.isFinite(n as number) ? (n as number) : 0
}
const clamp01 = (n: number) => Math.max(0, Math.min(1, n))

// Angle for axis i: start at top (-90°) and go clockwise.
const angleDeg = (i: number) => -90 + (360 / AXES.length) * i
const pointAt = (i: number, frac: number) => {
  const rad = (angleDeg(i) * Math.PI) / 180
  const r = clamp01(frac) * radius.value
  return {
    x: center.value + r * Math.cos(rad),
    y: center.value + r * Math.sin(rad),
  }
}
const toPath = (pts: { x: number; y: number }[]) =>
  pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ') + ' Z'

// Labels sit just outside the outer ring. pointAt() clamps the fraction to the
// radius, so use an unclamped radial position here — otherwise labels render on
// top of the chart. Anchor per side so wide labels (SO₄²⁻, HCO₃⁻) point outward.
const LABEL_FACTOR = 1.26
const labelAt = (i: number) => {
  const rad = (angleDeg(i) * Math.PI) / 180
  const r = radius.value * LABEL_FACTOR
  return { x: center.value + r * Math.cos(rad), y: center.value + r * Math.sin(rad) }
}

const axes = computed(() =>
  AXES.map((axis, i) => {
    const value = num(props.ions[axis.key])
    const frac = clamp01(value / axis.scaleMax)
    const range = props.target?.ions?.[axis.key]
    let status: WaterStatus = 'none'
    if (range) {
      if (value < range.min) status = 'under'
      else if (value > range.max) status = 'over'
      else status = 'in'
    }
    const lp = labelAt(i)
    return {
      ...axis,
      value,
      frac,
      range,
      status,
      labelPos: lp,
      labelAnchor:
        Math.abs(lp.x - center.value) < 1 ? 'middle' : lp.x > center.value ? 'start' : 'end',
      point: pointAt(i, frac),
    }
  })
)

// Concentric grid rings at 25/50/75/100% of each axis.
const rings = [0.25, 0.5, 0.75, 1]
const ringPaths = computed(() =>
  rings.map((frac) => toPath(AXES.map((_, i) => pointAt(i, frac))))
)
const spokes = computed(() =>
  AXES.map((_, i) => {
    const p = pointAt(i, 1)
    return { x1: center.value, y1: center.value, x2: p.x, y2: p.y }
  })
)

const profilePath = computed(() =>
  toPath(axes.value.map((a, i) => pointAt(i, a.frac)))
)

// Recommended min/max band: max polygon as outer ring, min polygon punched
// out via the even-odd fill rule.
const bandPath = computed(() => {
  const ions = props.target?.ions
  if (!ions) return ''
  const outer = AXES.map((axis, i) =>
    pointAt(i, num(ions[axis.key]?.max) / axis.scaleMax)
  )
  const inner = AXES.map((axis, i) =>
    pointAt(i, num(ions[axis.key]?.min) / axis.scaleMax)
  )
  return `${toPath(outer)} ${toPath(inner)}`
})

// Readable on the card in the mode it is drawn in (#716).
const colorMode = useColorMode()
const statusColor = (status: WaterStatus) => waterStatusColor(status, colorMode.value === 'dark')
</script>

<template>
  <div class="flex flex-col items-center">
    <svg
      :width="size"
      :height="size"
      :viewBox="`0 0 ${size} ${size}`"
      class="max-w-full h-auto"
      role="img"
      aria-label="Water ion radar chart"
    >
      <!-- grid rings -->
      <path
        v-for="(p, i) in ringPaths"
        :key="`ring-${i}`"
        :d="p"
        fill="none"
        class="stroke-slate-200 dark:stroke-slate-700"
        stroke-width="1"
      />
      <!-- spokes -->
      <line
        v-for="(s, i) in spokes"
        :key="`spoke-${i}`"
        :x1="s.x1"
        :y1="s.y1"
        :x2="s.x2"
        :y2="s.y2"
        class="stroke-slate-200 dark:stroke-slate-700"
        stroke-width="1"
      />
      <!-- recommended range band -->
      <path
        v-if="bandPath"
        :d="bandPath"
        fill="#16a34a"
        fill-opacity="0.14"
        fill-rule="evenodd"
        stroke="#16a34a"
        stroke-opacity="0.35"
        stroke-width="1"
      />
      <!-- profile polygon (the "star"). Amber-500 washes out on a light
           background, so use a darker amber in light mode and the brighter
           amber in dark mode for contrast in both themes (#66/#135 follow-up). -->
      <path
        :d="profilePath"
        class="fill-amber-500/20 stroke-amber-600 dark:fill-amber-400/25 dark:stroke-amber-400"
        stroke-width="2.5"
      />
      <!-- ion vertices coloured by in/under/over -->
      <circle
        v-for="a in axes"
        :key="`pt-${a.key}`"
        :cx="a.point.x"
        :cy="a.point.y"
        r="3.5"
        :fill="statusColor(a.status)"
      />
      <!-- axis labels -->
      <text
        v-for="a in axes"
        :key="`lbl-${a.key}`"
        :x="a.labelPos.x"
        :y="a.labelPos.y"
        :text-anchor="a.labelAnchor"
        dominant-baseline="middle"
        class="text-[11px] font-semibold"
        :fill="statusColor(a.status)"
      >
        {{ a.abbr }}
      </text>
    </svg>

    <!-- legend / out-of-range readout when a target style is selected -->
    <div v-if="target?.ions" class="mt-1 grid grid-cols-3 gap-x-3 gap-y-0.5 text-[11px]">
      <span
        v-for="a in axes"
        :key="`leg-${a.key}`"
        class="flex items-center gap-1"
        :style="{ color: statusColor(a.status) }"
        :title="a.range ? `${a.range.min}–${a.range.max} ppm recommended` : ''"
      >
        <span class="font-medium">{{ a.abbr }}</span>
        <span v-if="a.status === 'over'">↑</span>
        <span v-else-if="a.status === 'under'">↓</span>
        <span v-else-if="a.status === 'in'">✓</span>
      </span>
    </div>
  </div>
</template>
