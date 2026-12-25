/**
 * The ECharts options of the profile temperature chart
 * (`components/batch/ProfileTemperatureChart.vue`, issue #99): a mash or
 * fermentation profile as temperature against time, each step a ramp from
 * the previous temperature and then a hold.
 *
 * Out of the component so the options can be checked per theme without the
 * chart library (#695). The component keeps the library itself (see
 * test/build/chartLibrary.spec.ts).
 */
import { tx } from '@/lib/translate'
import { chartAxisColours, CHART_BACKGROUND, CHART_TOOLTIP_FONT_SIZE, chartTooltipTheme } from '@/composables/chartSurface'
import { dashType, linesToMarkLine, type ChartLine } from '@/lib/chartParts'
import { palette } from '@/lib/palette'

export interface ProfileStep {
  name: string
  temperature: number
  hold: number // duration held at temperature, in `timeUnit`
  ramp?: number // ramp time from the previous step's temperature, in `timeUnit`
}

export interface ProfileChartInput {
  steps: ProfileStep[]
  /** Optional "as-brewed" overlay drawn as a second dashed line. */
  actualSteps?: ProfileStep[] | null
  color: string
  timeUnit: string
  tempUnit: string
  /** Optional live "you are here" marker, in the same units as the x-axis. */
  progressMinutes?: number | null
  /** Optional hard ceiling for the y-axis (e.g. 100 °C — water won't boil hotter). */
  maxTemp?: number | null
}

export interface ProfilePoint {
  x: number
  y: number
  name: string
}

/**
 * The tallest the chart's box may be: the screen under the sticky bars over a
 * batch (`--batch-sticky-bars`, assets/css/tailwind.css: the phone's app bar
 * and the folded batch header; the app bar alone on a short screen, #716), as
 * for the fermentation chart (#695). A CSS length for the box's `height`;
 * the chart takes the box's.
 */
export const profileChartBoxHeight = (height: number) =>
  `min(${height}px, calc(100svh - var(--batch-sticky-bars, 6.125rem)))`

const round = (n: number) => Math.round(n * 10) / 10

/** `[time, temp]` points: each step ramps (diagonal) then holds (flat). */
export function buildProfilePoints(steps: ProfileStep[]): ProfilePoint[] {
  const pts: ProfilePoint[] = []
  let t = 0
  steps.forEach((s, i) => {
    const ramp = i === 0 ? 0 : Math.max(0, s.ramp ?? 0)
    t += ramp
    pts.push({ x: round(t), y: s.temperature, name: s.name }) // ramp end / start
    t += Math.max(0, s.hold || 0)
    pts.push({ x: round(t), y: s.temperature, name: s.name }) // hold end
  })
  return pts
}

/** Axis and legend colours, light and dark. */
export function profileChartTheme(dark: boolean) {
  const { text, grid, line, off } = chartAxisColours(dark)
  return { text, grid, line, off }
}

/** The "now" marker, when there is one. */
export function profileProgressPlotLines(progressMinutes: number | null | undefined, color: string): ChartLine[] {
  if (progressMinutes == null) return []
  return [
    {
      id: 'progress',
      value: progressMinutes,
      color,
      width: 2,
      dash: 'dash',
      label: { text: tx('now'), color, fontSize: 10 },
    },
  ]
}

/** The id of the planned line, which carries the "now" marker. */
export const PROFILE_SERIES_ID = 'planned'

/**
 * The "now" marker as an option update, to move it without drawing the chart
 * again (it ticks every second).
 */
export function profileProgressUpdate(progressMinutes: number | null | undefined, color: string) {
  return { series: [{ id: PROFILE_SERIES_ID, markLine: linesToMarkLine(profileProgressPlotLines(progressMinutes, color)) }] }
}

/** A point as the chart takes it: `[time, temp]`, with the step's name. */
const toItem = (p: ProfilePoint) => ({ name: p.name, value: [p.x, p.y] })

/** The chart's options. Its height is its box's (`profileChartBoxHeight`). */
export function profileTemperatureChartOptions(
  input: ProfileChartInput,
  dark: boolean
): Record<string, unknown> {
  const th = profileChartTheme(dark)
  const planned = buildProfilePoints(input.steps)
  const actual = input.actualSteps?.length ? buildProfilePoints(input.actualSteps) : null
  const axisText = { color: th.text }
  return {
    // The card shows through (#695: the dark plot was a grey of its own).
    backgroundColor: CHART_BACKGROUND,
    textStyle: { fontFamily: 'inherit' },
    animationDuration: 600,
    grid: {
      left: 6,
      right: 12,
      top: 10,
      bottom: actual ? 34 : 8,
      outerBoundsMode: 'same',
      outerBoundsContain: 'all',
    },
    legend: {
      show: !!actual,
      bottom: 0,
      textStyle: axisText,
      inactiveColor: th.off,
    },
    xAxis: {
      type: 'value',
      name: tx('Time ({0})', [input.timeUnit]),
      nameLocation: 'middle',
      nameGap: 26,
      nameTextStyle: axisText,
      min: 0,
      axisLabel: axisText,
      axisLine: { lineStyle: { color: th.line } },
      axisTick: { lineStyle: { color: th.line } },
      splitLine: { show: false },
    },
    yAxis: {
      type: 'value',
      name: tx('Temperature ({0})', [input.tempUnit]),
      nameLocation: 'middle',
      nameRotate: 90,
      nameGap: 52,
      nameTextStyle: axisText,
      axisLabel: { ...axisText, formatter: (value: number) => `${value} ${input.tempUnit}` },
      splitLine: { lineStyle: { color: th.grid } },
      // Not from zero: a mash of 64-78 °C fills the height.
      scale: true,
      // About three steps (0, 10, 20 °C): a short chart with eight labels
      // reads as a ruler.
      splitNumber: 3,
      // Cap the axis when given (e.g. 100 °C) so auto-scaling doesn't draw
      // unreachable headroom like 125 °C; end exactly on the cap.
      ...(input.maxTemp != null ? { max: input.maxTemp } : {}),
    },
    tooltip: {
      trigger: 'item',
      confine: true,
      padding: [6, 8],
      // The popover's colours in dark mode; ECharts' own in light.
      ...chartTooltipTheme(dark),
      textStyle: {
        fontSize: CHART_TOOLTIP_FONT_SIZE,
        ...((chartTooltipTheme(dark).textStyle as Record<string, unknown>) || {}),
      },
      formatter(params: { name?: string; value?: unknown }) {
        const [x, y] = Array.isArray(params?.value) ? params.value : []
        return `<b>${escapeHtml(String(params?.name ?? ''))}</b><br/>${y} ${input.tempUnit} @ ${x} ${input.timeUnit}`
      },
    },
    series: [
      {
        type: 'line',
        id: PROFILE_SERIES_ID,
        name: actual ? tx('Planned') : tx('Temperature'),
        data: planned.map(toItem),
        itemStyle: { color: input.color },
        lineStyle: { color: input.color, width: 2.5 },
        symbol: 'circle',
        symbolSize: 8,
        showSymbol: true,
        markLine: linesToMarkLine(profileProgressPlotLines(input.progressMinutes, input.color)),
      },
      ...(actual
        ? [
            {
              type: 'line',
              id: 'as-brewed',
              name: tx('As brewed'),
              data: actual.map(toItem),
              itemStyle: { color: palette(dark).foreground },
              lineStyle: { color: palette(dark).foreground, width: 2.5, type: dashType('shortDash', 2.5) },
              symbol: 'diamond',
              symbolSize: 6,
              showSymbol: true,
            },
          ]
        : []),
    ],
  }
}

const escapeHtml = (text: string) =>
  text.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!)
