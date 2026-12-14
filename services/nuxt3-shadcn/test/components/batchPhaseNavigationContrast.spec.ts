/**
 * The batch page's phase navigation is readable in both themes (#719).
 *
 * The phase labels sit on the page's card. In light mode the phases still to
 * come were gray-400 (2.5:1), the finished ones green-600 (3.3:1) and the
 * current one amber-600 (3.2:1); WCAG AA asks 4.5:1 of text. The icons in
 * the circles are graphics: 3:1 against their circle.
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import colors from 'tailwindcss/colors'
import BatchPhaseNavigation from '@/components/batch/BatchPhaseNavigation.vue'
import { hsl, luminance, themeVariables } from '../theme/themeFile'

const light = themeVariables(':root')
const dark = themeVariables('.dark')

/** Relative luminance of a Tailwind colour class (`text-green-700`, `bg-white`). */
const classLuminance = (cls: string): number => {
  const name = cls.replace(/^(dark:)?(text|bg)-/, '')
  if (name === 'white') return 1
  const [, hue, shade] = name.match(/^([a-z]+)-(\d+)$/) ?? []
  const hex = (colors as unknown as Record<string, Record<string, string>>)[hue]?.[shade]
  if (!hex) throw new Error(`not a Tailwind colour class: ${cls}`)
  const channel = (i: number) => {
    const v = parseInt(hex.slice(1 + i * 2, 3 + i * 2), 16) / 255
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4
  }
  return 0.2126 * channel(0) + 0.7152 * channel(1) + 0.0722 * channel(2)
}

const ratio = (a: number, b: number) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)

/** The colour class a list of classes applies in one theme. */
const colourIn = (classes: string[], prefix: 'text' | 'bg', theme: 'light' | 'dark'): string => {
  const plain = classes.find((c) => new RegExp(`^${prefix}-([a-z]+-\\d+|white)$`).test(c))
  const darkClass = classes.find((c) => c.startsWith(`dark:${prefix}-`))
  const picked = theme === 'dark' && darkClass ? darkClass : plain
  if (!picked) throw new Error(`no ${prefix} colour in "${classes.join(' ')}"`)
  return picked
}

const mountNav = () =>
  mount(BatchPhaseNavigation, {
    // Planning and Brewing are done, Fermentation is current, the rest to come.
    // `Icon` from '#components' is the test setup's <span data-icon>.
    props: { currentPhase: 'fermenting', viewingPhase: null },
  })

const PHASES = {
  planning: 'finished',
  brewing: 'finished',
  fermenting: 'current',
  conditioning: 'upcoming',
  packaging: 'upcoming',
  complete: 'upcoming',
} as const

describe('the phase labels', () => {
  const wrapper = mountNav()

  it.each(Object.entries(PHASES))('%s (%s) reads at 4.5:1 on the light card and page', (key) => {
    const label = wrapper.get(`[data-testid="phase-nav-${key}"] p`)
    const lum = classLuminance(colourIn(label.classes(), 'text', 'light'))
    for (const surface of ['card', 'background'] as const) {
      expect(ratio(lum, luminance(hsl(light[surface]))), `on --${surface}`).toBeGreaterThanOrEqual(4.5)
    }
  })

  it.each(Object.entries(PHASES))('%s (%s) reads at 4.5:1 on the dark card and page', (key) => {
    const label = wrapper.get(`[data-testid="phase-nav-${key}"] p`)
    const lum = classLuminance(colourIn(label.classes(), 'text', 'dark'))
    for (const surface of ['card', 'background'] as const) {
      expect(ratio(lum, luminance(hsl(dark[surface]))), `on --${surface}`).toBeGreaterThanOrEqual(4.5)
    }
  })

  it('the viewed phase reads at 4.5:1 too', () => {
    const viewed = mount(BatchPhaseNavigation, {
      props: { currentPhase: 'fermenting', viewingPhase: 'conditioning' },
    }).get('[data-testid="phase-nav-conditioning"] p')
    for (const theme of ['light', 'dark'] as const) {
      const vars = theme === 'light' ? light : dark
      const lum = classLuminance(colourIn(viewed.classes(), 'text', theme))
      expect(ratio(lum, luminance(hsl(vars.card))), theme).toBeGreaterThanOrEqual(4.5)
    }
  })

  it('were below AA before (#719)', () => {
    for (const old of ['text-gray-400', 'text-green-600', 'text-amber-600']) {
      expect(ratio(classLuminance(old), 1), old).toBeLessThan(4.5)
    }
  })
})

describe('the phase icons', () => {
  const wrapper = mountNav()

  it.each(Object.entries(PHASES))('%s (%s) stands out 3:1 from its circle in both themes', (key) => {
    const circle = wrapper.get(`[data-testid="phase-nav-${key}"] > div`)
    const icon = circle.get('[data-icon]')
    for (const theme of ['light', 'dark'] as const) {
      const fill = classLuminance(colourIn(circle.classes(), 'bg', theme))
      const ink = classLuminance(colourIn(icon.classes(), 'text', theme))
      expect(ratio(fill, ink), theme).toBeGreaterThanOrEqual(3)
    }
  })
})
