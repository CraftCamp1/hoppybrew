/**
 * The carbonation "battery": a keg (or bottle) glyph that fills from the
 * bottom with the estimate, the figures beside it marked as an estimate, and
 * what they are made from on demand.
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import CarbonationBattery from '@/components/batch/conditioning/CarbonationBattery.vue'
import type { EstimateFormat } from '@/lib/carbonationEstimate'
import {
  BOTTLE_ESTIMATE,
  EQUAL_KEGS_ESTIMATE,
  KEGS_ESTIMATE,
  KEG_ESTIMATE,
  SHORT_ESTIMATE,
} from '../utils/carbonationEstimates'

const format: EstimateFormat = {
  date: (iso) => iso.slice(0, 10),
  temperature: (c) => `${c} °C`,
  pressure: (psi) => `${psi} psi`,
}
const mountBattery = (estimate = KEG_ESTIMATE) =>
  mount(CarbonationBattery, { props: { estimate, format } })

const level = (wrapper: ReturnType<typeof mountBattery>) => {
  const rect = wrapper.get('[data-testid="carbonation-level"]')
  return { y: Number(rect.attributes('y')), height: Number(rect.attributes('height')) }
}

describe('CarbonationBattery', () => {
  it('fills from the bottom, in step with the estimate', () => {
    const full = level(mountBattery({ ...KEG_ESTIMATE, current_volumes: 2.5 }))
    const half = level(mountBattery({ ...KEG_ESTIMATE, current_volumes: 1.25 }))
    const empty = level(mountBattery({ ...KEG_ESTIMATE, current_volumes: 0 }))
    expect(full).toEqual({ y: 4, height: 22 })
    expect(half).toEqual({ y: 15, height: 11 })
    expect(empty).toEqual({ y: 26, height: 0 })
  })

  it('never overfills past the target', () => {
    expect(level(mountBattery({ ...KEG_ESTIMATE, current_volumes: 3.2 }))).toEqual({ y: 4, height: 22 })
  })

  it('is a keg for kegs and a bottle for bottles', () => {
    const keg = mountBattery().get('[data-testid="carbonation-glyph"] clipPath')
    const bottle = mountBattery(BOTTLE_ESTIMATE).get('[data-testid="carbonation-glyph"] clipPath')
    expect(keg.find('rect').exists()).toBe(true)
    expect(bottle.find('path').exists()).toBe(true)
    expect(bottle.find('rect').exists()).toBe(false)
  })

  it('marks the figures as an estimate', () => {
    const text = mountBattery().text().replace(/\s+/g, ' ')
    expect(text).toContain('≈ 2.39 of 2.5 vol · 95 %')
    expect(text).toContain('ready ~2026-12-22')
    expect(text).toContain('(estimate)')
  })

  it('warns instead of dating when the keg settles short', () => {
    const wrapper = mountBattery(SHORT_ESTIMATE)
    expect(wrapper.attributes('data-outcome')).toBe('short')
    const outlook = wrapper.get('[data-testid="carbonation-outlook"]')
    expect(outlook.text()).toBe('at 7.25 psi and 3 °C it settles at 2.0 vol, short of the target')
    expect(outlook.classes().join(' ')).toContain('text-warn')
  })

  it('explains itself while hovered or after a tap, and not otherwise', async () => {
    const wrapper = mountBattery()
    const button = wrapper.get('[data-testid="carbonation-battery-button"]')
    expect(wrapper.find('[data-testid="carbonation-basis"]').exists()).toBe(false)
    await button.trigger('mouseenter')
    expect(wrapper.get('[data-testid="carbonation-basis"]').text()).toContain('an estimate, not a measurement')
    await button.trigger('mouseleave')
    expect(wrapper.find('[data-testid="carbonation-basis"]').exists()).toBe(false)
    await button.trigger('click')
    expect(button.attributes('aria-expanded')).toBe('true')
    expect(wrapper.find('[data-testid="carbonation-basis"]').exists()).toBe(true)
  })

  describe('a record that lists its kegs', () => {
    const fills = (wrapper: ReturnType<typeof mountBattery>) =>
      wrapper.findAll('[data-testid="carbonation-glyph"]').map((glyph) => glyph.attributes('data-fill'))

    it('draws one keg per keg, each filled by its own carbonation', () => {
      const wrapper = mountBattery(KEGS_ESTIMATE)
      // Two full kegs at 2.04 of 2.5 vol, the half-full one ahead at 2.33.
      expect(fills(wrapper)).toEqual(['0.82', '0.82', '0.93'])
      expect(wrapper.findAll('[data-testid="carbonation-glyph"]').map((g) => g.attributes('aria-label'))).toEqual([
        'Keg 1: 82 % of the target',
        'Keg 2: 82 % of the target',
        'Keg 3: 93 % of the target',
      ])
    })

    it('gives each fill level one line of figures, led by the litres', () => {
      const wrapper = mountBattery(KEGS_ESTIMATE)
      const groups = wrapper.findAll('[data-testid="carbonation-keg-group"]')
      expect(groups.map((group) => group.text().replace(/\s+/g, ' '))).toEqual([
        '2 × 19 L ≈ 2.04 vol · 82 %, ready ~2026-12-21',
        '9.5 L ≈ 2.33 vol · 93 %, ready ~2026-12-18',
      ])
      expect(groups.map((group) => group.findAll('[data-testid="carbonation-glyph"]').length)).toEqual([2, 1])
      // The dates are the groups' own, so there is no line for all of them.
      expect(wrapper.find('[data-testid="carbonation-outlook"]').exists()).toBe(false)
      expect(wrapper.get('[data-testid="carbonation-estimate-note"]').text()).toBe('(estimate, target 2.5 vol)')
    })

    it('keeps equal kegs on one line', () => {
      const wrapper = mountBattery(EQUAL_KEGS_ESTIMATE)
      const groups = wrapper.findAll('[data-testid="carbonation-keg-group"]')
      expect(groups).toHaveLength(1)
      expect(groups[0]!.text().replace(/\s+/g, ' ')).toBe('3 × 19 L ≈ 2.04 vol · 82 %, ready ~2026-12-21')
      expect(fills(wrapper)).toEqual(['0.82', '0.82', '0.82'])
    })

    it('says once where the regulator leaves every keg', () => {
      const wrapper = mountBattery({
        ...KEGS_ESTIMATE,
        settles_at_volumes: 2.0,
        outcome: 'short',
        ready_at: null,
        conditions: SHORT_ESTIMATE.conditions,
        kegs: KEGS_ESTIMATE.kegs!.map((keg) => ({ ...keg, outcome: 'short' as const, ready_at: null })),
      })
      expect(wrapper.findAll('[data-testid="carbonation-keg-outlook"]')).toHaveLength(0)
      expect(wrapper.findAll('[data-testid="carbonation-keg-group"]').map((g) => g.text().replace(/\s+/g, ' '))).toEqual([
        '2 × 19 L ≈ 2.04 vol · 82 %',
        '9.5 L ≈ 2.33 vol · 93 %',
      ])
      const outlook = wrapper.get('[data-testid="carbonation-outlook"]')
      expect(outlook.text()).toBe('at 7.25 psi and 3 °C it settles at 2.0 vol, short of the target')
      expect(outlook.classes().join(' ')).toContain('text-warn')
    })

    it('explains the kegs in the popover', async () => {
      const wrapper = mountBattery(KEGS_ESTIMATE)
      await wrapper.get('[data-testid="carbonation-battery-button"]').trigger('click')
      expect(wrapper.get('[data-testid="carbonation-basis"]').text()).toContain('each keg has its own date')
    })

    it('draws the one glyph it always did without kegs listed', () => {
      const wrapper = mountBattery(KEG_ESTIMATE)
      expect(wrapper.findAll('[data-testid="carbonation-glyph"]')).toHaveLength(1)
      expect(wrapper.find('[data-testid="carbonation-keg-group"]').exists()).toBe(false)
      expect(wrapper.get('[data-testid="carbonation-estimate-note"]').text()).toBe('(estimate)')
      expect(wrapper.get('[data-testid="carbonation-amount"]').text()).toBe('≈ 2.39 of 2.5 vol')
    })
  })
})
