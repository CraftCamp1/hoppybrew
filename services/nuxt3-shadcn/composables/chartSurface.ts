/**
 * What a chart draws on, light and dark (#695).
 *
 * The plot has no colour of its own: it is transparent, so the card around
 * it shows through and the two always match (the dark plot used to be
 * #1f2937 on a #1a1d23 card). In light mode that is the white it was.
 *
 * ECharts draws its tooltip as a box with colours of its own and its time
 * slider in SVG; a CSS variable cannot reach an SVG `fill` attribute, so both
 * get the theme's colours as hex (lib/palette.ts).
 */
import { palette, PALETTE, withOpacity } from '@/lib/palette'

const surface = (dark: boolean) => {
  const colours = palette(dark)
  return {
    /** `--popover`, the same as `--card`. */
    popover: colours.card,
    popoverText: colours.foreground,
    border: colours.border,
    /** Secondary text in a tooltip. */
    muted: colours.mutedForeground,
  }
}

export const DARK_SURFACE = surface(true)
export const LIGHT_SURFACE = surface(false)

/** Secondary text in a light tooltip. */
export const LIGHT_MUTED = PALETTE.light.mutedForeground

/** The chart's background: none, the card shows through. */
export const CHART_BACKGROUND = 'transparent'

/** The tooltip's text size (12 px, as the charts always had). */
export const CHART_TOOLTIP_FONT_SIZE = 12

/** Axis names, grid and legend of every chart. */
export function chartAxisColours(dark: boolean) {
  const colours = palette(dark)
  return {
    text: colours.mutedForeground,
    /** The legend's names: read more often than the axis. */
    legend: colours.foreground,
    grid: colours.border,
    line: colours.input,
    /** A series switched off in the legend. */
    off: colours.input,
  }
}

/** The tooltip's colours: the popover's. An ECharts `tooltip` fragment. */
export function chartTooltipTheme(dark: boolean): Record<string, unknown> {
  const colours = dark ? DARK_SURFACE : LIGHT_SURFACE
  return {
    backgroundColor: colours.popover,
    borderColor: colours.border,
    textStyle: { color: colours.popoverText },
  }
}

/**
 * The time slider under the fermentation chart (an overview of the whole
 * batch with a draggable window). An ECharts `dataZoom` (slider) fragment.
 */
export function chartSliderTheme(dark: boolean): Record<string, unknown> {
  const colours = palette(dark)
  return {
    borderColor: colours.border,
    backgroundColor: withOpacity(colours.mutedForeground, 0.04),
    fillerColor: withOpacity(colours.mutedForeground, 0.18),
    dataBackground: {
      lineStyle: { color: colours.neutral, opacity: 0.8 },
      areaStyle: { color: colours.neutral, opacity: 0.15 },
    },
    selectedDataBackground: {
      lineStyle: { color: colours.mutedForeground },
      areaStyle: { color: colours.mutedForeground, opacity: 0.25 },
    },
    handleStyle: { color: colours.card, borderColor: colours.input },
    moveHandleStyle: { color: colours.input, opacity: 0.6 },
    emphasis: {
      handleStyle: { borderColor: colours.foreground },
      moveHandleStyle: { color: colours.mutedForeground, opacity: 0.8 },
    },
  }
}
