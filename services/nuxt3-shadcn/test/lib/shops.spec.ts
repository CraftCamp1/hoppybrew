/** Countries, and which shops deliver to the brewer. */
import { afterEach, describe, expect, it } from 'vitest'
import { countryFlag, countryName, countryOptions } from '@/lib/countries'
import { deliversTo, deliveryCountries, shopHost, supplierFrom, type ListedShop } from '@/lib/shops'
import { setLanguage } from '@/lib/translate'

const PRICE = { tiers: [{ up_to_kg: null, price: 5 }], free_from: null, malt_max_kg: null }

describe('where a shop delivers', () => {
  it('goes by what somebody said, even when that is nowhere', () => {
    expect(deliversTo({ country_code: 'AT', delivers_to: ['AT', 'SK'] }, 'SK')).toBe(true)
    expect(deliversTo({ country_code: 'SK', delivers_to: [] }, 'SK')).toBe(false)
    expect(deliversTo({ country_code: 'AT', delivers_to: ['AT'], delivery: PRICE }, 'SK')).toBe(false)
  })

  it('else by its own country, and by a delivery price the brewer entered', () => {
    expect(deliversTo({ country_code: 'sk' }, 'SK')).toBe(true)
    expect(deliversTo({ country_code: 'HU' }, 'SK')).toBe(false)
    expect(deliveryCountries({ country_code: 'HU', delivery: PRICE }, 'SK')).toEqual(['HU', 'SK'])
  })

  it('leaves nobody out until the brewer chose a country', () => {
    expect(deliversTo({ country_code: 'HU', delivers_to: ['HU'] }, null)).toBe(true)
  })
})

describe('the public list', () => {
  it('knows a shop again by its address', () => {
    expect(shopHost('https://www.shop.example/eshop')).toBe(shopHost('https://shop.example'))
    expect(shopHost('no address')).toBe('')
  })

  it('saves the price for the country of the brewer only', () => {
    const shop: ListedShop = { name: 'A', website_url: 'https://a.example', country_code: 'CZ', currency: 'CZK', delivers_to: ['CZ', 'SK'], delivery: { SK: PRICE }, checked: null }
    expect(supplierFrom(shop, 'SK').delivery).toEqual(PRICE)
    expect(supplierFrom(shop, 'CZ')).toMatchObject({ delivery: null, delivers_to: ['CZ', 'SK'], is_active: true })
  })
})

describe('countries', () => {
  afterEach(() => setLanguage('en'))

  it('are named in the language of the app, in its order', () => {
    expect(countryName('SK')).toBe('Slovakia')
    expect(countryFlag('sk')).toBe('🇸🇰')
    expect(countryName('nonsense')).toBe('nonsense')
    const english = countryOptions().map(({ value }) => value)
    expect(english.indexOf('AT')).toBeLessThan(english.indexOf('SK'))
    setLanguage('sk')
    expect(countryName('AT')).toBe('Rakúsko')
    const slovak = countryOptions().map(({ value }) => value)
    expect(slovak.indexOf('HU')).toBeLessThan(slovak.indexOf('AT'))
  })

  it('always have the one that is stored', () => {
    expect(countryOptions('jp', null).map(({ value }) => value)).toContain('JP')
  })
})
