/**
 * The water radar chart's status colours, light and dark (#716).
 *
 * Each colour is the 11 px ion label, its dot and its legend entry, so each
 * reads at 4.5:1 or better on the card and on the page in its own mode
 * (test/components/WaterRadarChartTheme.spec.ts).
 */
import { palette } from '@/lib/palette'

export type WaterStatus = 'in' | 'under' | 'over' | 'none'

const statusColours = (dark: boolean): Record<WaterStatus, string> => {
  const colours = palette(dark)
  return { over: colours.badText, under: colours.waterText, in: colours.goodText, none: colours.mutedForeground }
}

export const WATER_STATUS_COLORS: Record<'light' | 'dark', Record<WaterStatus, string>> = {
  light: statusColours(false),
  dark: statusColours(true),
}

/** The colour of an ion's status in the mode the chart is drawn in. */
export function waterStatusColor(status: WaterStatus, dark: boolean): string {
  return WATER_STATUS_COLORS[dark ? 'dark' : 'light'][status]
}
