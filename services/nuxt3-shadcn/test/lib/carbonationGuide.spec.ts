/**
 * The carbonation guide's choices (`lib/carbonationGuide.ts`): which style
 * family a style name falls in, what to aim for and at what temperature when
 * the batch says nothing, and how the answer is worded.
 */
import { describe, expect, it } from 'vitest'
import {
  CARBONATION_DAYS,
  FALLBACK_CO2_VOLUMES,
  formatKegTemp,
  guideSentence,
  showsCarbonationGuide,
  styleCo2Family,
  suggestedKegTemp,
  suggestedTarget,
} from '@/lib/carbonationGuide'

describe('styleCo2Family', () => {
  it.each([
    ['American IPA', 'american'],
    ['Double IPA', 'american'],
    ['New England IPA', 'american'],
    ['American Pale Ale', 'american'],
    ['American Wheat Beer', 'american'],
    ['Weissbier', 'wheat'],
    ['Weißbier', 'wheat'],
    ['Dunkles Weissbier', 'wheat'],
    ['Weizenbock', 'wheat'],
    ['Berliner Weisse', 'wheat'],
    ['Witbier', 'belgian'],
    ['Belgian IPA', 'belgian'],
    ['Saison', 'belgian'],
    ['Belgian Tripel', 'belgian'],
    ['Irish Stout', 'stout'],
    ['Imperial Stout', 'stout'],
    ['Baltic Porter', 'stout'],
    ['Best Bitter', 'british'],
    ['English IPA', 'british'],
    ['Irish Red Ale', 'british'],
    ['Scottish Export', 'british'],
    ['German Pils', 'lager'],
    ['Märzen', 'lager'],
    ['Munich Dunkel', 'lager'],
    ['Kölsch', 'lager'],
    ['Czech Premium Pale Lager', 'lager'],
  ])('%s is %s', (name, family) => {
    expect(styleCo2Family(name)?.key).toBe(family)
  })

  it('matches nothing for an unknown style or none', () => {
    expect(styleCo2Family('Mead')).toBeNull()
    expect(styleCo2Family(null)).toBeNull()
    expect(styleCo2Family('')).toBeNull()
  })
})

describe('suggestedTarget', () => {
  it('takes the batch target first, with the style range beside it', () => {
    const t = suggestedTarget({ target_co2_volumes: 2.6, recipe: { style_name: 'American IPA' } })
    expect(t).toMatchObject({ volumes: 2.6, source: 'batch', range: { min: 2.3, max: 2.7 } })
  })

  it('falls back to the style family', () => {
    const t = suggestedTarget({ recipe: { style_name: 'Hefeweizen' } })
    expect(t).toMatchObject({ volumes: 3.5, source: 'style', range: { min: 3.0, max: 4.0 } })
    expect(t.family?.label).toBe('Wheat beers')
  })

  it('falls back to 2.4 with the general range', () => {
    const t = suggestedTarget({ recipe: { style_name: 'Mead' } })
    expect(t).toMatchObject({ volumes: FALLBACK_CO2_VOLUMES, source: 'default', range: { min: 2.2, max: 2.7 } })
    expect(suggestedTarget(null).volumes).toBe(2.4)
  })
})

describe('suggestedKegTemp', () => {
  it('takes the conditioning temperature, then the packaging record\'s, then 3 °C', () => {
    // One temperature for a kegged beer (2.3.0): the keg's is the conditioning one.
    expect(suggestedKegTemp({ carb_temp_c: 4, conditioning_temp_c: 2 })).toEqual({ tempC: 2, source: 'conditioning' })
    expect(suggestedKegTemp({ carb_temp_c: 4 })).toEqual({ tempC: 4, source: 'carb' })
    expect(suggestedKegTemp({})).toEqual({ tempC: 3, source: 'default' })
  })

  it('reads 0 °C as a temperature, not as nothing', () => {
    expect(suggestedKegTemp({ carb_temp_c: 0 })).toEqual({ tempC: 0, source: 'carb' })
  })
})

describe('wording', () => {
  it('says Celsius, or Fahrenheit with the stored Celsius beside it', () => {
    expect(formatKegTemp(3)).toBe('3 °C')
    expect(formatKegTemp(3, 'fahrenheit')).toBe('37.4 °F (3 °C)')
  })

  it('names the pressure, the temperature and the time', () => {
    expect(guideSentence('10.9 psi (0.75 bar)', 10.94, '3 °C')).toBe(
      'Set the regulator to 10.9 psi (0.75 bar) and keep the kegs at 3 °C; ' +
        `at that setting it takes about ${CARBONATION_DAYS.min}–${CARBONATION_DAYS.max} days to carbonate.`
    )
  })

  it('does not tell anyone to set a pressure below zero', () => {
    expect(guideSentence('-2 psi (-0.14 bar)', -2, '20 °C')).toContain('without any pressure')
  })
})

describe('showsCarbonationGuide', () => {
  it('is for conditioning and packaged batches that may be force-carbonated', () => {
    expect(showsCarbonationGuide({ status: 'conditioning' })).toBe(true)
    expect(showsCarbonationGuide({ status: 'packaging', package_type: 'keg', carbonation_method: 'forced' })).toBe(true)
    expect(showsCarbonationGuide({ status: 'packaging', package_type: 'both' })).toBe(true)
  })

  it('is not for bottles, priming, a still beer or a finished batch', () => {
    expect(showsCarbonationGuide({ status: 'packaging', package_type: 'bottles' })).toBe(false)
    expect(showsCarbonationGuide({ status: 'conditioning', carbonation_method: 'priming' })).toBe(false)
    expect(showsCarbonationGuide({ status: 'packaging', carbonation_method: 'none' })).toBe(false)
    expect(showsCarbonationGuide({ status: 'complete' })).toBe(false)
    expect(showsCarbonationGuide({ status: 'fermenting' })).toBe(false)
  })
})
