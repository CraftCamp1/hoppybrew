import { describe, it, expect } from 'vitest'
import colors from 'tailwindcss/colors'
import useStatusColors, {
  getBatchStatusColor,
} from '@/composables/useStatusColors'

const STATUSES = ['planning', 'brewing', 'fermenting', 'conditioning', 'packaging', 'complete', 'archived']

/** The light-mode fill: the class without a variant. */
const lightClass = (classes: string) => classes.split(' ').filter((c) => !c.includes(':')).join(' ')

/** WCAG contrast of white text on a Tailwind `bg-<hue>-<shade>` class. */
const whiteContrastOn = (bgClass: string): number => {
  const [, hue, shade] = bgClass.match(/^bg-([a-z]+)-(\d+)$/) ?? []
  const hex = (colors as unknown as Record<string, Record<string, string>>)[hue]?.[shade]
  if (!hex) throw new Error(`not a Tailwind colour class: ${bgClass}`)
  const channel = (i: number) => {
    const v = parseInt(hex.slice(1 + i * 2, 3 + i * 2), 16) / 255
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4
  }
  const lum = 0.2126 * channel(0) + 0.7152 * channel(1) + 0.0722 * channel(2)
  return 1.05 / (lum + 0.05)
}

describe('getBatchStatusColor', () => {
  it('maps each known batch status to its color class', () => {
    // #719: the light fills are one step darker than they were (sky-500 under
    // "Fermenting" was 2.8:1), the same hues.
    expect(lightClass(getBatchStatusColor('planning'))).toBe('bg-slate-500')
    expect(lightClass(getBatchStatusColor('brewing'))).toBe('bg-amber-700')
    expect(lightClass(getBatchStatusColor('fermenting'))).toBe('bg-sky-700')
    expect(lightClass(getBatchStatusColor('conditioning'))).toBe('bg-purple-600')
    expect(lightClass(getBatchStatusColor('packaging'))).toBe('bg-emerald-700')
    expect(lightClass(getBatchStatusColor('complete'))).toBe('bg-green-700')
    expect(lightClass(getBatchStatusColor('archived'))).toBe('bg-gray-500')
  })

  // #719: the white label reaches WCAG AA in light mode too.
  it.each(STATUSES)('the white %s label reads at 4.5:1 on its light-mode fill', (status) => {
    expect(whiteContrastOn(lightClass(getBatchStatusColor(status)))).toBeGreaterThanOrEqual(4.5)
  })

  it('was 2.8:1 under "Fermenting" on sky-500', () => {
    expect(whiteContrastOn('bg-sky-500')).toBeLessThan(3)
  })

  it('falls back to slate for unknown or empty statuses', () => {
    expect(getBatchStatusColor('not-a-status')).toBe(getBatchStatusColor('planning'))
    expect(getBatchStatusColor('')).toBe(getBatchStatusColor('planning'))
  })

  // #180: the badge's label is white. In dark mode it must reach WCAG AA
  // (4.5:1); "fermenting" on sky-500 was 2.8:1.
  it.each(STATUSES)('the white %s label reads at 4.5:1 on its dark-mode fill', (status) => {
    const classes = getBatchStatusColor(status).split(' ')
    const dark = classes.find((c) => c.startsWith('dark:bg-'))?.slice('dark:'.length)
    const fill = dark ?? lightClass(classes.join(' '))
    expect(whiteContrastOn(fill)).toBeGreaterThanOrEqual(4.5)
  })
})

describe('useStatusColors', () => {
  it('exposes getBatchStatusColor', () => {
    const { getBatchStatusColor: fn } = useStatusColors()
    expect(fn('brewing')).toBe(getBatchStatusColor('brewing'))
  })
})
