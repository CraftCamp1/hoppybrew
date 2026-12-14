/**
 * The water radar chart's status colours, light and dark (#716).
 *
 * Each colour is the 11 px ion label, its dot and its legend entry, so each
 * reads at 4.5:1 or better on the card and on the page in its own mode
 * (test/components/WaterRadarChartTheme.spec.ts). The old single set was
 * written for neither: "no target" grey was 3.5:1 on the dark card, and red,
 * blue and green were 3.3-3.8:1 on white.
 */
export type WaterStatus = 'in' | 'under' | 'over' | 'none'

export const WATER_STATUS_COLORS: Record<'light' | 'dark', Record<WaterStatus, string>> = {
  // red-600, blue-600, green-700, slate-500
  light: { over: '#dc2626', under: '#2563eb', in: '#15803d', none: '#64748b' },
  // red-400, blue-400, green-500, slate-400
  dark: { over: '#f87171', under: '#60a5fa', in: '#22c55e', none: '#94a3b8' },
}

/** The colour of an ion's status in the mode the chart is drawn in. */
export function waterStatusColor(status: WaterStatus, dark: boolean): string {
  return WATER_STATUS_COLORS[dark ? 'dark' : 'light'][status]
}
