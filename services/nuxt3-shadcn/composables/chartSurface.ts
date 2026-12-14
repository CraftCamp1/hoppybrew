/**
 * What a chart draws on, light and dark (#695).
 *
 * The plot has no colour of its own: it is transparent, so the card around
 * it shows through and the two always match (the dark plot used to be
 * #1f2937 on a #1a1d23 card). In light mode that is the white it was.
 *
 * ECharts draws its tooltip as a box with light defaults and its time
 * slider in SVG; a CSS variable cannot reach an SVG `fill` attribute, so the
 * dark ones get the `.dark` tokens of assets/css/tailwind.css as hex. Light
 * mode keeps ECharts' own tooltip and slider.
 */

/** `.dark` tokens (assets/css/tailwind.css), as hex for SVG attributes. */
export const DARK_SURFACE = {
  /** `--popover` / `--card`: 222 16% 12%. */
  popover: '#1a1d23',
  /** `--popover-foreground`: 0 0% 95%. */
  popoverText: '#f2f2f2',
  /** `--border`: 222 16% 20%. */
  border: '#2b303b',
  /** Secondary text in a tooltip (slate-400; 6.6:1 on the popover). */
  muted: '#94a3b8',
} as const

/** Secondary text in a light tooltip (slate-500, as before). */
export const LIGHT_MUTED = '#64748b'

/** The chart's background: none, the card shows through. */
export const CHART_BACKGROUND = 'transparent'

/** The tooltip's text size (12 px, as the charts always had). */
export const CHART_TOOLTIP_FONT_SIZE = 12

/**
 * The tooltip's colours: the popover's in dark mode, ECharts' own in light.
 * An ECharts `tooltip` fragment.
 */
export function chartTooltipTheme(dark: boolean): Record<string, unknown> {
  if (!dark) return {}
  return {
    backgroundColor: DARK_SURFACE.popover,
    borderColor: DARK_SURFACE.border,
    textStyle: { color: DARK_SURFACE.popoverText },
  }
}

/**
 * The time slider under the fermentation chart (an overview of the whole
 * batch with a draggable window), in dark mode; light keeps ECharts' own.
 * An ECharts `dataZoom` (slider) fragment.
 */
export function chartSliderTheme(dark: boolean): Record<string, unknown> {
  if (!dark) return {}
  return {
    borderColor: DARK_SURFACE.border,
    backgroundColor: 'rgba(148, 163, 184, 0.04)',
    fillerColor: 'rgba(148, 163, 184, 0.18)',
    dataBackground: {
      lineStyle: { color: '#64748b', opacity: 0.8 },
      areaStyle: { color: '#64748b', opacity: 0.15 },
    },
    selectedDataBackground: {
      lineStyle: { color: '#94a3b8' },
      areaStyle: { color: '#94a3b8', opacity: 0.25 },
    },
    handleStyle: { color: '#374151', borderColor: '#9ca3af' },
    moveHandleStyle: { color: '#4b5563', opacity: 0.6 },
    emphasis: {
      handleStyle: { borderColor: '#d1d5db' },
      moveHandleStyle: { color: '#9ca3af', opacity: 0.8 },
    },
  }
}
