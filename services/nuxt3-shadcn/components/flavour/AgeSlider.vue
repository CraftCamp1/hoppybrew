<script setup lang="ts">
/**
 * The age of a beer, from the day it was packaged to six months: a slider
 * with named stops. Today is marked by name, the days it was tasted by a dot.
 *
 * Dragging stops at a stop or a mark when it comes near. The arrow keys go
 * from one to the next, and any of them can be tapped.
 */
import { computed } from 'vue'
import type { BestWindow } from '@/lib/flavours/expected/ageing'
import { AGE_STOPS, ageText, dayToPosition, positionToDay } from '@/lib/flavours/expected/ageWords'

export interface AgeMark {
  day: number
  label: string
}

const props = defineProps<{
  marks: readonly AgeMark[]
  /** The days it was tasted. */
  dots?: readonly number[]
  best: BestWindow
  /** The chosen moment in words, for a screen reader. */
  valueText: string
}>()
const day = defineModel<number>('day', { required: true })

const places = computed(() => [...new Set([...AGE_STOPS.map((stop) => stop.day), ...props.marks.map((mark) => mark.day), ...(props.dots ?? [])])].sort((a, b) => a - b))

/** The thumb's middle does not reach the ends of the track; neither does anything drawn along it. */
const THUMB = 20
const along = (at: number) => `calc(${THUMB / 2}px + (100% - ${THUMB}px) * ${dayToPosition(at) / 100})`

const NEAR = 2.5
function drag(event: Event) {
  const input = event.target as HTMLInputElement
  const position = Number(input.value)
  const away = (place: number) => Math.abs(dayToPosition(place) - position)
  const near = places.value.reduce((a, b) => (away(b) < away(a) ? b : a))
  day.value = away(near) <= NEAR ? near : positionToDay(position)
  // The same day again changes nothing, so put the thumb back ourselves.
  input.value = String(dayToPosition(day.value))
}

function step(event: KeyboardEvent) {
  const list = places.value
  const to: Record<string, number | undefined> = {
    ArrowRight: list.find((place) => place > day.value),
    ArrowUp: list.find((place) => place > day.value),
    ArrowLeft: [...list].reverse().find((place) => place < day.value),
    ArrowDown: [...list].reverse().find((place) => place < day.value),
    Home: list[0],
    End: list.at(-1),
  }
  if (!(event.key in to)) return
  event.preventDefault()
  day.value = to[event.key] ?? day.value
}

/** The ends of the row stay inside it. */
const shift = (at: number) => (dayToPosition(at) < 6 ? '-10px' : dayToPosition(at) > 94 ? 'calc(-100% + 10px)' : '-50%')
</script>

<template>
  <div data-testid="age-slider">
    <div class="relative h-6">
      <button
        v-for="mark in marks"
        :key="`${mark.day} ${mark.label}`"
        type="button"
        class="absolute bottom-0 rounded-sm text-xs font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        :style="{ left: along(mark.day), transform: `translateX(${shift(mark.day)})` }"
        :data-testid="`age-mark-${mark.day}`"
        @click="day = mark.day"
      >
        {{ mark.label }}
      </button>
    </div>
    <div class="relative h-6">
      <div class="absolute inset-x-0 top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-muted-foreground/25" />
      <!-- The best time to drink it; the sentence below says it too. -->
      <div
        class="absolute top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-emerald-600 dark:bg-emerald-500"
        :style="{ left: along(best.from), right: `calc(100% - ${along(best.to ?? 180)})` }"
        data-testid="age-best-range"
      />
      <span
        v-for="mark in marks"
        :key="`tick ${mark.day} ${mark.label}`"
        class="absolute top-0 h-full w-0.5 -translate-x-1/2 bg-foreground"
        :style="{ left: along(mark.day) }"
        aria-hidden="true"
      />
      <span
        v-for="dot in dots"
        :key="`dot ${dot}`"
        class="absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-foreground ring-2 ring-background"
        :style="{ left: along(dot) }"
        :data-testid="`age-dot-${dot}`"
        aria-hidden="true"
      />
      <!-- Dark mode gives every input a background, which would hide the track. -->
      <input
        type="range"
        min="0"
        max="100"
        step="0.1"
        :value="dayToPosition(day)"
        aria-label="Age of the drink"
        :aria-valuetext="valueText"
        class="age-range absolute inset-0 m-0 h-full w-full cursor-pointer appearance-none border-0 !bg-transparent"
        data-testid="age-range"
        @input="drag"
        @keydown="step"
      />
    </div>
    <div class="relative h-8">
      <button
        v-for="stop in AGE_STOPS"
        :key="stop.day"
        type="button"
        tabindex="-1"
        class="absolute top-0 h-8 min-w-6 whitespace-nowrap text-[11px] sm:text-xs"
        :class="stop.day === day ? 'font-medium text-foreground' : 'text-muted-foreground hover:text-foreground'"
        :style="{ left: along(stop.day), transform: `translateX(${shift(stop.day)})` }"
        :aria-label="stop.day ? `${ageText(stop.day)} after packaging` : 'The day it was packaged'"
        :data-testid="`age-stop-${stop.day}`"
        @click="day = stop.day"
      >
        {{ stop.short }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.age-range::-webkit-slider-thumb {
  appearance: none;
  width: 20px;
  height: 20px;
  border-radius: 9999px;
  background: hsl(var(--background));
  border: 3px solid hsl(var(--foreground));
}
.age-range::-moz-range-thumb {
  box-sizing: border-box;
  width: 20px;
  height: 20px;
  border-radius: 9999px;
  background: hsl(var(--background));
  border: 3px solid hsl(var(--foreground));
}
.age-range:focus {
  outline: none;
}
.age-range:focus-visible::-webkit-slider-thumb {
  box-shadow: 0 0 0 3px hsl(var(--ring));
}
.age-range:focus-visible::-moz-range-thumb {
  box-shadow: 0 0 0 3px hsl(var(--ring));
}
</style>
