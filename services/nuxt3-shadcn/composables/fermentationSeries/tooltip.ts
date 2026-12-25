/**
 * The combined chart's tooltip: every visible fermenter's nearest reading and
 * the plan's target at the hovered time, under the plan step there (part of
 * `composables/useFermentationSeries`).
 */
import { ms } from './shared'
import type { FermentationPlan, PlanStep } from './plan'
import { formatPressureFromBar, type PressureUnit } from '~/lib/pressure'
import { LIGHT_MUTED } from '~/composables/chartSurface'

// ---------------------------------------------------------------------------
// Tooltip
// ---------------------------------------------------------------------------

/** A reading this far from the hovered time still counts as "at that time". */
export const TOOLTIP_READING_WINDOW_MS = 2 * 3600 * 1000

/**
 * A pressure series: a gauge reading (`pressure:<source>`) or the plan's
 * target (`target-pressure`), both in bar.
 */
const isPressureSeries = (id: string) => id === 'target-pressure' || id.startsWith('pressure:')

/** A series as the tooltip sees it (the chart's series option, reduced to its data). */
export interface TooltipSeries {
  id?: string
  name: string
  color?: string
  visible?: boolean
  /** `[x, y, ...]` tuples, as the series was given them. */
  data: unknown[]
  step?: string | boolean
  decimals?: number
  suffix?: string
}

export interface TooltipRow {
  name: string
  color?: string
  value: number
  text: string
  /** When the reading shown is not exactly at the hovered time. */
  at?: number
}

const pairOf = (p: unknown): [number, number | null] | null => {
  if (!Array.isArray(p)) return null
  const x = Number(p[0])
  const y = p[1] == null ? null : Number(p[1])
  return Number.isFinite(x) ? [x, y != null && Number.isFinite(y) ? y : null] : null
}

/** The measured reading nearest to `x`, if one is within `window` ms. */
export function nearestReading(
  data: unknown[],
  x: number,
  window = TOOLTIP_READING_WINDOW_MS
): [number, number] | null {
  let best: [number, number] | null = null
  for (const raw of data) {
    const p = pairOf(raw)
    if (!p || p[1] == null) continue
    if (Math.abs(p[0] - x) > window) continue
    if (!best || Math.abs(p[0] - x) < Math.abs(best[0] - x)) best = [p[0], p[1]]
  }
  return best
}

/**
 * The plan's target at `x`: a straight line between the profile's points (as
 * drawn), or the last point's value for a stepped series (pressure). Null in a
 * gap or outside the plan.
 */
export function targetAt(data: unknown[], x: number, stepped = false): number | null {
  const points = data.map(pairOf).filter((p): p is [number, number | null] => p != null)
  for (let i = 0; i < points.length; i++) {
    const [x0, y0] = points[i]
    const next = points[i + 1]
    if (x0 === x) return y0
    if (!next || x < x0 || x >= next[0]) continue
    if (stepped) return y0
    const [x1, y1] = next
    if (y0 == null || y1 == null) return null
    return y0 + ((y1 - y0) * (x - x0)) / (x1 - x0)
  }
  return null
}

/**
 * The tooltip's rows for the hovered time: every visible series, in legend
 * order -- each fermenter's reading nearest to that time, and the target at
 * that time.
 *
 * A chart library's shared tooltip lists the points at the hovered x, and
 * two iSpindels never report in the same second, so it showed one fermenter
 * at a time (Highcharts did, until 7 Dec 2026). This looks each series up by
 * time instead, within `TOOLTIP_READING_WINDOW_MS`.
 */
export function tooltipRows(
  series: TooltipSeries[],
  x: number,
  /** Pressure is said in psi and bar (`lib/pressure`), this one first. */
  pressureFirst: PressureUnit = 'psi'
): TooltipRow[] {
  const rows: TooltipRow[] = []
  for (const s of series) {
    if (s.visible === false || !s.id) continue
    const isTarget = s.id.startsWith('target-')
    // Only readings and targets: the plan's bands and the notes have no such id.
    if (!isTarget && !s.id.includes(':')) continue
    let value: number | null
    let at: number | undefined
    if (isTarget) {
      value = targetAt(s.data, x, !!s.step)
    } else {
      const hit = nearestReading(s.data, x)
      value = hit ? hit[1] : null
      if (hit && Math.abs(hit[0] - x) >= 60 * 1000) at = hit[0]
    }
    if (value == null) continue
    const text = isPressureSeries(s.id)
      ? formatPressureFromBar(value, pressureFirst) ?? ''
      : `${value.toFixed(s.decimals ?? 2)}${s.suffix ?? ''}`
    rows.push({ name: s.name, color: s.color, value, text, at })
  }
  return rows
}

/** The plan step whose span holds `x`. */
export function stepAt(plan: FermentationPlan | null | undefined, x: number): PlanStep | null {
  for (const s of plan?.steps ?? []) {
    const from = ms(s.start)
    const to = ms(s.end)
    if (from != null && to != null && x >= from && x < to) return s
  }
  return null
}

export const escapeHtml = (text: string) =>
  text.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!)

/** Breaks a note into lines for the SVG tooltip, which does not wrap text. */
export const wrapLines = (text: string, width = 60, maxLines = 3): string[] => {
  const lines: string[] = []
  let line = ''
  for (const word of text.split(/\s+/).filter(Boolean)) {
    if (line && (line + ' ' + word).length > width) {
      lines.push(line)
      line = word
    } else {
      line = line ? `${line} ${word}` : word
    }
  }
  if (line) lines.push(line)
  if (lines.length > maxLines) {
    lines.length = maxLines
    lines[maxLines - 1] += ' …'
  }
  return lines
}

/**
 * The tooltip's markup: the time, the plan step there with the start of its
 * notes (what the band hover used to show under the status strip, which
 * pushed the page down), then one row per visible series.
 */
export function fermentationTooltip(
  x: number,
  series: TooltipSeries[],
  plan: FermentationPlan | null | undefined,
  dateFormat: (format: string, time: number) => string,
  /** Characters per line of a step's notes (narrower on a phone). */
  noteWidth = 60,
  pressureFirst: PressureUnit = 'psi',
  /** Secondary text (step notes, a reading's own time): lighter in dark mode. */
  muted: string = LIGHT_MUTED
): string {
  const parts = [`<span style="font-size:11px">${escapeHtml(dateFormat('%e %b %Y, %H:%M', x))}</span>`]
  const step = stepAt(plan, x)
  if (step) {
    parts.push(`<span style="font-size:11px">Step: <b>${escapeHtml(step.name)}</b></span>`)
    if (step.notes) {
      for (const line of wrapLines(step.notes, noteWidth)) {
        parts.push(`<span style="font-size:10px;color:${escapeHtml(muted)}">${escapeHtml(line)}</span>`)
      }
    }
  }
  for (const row of tooltipRows(series, x, pressureFirst)) {
    const at = row.at != null ? ` <span style="font-size:10px;color:${escapeHtml(muted)}">(${escapeHtml(dateFormat('%H:%M', row.at))})</span>` : ''
    parts.push(
      `<span style="color:${escapeHtml(row.color ?? muted)}">●</span> ${escapeHtml(row.name)}: <b>${escapeHtml(row.text)}</b>${at}`
    )
  }
  return parts.join('<br/>')
}

/** The parts of a chart series option `toTooltipSeries` reads. */
export interface ChartSeriesLike {
  id?: string
  name?: string
  data?: unknown
  step?: string | boolean
  itemStyle?: { color?: unknown }
}

/** Decimals and unit per metric (`<metric>:<source>`, `target-<metric>`). */
const VALUE_FORMAT: Record<string, { decimals: number; suffix: string }> = {
  gravity: { decimals: 3, suffix: '' },
  temperature: { decimals: 1, suffix: ' °C' },
  // The top of a target range (`target-temperature-max`).
  'temperature-max': { decimals: 1, suffix: ' °C' },
  ph: { decimals: 2, suffix: '' },
  pressure: { decimals: 2, suffix: ' bar' },
}

/** The metric a series id is about: `gravity:device-1` and `target-temperature` alike. */
const metricOf = (id: string | undefined) =>
  id?.startsWith('target-') ? id.slice('target-'.length) : id?.split(':')[0]

/** A chart series option reduced to what `tooltipRows` reads; `visible` from the legend. */
export const toTooltipSeries = (s: ChartSeriesLike, visible = true): TooltipSeries => {
  const format = VALUE_FORMAT[metricOf(s?.id) ?? '']
  return {
    id: s?.id,
    name: s?.name ?? '',
    color: typeof s?.itemStyle?.color === 'string' ? s.itemStyle.color : undefined,
    visible,
    data: Array.isArray(s?.data) ? s.data : [],
    step: s?.step,
    decimals: format?.decimals,
    suffix: format?.suffix,
  }
}
