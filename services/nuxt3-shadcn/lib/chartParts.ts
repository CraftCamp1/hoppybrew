/**
 * Small, library-shaped pieces the chart option builders share: step bands
 * and vertical lines as ECharts mark areas and mark lines, dash patterns,
 * the tooltip's time format and round axis ends.
 *
 * Plain functions with no ECharts import, so the builders and their specs
 * run without the library (it is loaded by `lib/echarts.ts`, only on the
 * pages that draw a chart).
 */
import { currentLanguage, uiLocale } from '@/lib/translate'

/** How a line is dashed: by name, scaled to its width as before (#695). */
export type LineDash = 'solid' | 'shortDash' | 'dash' | 'longDash' | 'dot' | 'shortDot'

/** On-off lengths per unit of line width (the patterns the charts always had). */
const DASH_UNITS: Record<Exclude<LineDash, 'solid'>, [number, number]> = {
  shortDash: [3, 1],
  dash: [4, 3],
  longDash: [8, 3],
  dot: [1, 3],
  shortDot: [1, 1],
}

/**
 * An ECharts `lineStyle.type` for a dash: 'solid', or the on-off lengths in
 * px for a line of `width`, so a thicker line has longer dashes.
 */
export function dashType(dash: LineDash, width = 1): 'solid' | number[] {
  if (dash === 'solid') return 'solid'
  const w = Math.max(width, 1)
  return DASH_UNITS[dash].map((n) => n * w)
}

/** A shaded span of the time axis: a plan step, or a note's window. */
export interface ChartBand {
  id: string
  from: number
  to: number
  color: string
  borderColor?: string
  label?: { text: string; color: string; fontSize: number }
}

/** A vertical line at a time: "now", or a note's moment. */
export interface ChartLine {
  id: string
  value: number
  color: string
  width: number
  dash: LineDash
  label?: { text: string; color: string; fontSize: number }
}

/**
 * Bands as an ECharts `markArea`. Scenery only (`silent`): a band that takes
 * the pointer covers the whole plan, and the crosshair and tooltip never
 * appeared (owner, 7 Dec 2026).
 */
export function bandsToMarkArea(bands: ChartBand[]): Record<string, unknown> {
  return {
    silent: true,
    data: bands.map((band) => [
      {
        // Not read by ECharts: which band this is, for the specs and a reader.
        id: band.id,
        name: band.label?.text ?? '',
        xAxis: band.from,
        itemStyle: {
          color: band.color,
          ...(band.borderColor ? { borderColor: band.borderColor, borderWidth: 1 } : {}),
        },
        label: band.label
          ? {
              show: true,
              position: 'insideTopLeft',
              distance: 4,
              color: band.label.color,
              fontSize: band.label.fontSize,
            }
          : { show: false },
      },
      { xAxis: band.to },
    ]),
  }
}

/** Lines as an ECharts `markLine`: no arrow heads, scenery only. */
export function linesToMarkLine(lines: ChartLine[]): Record<string, unknown> {
  return {
    silent: true,
    symbol: ['none', 'none'],
    animation: false,
    data: lines.map((line) => ({
      id: line.id,
      name: line.label?.text ?? '',
      xAxis: line.value,
      lineStyle: { color: line.color, width: line.width, type: dashType(line.dash, line.width) },
      label: line.label
        ? {
            show: true,
            position: 'insideEndTop',
            formatter: line.label.text,
            color: line.label.color,
            fontSize: line.label.fontSize,
          }
        : { show: false },
    })),
  }
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const pad2 = (n: number) => String(n).padStart(2, '0')

/**
 * A time in the browser's own time zone, with the strftime-style codes the
 * tooltip uses: `%e` day, `%b` month, `%Y` year, `%H` hour, `%M` minute.
 * "%e %b %Y, %H:%M" is "7 Dec 2026, 18:45".
 */
export function formatChartTime(format: string, time: number): string {
  const d = new Date(time)
  return format.replace(/%([ebYHM])/g, (_, code: string) => {
    switch (code) {
      case 'e':
        return String(d.getDate())
      case 'b':
        return currentLanguage() === 'en'
          ? MONTHS[d.getMonth()]
          : d.toLocaleDateString(uiLocale(), { month: 'short' })
      case 'Y':
        return String(d.getFullYear())
      case 'H':
        return pad2(d.getHours())
      default:
        return pad2(d.getMinutes())
    }
  })
}

/** 1, 2, 2.5 or 5 times a power of ten: the steps a person reads at a glance. */
function niceStep(raw: number): number {
  const power = Math.pow(10, Math.floor(Math.log10(raw)))
  const f = raw / power
  const nice = f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10
  return nice * power
}

/** A value axis's round ends and the step between its ticks. */
export interface AxisExtent {
  min: number
  max: number
  interval: number
}

/** Rounded to the step's own decimals, so 1.0600000000000001 is 1.06. */
function rounder(step: number): (n: number) => number {
  const decimals = Math.max(0, -Math.floor(Math.log10(step)) + 1)
  return (n: number) => Number(n.toFixed(decimals))
}

/** Widens a flat line (or no line) so the axis has some height. */
function spread(min: number, max: number): [number, number] {
  let lo = Math.min(min, max)
  let hi = Math.max(min, max)
  if (hi - lo < 1e-9) {
    // A fifth of a percent: 1.012 gets 1.010-1.014, not ten gravity points.
    const room = Math.abs(lo) > 1e-9 ? Math.abs(lo) * 0.002 : 1
    lo -= room
    hi += room
  }
  return [lo, hi]
}

/**
 * Round ends for a value axis holding `min`..`max`: the next round tick
 * below and above, for about `ticks` intervals. A flat line gets a little
 * room either side. Null without values.
 */
export function niceExtent(min: number, max: number, ticks = 5): AxisExtent | null {
  if (!Number.isFinite(min) || !Number.isFinite(max)) return null
  const [lo, hi] = spread(min, max)
  const step = niceStep((hi - lo) / ticks)
  const round = rounder(step)
  return {
    min: round(Math.floor(lo / step + 1e-9) * step),
    max: round(Math.ceil(hi / step - 1e-9) * step),
    interval: step,
  }
}

/**
 * Round ends for a second value axis that must share the first axis's grid
 * lines: exactly `intervals` round steps, starting on a round tick, holding
 * `min`..`max`. Without it the right axis's ticks fall between the grid
 * lines (Highcharts' alignTicks did the same). Null without values.
 */
export function alignedExtent(min: number, max: number, intervals: number): AxisExtent | null {
  if (!Number.isFinite(min) || !Number.isFinite(max) || intervals < 1) return null
  const [lo, hi] = spread(min, max)
  const raw = (hi - lo) / intervals
  // The smallest round step (4 counts here: 0-24 by 4 reads fine) whose
  // round start still reaches the top.
  let power = Math.pow(10, Math.floor(Math.log10(raw)))
  for (let tries = 0; tries < 4; tries++) {
    for (const f of ALIGNED_STEPS) {
      const step = f * power
      if (step < raw - 1e-12) continue
      const round = rounder(step)
      const start = round(Math.floor(lo / step + 1e-9) * step)
      if (start + intervals * step >= hi - 1e-9) {
        return { min: start, max: round(start + intervals * step), interval: step }
      }
    }
    power *= 10
  }
  // Not reached for real readings; an even split rather than a loop.
  return { min: lo, max: hi, interval: (hi - lo) / intervals }
}

const ALIGNED_STEPS = [1, 2, 2.5, 4, 5]
