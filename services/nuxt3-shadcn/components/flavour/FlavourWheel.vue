<script setup lang="ts">
/**
 * The flavour wheel: where a flavour comes from in the middle, then its
 * group, then the flavour. Our own drawing in SVG; `lib/flavours/wheel.ts`
 * has the geometry and `lib/flavours/palette.ts` the colours.
 *
 * - **Tap a source or a group** and that source fills the circle; the middle
 *   (or Escape) goes back. **Tap a flavour** and the page opens its card.
 * - A name is only drawn where it fits at a readable size, so what shows
 *   depends on the width. On a phone only the sources have names until you
 *   zoom, and a tap there zooms instead of guessing which flavour was meant.
 * - **Keyboard**: one tab stop. Left and right move round the ring, up and
 *   down change ring, Enter opens, Escape zooms out.
 *
 * The list view shows the same flavours; nothing is only in the wheel.
 *
 * With `expected` it is the wheel of one beer: the flavours to expect are lit,
 * further out for a stronger one, the rest is faded, and a dot marks what was
 * tasted. Without it, nothing of that is drawn. `original` outlines a second
 * beer over it: the one this is a version of.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { FLAVOUR_SOURCES, VERDICTS, flavourByKey } from '@/lib/flavours'
import { STRENGTHS, STRENGTH_LABEL, strengthLevel } from '@/lib/flavours/expected/strength'
import type { FlavourStrength } from '@/lib/flavours/expected/types'
import { fadedFill, inkOn, inkOverLit, litFill, segmentFill } from '@/lib/flavours/palette'
import { HALF, LINE_HEIGHT, OUTER, WHEEL_NODES, anglesFor, arcPath, fontPixels, labelFor, litOuter, mixAngles, pointAt, ringsFor, splitName, type Angles, type WheelNode, type WheelRing } from '@/lib/flavours/wheel'
import { useDarkMode } from '@/composables/useDarkMode'
import { tx } from '@/lib/translate'
import { plural } from '@/lib/plural'

const props = defineProps<{
  /** The flavour whose card is open. */
  selected?: string | null
  /** Light these flavours, each by its strength, and fade the rest. */
  expected?: Readonly<Record<string, FlavourStrength>> | null
  /** Flavours to mark as tasted. Read only with `expected`. */
  tasted?: readonly string[] | null
  /** The flavours of the beer this one is made from. Read only with `expected`. */
  original?: Readonly<Record<string, FlavourStrength>> | null
}>()
const emit = defineEmits<{ select: [key: string] }>()
/** The source that fills the circle, or null for the whole wheel. */
const zoom = defineModel<string | null>('zoom', { default: null })

const { isDark } = useDarkMode()

// --- Size -------------------------------------------------------------------

const box = ref<HTMLElement | null>(null)
const width = ref(640)
let observer: ResizeObserver | undefined
onMounted(() => {
  if (!box.value) return
  width.value = box.value.clientWidth || width.value
  if (typeof ResizeObserver === 'undefined') return
  observer = new ResizeObserver(([entry]) => {
    if (entry.contentRect.width) width.value = entry.contentRect.width
  })
  observer.observe(box.value)
})
/** `px` on the screen, in SVG units. */
const units = (px: number) => (px * HALF * 2) / width.value
/** Too small to name the flavours before zooming: a phone. */
const compact = computed(() => width.value < 480)

// --- Zoom -------------------------------------------------------------------

const angles = ref(anglesFor(zoom.value))
/** 0 is the whole wheel, 1 is zoomed in: the middle grows and the source ring goes. */
const depth = ref(zoom.value ? 1 : 0)
let frame = 0

const calm = () =>
  typeof window.matchMedia !== 'function' || window.matchMedia('(prefers-reduced-motion: reduce)').matches

watch(zoom, (key) => {
  const from = angles.value
  const to = anglesFor(key)
  const startDepth = depth.value
  const endDepth = key ? 1 : 0
  cancelAnimationFrame(frame)
  if (calm()) {
    angles.value = to
    depth.value = endDepth
    return
  }
  const began = performance.now()
  const step = (now: number) => {
    const t = Math.min(1, Math.max(0, (now - began) / 420))
    const eased = t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2
    angles.value = mixAngles(from, to, eased)
    depth.value = startDepth + (endDepth - startDepth) * eased
    if (t < 1) frame = requestAnimationFrame(step)
  }
  frame = requestAnimationFrame(step)
})
onBeforeUnmount(() => {
  cancelAnimationFrame(frame)
  observer?.disconnect()
})

const rings = computed(() => ringsFor(depth.value, compact.value))
const middle = computed(() => rings.value.source[0])
const zoomedSource = computed(() => FLAVOUR_SOURCES.find((source) => source.key === zoom.value) ?? null)

// --- Segments ---------------------------------------------------------------

interface Segment {
  node: WheelNode
  path: string
  fill: string
  ink: string
  label: ReturnType<typeof labelFor>
  fontSize: number
  selected: boolean
  mark: { x: number; y: number; angle: number } | null
  /** The lit part of an expected flavour. */
  lit: { path: string; fill: string } | null
  /** The outline of the same flavour in the original. */
  was: string | null
  faded: boolean
  tasted: { x: number; y: number } | null
}

/** The flavours under a segment of the inner rings, itself for a flavour. */
const under = (node: WheelNode) =>
  WHEEL_NODES.filter((other) => other.ring === 'flavour' && other.start >= node.start - 1e-9 && other.end <= node.end + 1e-9)
const isTasted = (key: string) => !!props.expected && !!props.tasted?.includes(key)

/** What a screen reader says, and the tooltip's lines. */
function describe(node: WheelNode): { name: string; line: string; verdict: string } {
  if (node.ring === 'flavour') {
    const flavour = flavourByKey(node.key)
    if (props.expected) {
      const strength = props.expected[node.key]
      const word = (one: FlavourStrength | undefined) => (one ? STRENGTH_LABEL[one].toLowerCase() : tx('not expected'))
      if (props.original) return { name: node.name, line: flavour?.like ?? '', verdict: tx('Yours: {0}. Original: {1}', [word(strength), word(props.original[node.key])]) }
      const said = strength ? tx('Expected: {0}', [word(strength)]) : tx('Not expected')
      return { name: node.name, line: flavour?.like ?? '', verdict: isTasted(node.key) ? tx('{0}. You tasted it', [said]) : said }
    }
    return { name: node.name, line: flavour?.like ?? '', verdict: node.verdict ? VERDICTS[node.verdict].label : '' }
  }
  const source = FLAVOUR_SOURCES.find((entry) => entry.key === node.sourceKey)
  const flavours = under(node)
  const count = flavours.length
  if (props.expected) {
    const lit = flavours.filter((flavour) => props.expected?.[flavour.key]).length
    return { name: node.name, line: node.ring === 'source' ? source?.about ?? '' : '', verdict: tx('{0} of {1} expected', [lit || tx('None'), count]) }
  }
  return { name: node.name, line: node.ring === 'source' ? source?.about ?? '' : '', verdict: plural(count, 'flavour') }
}

const segments = computed<Segment[]>(() =>
  WHEEL_NODES.flatMap((node) => {
    const at = angles.value.get(node.id) as Angles
    const [inner, outer] = rings.value[node.ring]
    // On the way back the source ring is there from the start: it takes the focus.
    if ((zoom.value && outer - inner < 2) || at.end - at.start < 0.0005) return []
    const selected = node.ring === 'flavour' && node.key === props.selected
    const strength = node.ring === 'flavour' ? props.expected?.[node.key] : undefined
    const before = node.ring === 'flavour' && props.expected ? props.original?.[node.key] : undefined
    const faded = !!props.expected && (node.ring === 'flavour' ? !strength : !under(node).some((flavour) => props.expected?.[flavour.key]))
    // A lit flavour is lit from the inside out over a faded segment.
    const base = !!props.expected && (faded || node.ring === 'flavour')
    const fill = base ? fadedFill(node.sourceKey, isDark.value) : segmentFill(node.sourceKey, selected ? 'source' : node.ring, node.groupIndex, isDark.value)
    const pixels = fontPixels(node.ring, zoom.value !== null, compact.value)
    const fontSize = units(pixels ?? 0)
    const spot = pointAt((at.start + at.end) / 2, OUTER + 11)
    return [
      {
        node,
        path: arcPath(at, inner, outer),
        fill,
        ink: base ? inkOverLit(isDark.value) : inkOn(fill),
        lit: strength ? { path: arcPath(at, inner, litOuter(inner, outer, strengthLevel(strength))), fill: litFill(node.sourceKey, isDark.value) } : null,
        was: before ? arcPath(at, inner, litOuter(inner, outer, strengthLevel(before))) : null,
        faded,
        tasted: node.ring === 'flavour' && isTasted(node.key) ? spot : null,
        // Names while the wheel turns would jump about; they come back after.
        label: pixels && (depth.value === 0 || depth.value === 1) ? labelFor(node.name, at, inner, outer, fontSize, node.short) : null,
        fontSize,
        selected,
        mark:
          !props.expected && node.verdict && node.verdict !== 'welcome'
            ? { ...spot, angle: ((at.start + at.end) / 2) * 360 }
            : null,
      },
    ]
  })
)

/** In the zoomed wheel a group is a heading, not a button. */
const isButton = (node: WheelNode) => !(zoom.value && node.ring === 'group')

function activate(node: WheelNode) {
  if (node.ring === 'flavour' && (zoom.value || !compact.value)) emit('select', node.key)
  else zoomTo(node.sourceKey)
}

async function zoomTo(key: string | null) {
  const left = zoom.value
  tip.value = null
  zoom.value = key
  // The keyboard goes along: to the first flavour of the source, or back to it.
  const goal = key ? WHEEL_NODES.find((node) => node.ring === 'flavour' && node.sourceKey === key)?.id : left ? `source:${left}` : null
  if (goal) current.value = goal
  if (!box.value?.contains(document.activeElement)) return
  await nextTick()
  if (goal) focusSegment(goal)
}

// --- Keyboard ---------------------------------------------------------------

/** The one segment in the tab order. */
const current = ref<string>(`source:${FLAVOUR_SOURCES[0].key}`)
const buttons = computed(() => segments.value.map((segment) => segment.node).filter(isButton))
const tabStop = computed(() => (buttons.value.some((node) => node.id === current.value) ? current.value : buttons.value[0]?.id))

function focusSegment(id: string) {
  current.value = id
  nextTick(() => box.value?.querySelector<SVGGElement>(`[data-segment="${id}"]`)?.focus())
}

const RINGS: readonly WheelRing[] = ['source', 'group', 'flavour']

function onKeydown(event: KeyboardEvent, node: WheelNode) {
  const ring = buttons.value.filter((other) => other.ring === node.ring).sort((a, b) => a.start - b.start)
  const index = ring.findIndex((other) => other.id === node.id)
  const across = (step: 1 | -1) => {
    for (let i = RINGS.indexOf(node.ring) + step; RINGS[i]; i += step) {
      const middleOf = (node.start + node.end) / 2
      const there = buttons.value.filter((other) => other.ring === RINGS[i])
      const next =
        there.find((other) => other.start <= middleOf && other.end > middleOf) ??
        there.find((other) => other.start >= node.start)
      if (next) return next
    }
    return undefined
  }
  const moves: Record<string, () => WheelNode | undefined> = {
    ArrowRight: () => ring[(index + 1) % ring.length],
    ArrowLeft: () => ring[(index - 1 + ring.length) % ring.length],
    ArrowUp: () => across(1),
    ArrowDown: () => across(-1),
    Home: () => ring[0],
    End: () => ring[ring.length - 1],
  }
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault()
    activate(node)
  } else if (event.key === 'Escape' && zoom.value) {
    event.preventDefault()
    zoomTo(null)
  } else if (moves[event.key]) {
    event.preventDefault()
    const next = moves[event.key]()
    if (next) focusSegment(next.id)
  }
}

// --- Tooltip ----------------------------------------------------------------

const tip = ref<{ node: WheelNode; x: number; y: number } | null>(null)

function showTip(node: WheelNode, event?: PointerEvent) {
  // A finger opens the card; a box under it would only be in the way.
  if (event && event.pointerType !== 'mouse') return
  const frameBox = box.value?.getBoundingClientRect()
  if (!frameBox) return
  if (event) {
    tip.value = { node, x: event.clientX - frameBox.left, y: event.clientY - frameBox.top }
    return
  }
  const at = angles.value.get(node.id) as Angles
  const [inner, outer] = rings.value[node.ring]
  const { x, y } = pointAt((at.start + at.end) / 2, (inner + outer) / 2)
  const scale = width.value / (HALF * 2)
  tip.value = { node, x: (x + HALF) * scale, y: (y + HALF) * scale }
}
const tipText = computed(() => (tip.value ? describe(tip.value.node) : null))
const tipStyle = computed(() => {
  if (!tip.value) return {}
  const wide = Math.min(240, width.value)
  return {
    width: `${wide}px`,
    left: `${Math.max(0, Math.min(tip.value.x - wide / 2, width.value - wide))}px`,
    // Over the pointer in the lower half, under it in the upper half.
    ...(tip.value.y > width.value / 2 ? { bottom: `${width.value - tip.value.y + 14}px` } : { top: `${tip.value.y + 18}px` }),
  }
})

/** The segment with the keyboard focus: outlined over its neighbours, which would cover half the line. */
const outlined = ref<string | null>(null)
const outline = computed(() => segments.value.find((segment) => segment.node.id === outlined.value)?.path)

/** A keyboard user sees the tooltip on focus; a mouse click also focuses, and has it already. */
function onFocus(event: FocusEvent, node: WheelNode) {
  current.value = node.id
  if (!(event.target as Element | null)?.matches?.(':focus-visible')) return
  outlined.value = node.id
  showTip(node)
}
</script>

<template>
  <div>
    <div ref="box" class="relative mx-auto aspect-square w-full max-w-[44rem]" data-testid="flavour-wheel">
      <svg
        :viewBox="`${-HALF} ${-HALF} ${HALF * 2} ${HALF * 2}`"
        class="block h-full w-full select-none"
        role="group"
        :aria-label="expected
          ? 'Flavour wheel with the expected flavours lit. Use the arrow keys to move, Enter to open and Escape to zoom out. The list has the expected ones.'
          : 'Flavour wheel. Use the arrow keys to move, Enter to open and Escape to zoom out. The list view has the same flavours.'"
        @pointerleave="tip = null"
      >
        <g
          v-for="segment in segments"
          :key="segment.node.id"
          :role="isButton(segment.node) ? 'button' : undefined"
          :tabindex="isButton(segment.node) ? (segment.node.id === tabStop ? 0 : -1) : undefined"
          :aria-label="isButton(segment.node) ? `${segment.node.name}. ${describe(segment.node).verdict}` : undefined"
          :aria-pressed="segment.node.ring === 'flavour' ? segment.selected : undefined"
          :data-segment="segment.node.id"
          class="outline-none"
          :class="isButton(segment.node) ? 'cursor-pointer [&:hover>path]:brightness-95 dark:[&:hover>path]:brightness-125' : ''"
          @click="isButton(segment.node) && activate(segment.node)"
          @keydown="onKeydown($event, segment.node)"
          @focus="onFocus($event, segment.node)"
          @blur="tip = null; outlined = null"
          @pointermove="showTip(segment.node, $event)"
        >
          <path :d="segment.path" :fill="segment.fill" class="stroke-card" stroke-width="2" stroke-linejoin="round" />
          <path v-if="segment.lit" :d="segment.lit.path" :fill="segment.lit.fill" class="stroke-card" stroke-width="2" stroke-linejoin="round" data-testid="flavour-lit" />
          <text
            v-if="segment.label"
            :transform="segment.label.transform"
            :fill="segment.ink"
            :font-size="segment.fontSize"
            :font-weight="segment.node.ring === 'flavour' && !segment.selected && !segment.lit ? 500 : 600"
            :fill-opacity="segment.faded ? 0.7 : undefined"
            text-anchor="middle"
            class="pointer-events-none"
            aria-hidden="true"
          >
            <tspan
              v-for="(line, i) in segment.label.lines"
              :key="i"
              x="0"
              :y="(i - (segment.label.lines.length - 1) / 2) * segment.fontSize * LINE_HEIGHT + segment.fontSize * 0.35"
            >{{ line }}</tspan>
          </text>
          <!-- The verdict's mark, a shape as well as a place: a triangle is a
               fault, a diamond depends on the style. -->
          <path
            v-if="segment.mark"
            :d="segment.node.verdict === 'fault' ? 'M0 -7L6.5 5L-6.5 5Z' : 'M0 -6L5 0L0 6L-5 0Z'"
            :transform="`translate(${segment.mark.x} ${segment.mark.y})`"
            :class="segment.node.verdict === 'fault' ? 'fill-foreground stroke-none' : 'fill-none stroke-foreground'"
            stroke-width="1.8"
          />
          <circle v-if="segment.tasted" :cx="segment.tasted.x" :cy="segment.tasted.y" r="8" class="fill-foreground" data-testid="flavour-tasted" />
        </g>

        <!-- Over every segment, or a neighbour would cover half the line. -->
        <template v-if="original">
          <path v-for="segment in segments.filter(({ was }) => was)" :key="segment.node.id" :d="segment.was!" class="pointer-events-none fill-none stroke-foreground" stroke-width="3" stroke-linejoin="round" data-testid="flavour-original" />
        </template>
        <path v-if="outline" :d="outline" class="pointer-events-none fill-none stroke-foreground" stroke-width="4" stroke-linejoin="round" data-testid="flavour-wheel-focus" />

        <!-- The middle: a hint, or what fills the circle and the way back. -->
        <g
          v-if="zoomedSource"
          role="button"
          tabindex="0"
          :aria-label="`${zoomedSource.name}. Back to the whole wheel`"
          class="cursor-pointer outline-none [&:focus-visible>circle]:stroke-foreground [&:focus-visible>circle]:[stroke-width:4]"
          data-testid="flavour-wheel-back"
          @click="zoomTo(null)"
          @keydown.enter.prevent="zoomTo(null)"
          @keydown.space.prevent="zoomTo(null)"
          @keydown.esc.prevent="zoomTo(null)"
        >
          <circle :r="middle - 2" :fill="segmentFill(zoomedSource.key, 'source', 0, isDark)" />
          <g :fill="inkOn(segmentFill(zoomedSource.key, 'source', 0, isDark))" text-anchor="middle" aria-hidden="true">
            <text :font-size="units(compact ? 13 : 15)" font-weight="700" :y="units(-1)">{{ zoomedSource.short ?? zoomedSource.name }}</text>
            <text :font-size="units(compact ? 11 : 12)" :y="units(compact ? 13 : 16)">Go back</text>
          </g>
        </g>
        <text v-else text-anchor="middle" class="fill-muted-foreground" :font-size="units(compact ? 10 : 11.5)" aria-hidden="true">
          <tspan v-for="(line, i) in splitName(tx('Tap to zoom in'), 2) ?? []" :key="i" x="0" :y="units(-2 + i * (compact ? 11 : 13))">{{ line }}</tspan>
        </text>
      </svg>

      <div
        v-if="tip && tipText"
        class="pointer-events-none absolute z-10 rounded-md border bg-popover px-3 py-2 text-sm text-popover-foreground shadow-md"
        :style="tipStyle"
        data-testid="flavour-wheel-tip"
      >
        <p class="font-medium">{{ tipText.name }}</p>
        <p v-if="tipText.line" class="text-xs text-muted-foreground">{{ tipText.line }}</p>
        <p class="mt-1 text-xs">{{ tipText.verdict }}</p>
      </div>
    </div>

    <!-- The colours by name, for a segment too narrow to write in; each zooms. -->
    <ul v-if="!expected" class="mt-3 flex flex-wrap justify-center gap-1.5" aria-label="Where a flavour comes from" data-testid="flavour-wheel-sources">
      <li v-for="source in FLAVOUR_SOURCES" :key="source.key">
        <button
          type="button"
          class="inline-flex min-h-8 items-center gap-1.5 rounded-md border px-2 py-1 text-xs hover:bg-muted"
          :class="zoom === source.key ? 'border-foreground font-semibold' : ''"
          :aria-pressed="zoom === source.key"
          @click="zoomTo(zoom === source.key ? null : source.key)"
        >
          <span class="h-3 w-3 shrink-0 rounded-sm" :style="{ backgroundColor: segmentFill(source.key, 'source', 0, isDark) }" aria-hidden="true" />
          {{ source.name }}
        </button>
      </li>
    </ul>

    <!-- What the wheel of one beer shows: a longer bar is a stronger flavour. -->
    <p v-if="expected" class="mt-3 flex flex-wrap items-center justify-center gap-x-5 gap-y-1 text-xs text-muted-foreground" data-testid="flavour-wheel-strengths">
      <span v-for="strength in STRENGTHS" :key="strength" class="inline-flex items-center gap-1.5">
        <svg viewBox="0 0 24 10" class="h-2.5 w-6" aria-hidden="true">
          <rect width="24" height="10" rx="1.5" class="fill-muted" />
          <rect :width="8 * strengthLevel(strength)" height="10" rx="1.5" class="fill-muted-foreground" />
        </svg>
        {{ STRENGTH_LABEL[strength].toLowerCase() }}
      </span>
      <span v-if="tasted?.length" class="inline-flex items-center gap-1.5">
        <span class="h-2.5 w-2.5 rounded-full bg-foreground" aria-hidden="true" />
        you tasted it
      </span>
      <span v-if="original" class="inline-flex items-center gap-1.5">
        <span class="h-2.5 w-4 rounded-sm border-2 border-foreground" aria-hidden="true" />
        the original
      </span>
    </p>
    <p v-else class="mt-3 flex flex-wrap items-center justify-center gap-x-5 gap-y-1 text-xs text-muted-foreground" data-testid="flavour-wheel-key">
      <span class="inline-flex items-center gap-1.5">
        <svg viewBox="-8 -8 16 16" class="h-3 w-3 fill-foreground" aria-hidden="true"><path d="M0 -7L6.5 5L-6.5 5Z" /></svg>
        a fault
      </span>
      <span class="inline-flex items-center gap-1.5">
        <svg viewBox="-8 -8 16 16" class="h-3 w-3 fill-none stroke-foreground" stroke-width="1.8" aria-hidden="true"><path d="M0 -6L5 0L0 6L-5 0Z" /></svg>
        depends on the style
      </span>
      <span>no mark: welcome</span>
    </p>
  </div>
</template>
