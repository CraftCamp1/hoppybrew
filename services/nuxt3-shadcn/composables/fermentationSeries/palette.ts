/**
 * Colours and axis ids of the combined fermentation chart (part of
 * `composables/useFermentationSeries`; the rules for which colour means what
 * are in its header).
 */
import type { ReadingSource } from './sources'

/**
 * Categorical colours for sources, in fixed order (dataviz reference palette:
 * orange, blue, aqua for devices in id order, violet for "Manual"). Validated
 * with the skill's script: light on #ffffff, dark on the chart's #1f2937. The
 * light orange and aqua sit under 3:1 contrast, which the legend and the
 * readings table (identity never by colour alone) answer for.
 */
export const SOURCE_COLORS = {
  light: { devices: ['#f47230', '#257de0', '#00b894'], manual: '#6a4ce2' },
  dark: { devices: ['#e76624', '#338ced', '#00a888'], manual: '#9887ef' },
} as const

/**
 * Colour per metric, used when only one source is drawn. Same palette and
 * order, so a lone iSpindel's gravity is the blue a second fermenter would be --
 * no clash, because then there is no second fermenter.
 */
export const METRIC_COLORS = {
  gravity: '#257de0',
  temperature: '#f47230',
  ph: '#00b894',
  pressure: '#6a4ce2',
} as const

export const METRIC_COLORS_DARK = {
  gravity: '#338ced',
  temperature: '#e76624',
  ph: '#00a888',
  pressure: '#9887ef',
} as const

/** The plan's target lines: neutral grey, so the measured lines stay in front. */
export const TARGET_COLORS = {
  temperature: '#64748b',
  pressure: '#94a3b8',
} as const

/**
 * The colour of each source, keyed by `source.key`, over the full list. Devices
 * take the device slots in id order; a fourth device and beyond repeat the last
 * slot (a batch has never had more than two fermenters, and a ninth generated
 * hue is worse than a repeat that the legend disambiguates).
 */
export function sourceColors(sources: ReadingSource[], dark = false): Map<string, string> {
  const palette = dark ? SOURCE_COLORS.dark : SOURCE_COLORS.light
  const colors = new Map<string, string>()
  let index = 0
  for (const source of sources) {
    if (source.deviceId == null) {
      colors.set(source.key, palette.manual)
    } else {
      colors.set(source.key, palette.devices[Math.min(index, palette.devices.length - 1)])
      index++
    }
  }
  return colors
}

/**
 * The value axes, referred to by id rather than position: an axis is only
 * there when it has something to show (no empty pH axis on a batch nobody took
 * a pH of), so its index moves with the data and an id does not.
 */
export const AXIS_IDS = {
  gravity: 'gravity-axis',
  temperature: 'temperature-axis',
  ph: 'ph-axis',
  pressure: 'pressure-axis',
} as const
