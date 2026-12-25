/**
 * Colours and axis ids of the combined fermentation chart (part of
 * `composables/useFermentationSeries`; the rules for which colour means what
 * are in its header).
 */
import { PALETTE } from '@/lib/palette'
import type { ReadingSource } from './sources'

const { light, dark } = PALETTE

/**
 * Categorical colours for sources, in fixed order: devices in id order, then
 * "Manual". From the app's palette (docs/colours.md) and checked with it: the
 * four stay apart on the card in both themes, for colour-blind readers too,
 * and the legend and the readings table name every one.
 */
export const SOURCE_COLORS = {
  light: { devices: [light.malt, light.water, light.hop], manual: light.yeast },
  dark: { devices: [dark.malt, dark.water, dark.hop], manual: dark.yeast },
} as const

/**
 * Colour per metric, used when only one source is drawn: gravity is the malt
 * that is being eaten, temperature brick, pressure blue, pH green.
 */
export const METRIC_COLORS = {
  gravity: light.malt,
  temperature: light.temperature,
  ph: light.ph,
  pressure: light.water,
} as const

export const METRIC_COLORS_DARK = {
  gravity: dark.malt,
  temperature: dark.temperature,
  ph: dark.ph,
  pressure: dark.water,
} as const

/** The plan's target lines: neutral, so the measured lines stay in front. */
export const TARGET_COLORS = {
  temperature: light.mutedForeground,
  pressure: light.neutral,
} as const

export const TARGET_COLORS_DARK = {
  temperature: dark.neutral,
  pressure: dark.mutedForeground,
} as const

/** The "now" line: the amber that marks where you are in the menu too. */
export const nowColours = (isDark: boolean) =>
  isDark ? { line: dark.here, text: dark.hereText } : { line: light.here, text: light.hereText }

/**
 * The colour of each source, keyed by `source.key`, over the full list. Devices
 * take the device slots in id order; a fourth device and beyond repeat the last
 * slot (a batch has never had more than two fermenters, and a ninth generated
 * hue is worse than a repeat that the legend disambiguates).
 */
export function sourceColors(sources: ReadingSource[], isDark = false): Map<string, string> {
  const palette = isDark ? SOURCE_COLORS.dark : SOURCE_COLORS.light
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
