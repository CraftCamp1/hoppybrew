/**
 * The carbonation "battery": a keg (or bottle) glyph that fills from the
 * bottom with the estimate, the figures beside it marked as an estimate, and
 * what they are made from on demand.
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import CarbonationBattery from '@/components/batch/conditioning/CarbonationBattery.vue'
import type { EstimateFormat } from '@/lib/carbonationEstimate'
import { BOTTLE_ESTIMATE, KEG_ESTIMATE, SHORT_ESTIMATE } from '../utils/carbonationEstimates'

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
    expect(outlook.classes().join(' ')).toContain('amber')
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
})
