<script setup lang="ts">
/**
 * Shared temperature-vs-time profile chart (issue #99).
 *
 * Replaces the hand-rolled SVG polylines used for the mash and fermentation
 * profile graphs with a polished, auto-scaled, theme-aware ECharts line
 * (matching the fermentation tracker charts). Each step is rendered as a ramp
 * (diagonal, from the previous temperature) followed by a hold (flat), so step
 * durations and ramps are visible. Y-axis auto-scales — no hard-coded clipping.
 */
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useColorMode } from '@vueuse/core'
import { drawChart, type DrawnChart } from '@/lib/echarts'
import {
  buildProfilePoints,
  profileChartBoxHeight,
  profileProgressUpdate,
  profileTemperatureChartOptions,
  type ProfileStep,
} from '@/composables/profileTemperatureChart'

const props = withDefaults(
  defineProps<{
    steps: ProfileStep[]
    /** Optional "as-brewed" overlay drawn as a second dashed line. */
    actualSteps?: ProfileStep[] | null
    color?: string
    timeUnit?: string
    tempUnit?: string
    height?: number
    /** Optional live "you are here" marker, in the same units as the x-axis. */
    progressMinutes?: number | null
    /** Optional hard ceiling for the y-axis (e.g. 100 °C — water won't boil hotter). */
    maxTemp?: number | null
  }>(),
  {
    actualSteps: null,
    color: '#ef4444',
    timeUnit: 'min',
    tempUnit: '°C',
    height: 200,
    progressMinutes: null,
    maxTemp: null,
  }
)

const colorMode = useColorMode()
const chartEl = ref<HTMLElement | null>(null)
let chart: DrawnChart | null = null

// The options are built in composables/profileTemperatureChart (#695).
const seriesData = computed(() => buildProfilePoints(props.steps))
const actualSeriesData = computed(() =>
  props.actualSteps && props.actualSteps.length ? buildProfilePoints(props.actualSteps) : null
)

function buildOptions(): Record<string, unknown> {
  return profileTemperatureChartOptions(
    {
      steps: props.steps,
      actualSteps: props.actualSteps,
      color: props.color,
      timeUnit: props.timeUnit,
      tempUnit: props.tempUnit,
      progressMinutes: props.progressMinutes,
      maxTemp: props.maxTemp,
    },
    colorMode.value === 'dark'
  )
}

function render() {
  if (!chartEl.value) return
  if (chart) chart.destroy()
  chart = drawChart(chartEl.value, buildOptions())
}

onMounted(() => nextTick(render))
watch([seriesData, actualSeriesData, colorMode], () => render())
// Move the "now" marker without a full re-render (it ticks every second).
watch(
  () => props.progressMinutes,
  () => {
    chart?.setOption(profileProgressUpdate(props.progressMinutes, props.color))
  }
)
onBeforeUnmount(() => {
  if (chart) {
    chart.destroy()
    chart = null
  }
})
</script>

<template>
  <!-- Its height, never more than the screen under the sticky bars (#695). -->
  <div ref="chartEl" class="w-full" :style="{ height: profileChartBoxHeight(height) }"></div>
</template>
