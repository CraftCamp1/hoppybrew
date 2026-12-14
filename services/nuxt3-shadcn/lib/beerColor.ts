// Utility to map SRM/EBC values to an approximate glass color hex
// Color scale adapted from common SRM charts (light straw to black).

const SRM_HEX_SCALE: Record<number, string> = {
  1: '#f8f753',
  2: '#f6f513',
  3: '#f5f408',
  4: '#f5e50a',
  5: '#f3d613',
  6: '#f1c40f',
  7: '#efb509',
  8: '#efad0d',
  9: '#eaaf0f',
  10: '#e59c0b',
  11: '#e5981f',
  12: '#e08f1d',
  13: '#dd8c1f',
  14: '#d77f16',
  15: '#d77219',
  16: '#cf6b1a',
  17: '#c66013',
  18: '#be5714',
  19: '#b74f16',
  20: '#ae4a14',
  21: '#a94415',
  22: '#a63e14',
  23: '#a1371b',
  24: '#9c2f1b',
  25: '#962a1b',
  26: '#8e2516',
  27: '#871b12',
  28: '#7b1a12',
  29: '#701412',
  30: '#67110f',
  31: '#5e0c0d',
  32: '#520b0b',
  33: '#4b0a0a',
  34: '#3f0708',
  35: '#370607',
  36: '#2d0506',
  37: '#230404',
  38: '#1b0304',
  39: '#160304',
  40: '#0f0202',
}

/**
 * Converts an SRM/EBC-ish value to a hex color. Anything above 40 is capped.
 */
export function getBeerHexFromColor(value?: number | null): string {
  if (!value || Number.isNaN(value)) {
    return SRM_HEX_SCALE[6] // neutral pale
  }
  const srm = Math.min(Math.max(Math.round(value), 1), 40)
  return SRM_HEX_SCALE[srm] || SRM_HEX_SCALE[6]
}
