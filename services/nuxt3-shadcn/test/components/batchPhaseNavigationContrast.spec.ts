/**
 * The batch page's phase navigation is readable in both themes (#719), and
 * each phase wears the colour of its own stage (docs/colours.md).
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import BatchPhaseNavigation from '@/components/batch/BatchPhaseNavigation.vue'
import { labelContrast, type ThemeName } from '../theme/classColours'

const THEMES: ThemeName[] = ['light', 'dark']

// Planning and Brewing are done, Fermentation is current, the rest to come.
const mountNav = (viewingPhase: 'brewing' | 'conditioning' | null = null) =>
  mount(BatchPhaseNavigation, { props: { currentPhase: 'fermenting', viewingPhase } })

const PHASES = {
  planning: 'finished',
  brewing: 'finished',
  fermenting: 'current',
  conditioning: 'upcoming',
  complete: 'upcoming',
} as const

describe('the phase navigation', () => {
  const wrapper = mountNav()

  it.each(Object.entries(PHASES))('the label of %s (%s) reads at 4.5:1', (key) => {
    const label = wrapper.get(`[data-testid="phase-nav-${key}"] p`)
    for (const theme of THEMES) {
      for (const surface of ['card', 'background']) {
        expect(labelContrast(label.classes(), theme, surface), `${theme} ${surface}`).toBeGreaterThanOrEqual(4.5)
      }
    }
  })

  it.each(Object.entries(PHASES))('the icon of %s (%s) stands out from its circle', (key) => {
    const circle = wrapper.get(`[data-testid="phase-nav-${key}"] > div`)
    for (const theme of THEMES) {
      expect(labelContrast(circle.classes(), theme), theme).toBeGreaterThanOrEqual(3)
    }
  })

  const circle = (nav: ReturnType<typeof mountNav>, key: string) =>
    nav.get(`[data-testid="phase-nav-${key}"] > div`).classes()

  it('fills the current phase, outlines a finished one and leaves the rest plain', () => {
    expect(circle(wrapper, 'fermenting')).toContain('bg-stage-fermenting')
    expect(circle(wrapper, 'brewing')).toEqual(expect.arrayContaining(['bg-card', 'border-stage-brewing']))
    expect(circle(wrapper, 'conditioning')).toContain('bg-muted')
  })

  it('marks the phase you are looking at with a ring, and keeps its colour', () => {
    const nav = mountNav('brewing')
    expect(circle(nav, 'brewing')).toEqual(expect.arrayContaining(['border-stage-brewing', 'ring-4']))
    expect(circle(nav, 'fermenting')).toContain('bg-stage-fermenting')
    expect(circle(nav, 'fermenting')).not.toContain('ring-4')
  })
})
