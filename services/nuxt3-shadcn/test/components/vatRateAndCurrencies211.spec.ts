/**
 * 2.1.1, from a fresh-install test:
 *
 * - The VAT rate is the install's setting (Settings > User Preferences),
 *   blank by default. It was a fixed 20 % default nobody could change, and
 *   the shopping list's cards said "VAT 20%" whatever the install's rate.
 *   With no rate set the cards name none.
 * - USD and CHF are on the currency lists, and every listed currency
 *   formats with its symbol.
 */
import { afterEach, describe, expect, it } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import UserPreferencesCard from '@/components/settings/UserPreferencesCard.vue'
import ShoppingListStats from '@/components/inventory/shopping-list/ShoppingListStats.vue'
import { shoppingListStats } from '@/composables/shoppingList'
import { SUPPORTED_CURRENCIES, currencyOptionLabel } from '@/composables/useCurrency'
import { useUserPreferences } from '@/composables/useUserPreferences'
import {
  CURRENCY_OPTIONS,
  CURRENCY_SYMBOLS,
  DEFAULT_PREFERENCES,
  parseVatRateInput,
  vatFraction,
} from '@/composables/userPreferences/options'
import type { WantedItem } from '@/composables/useInventoryLedger'
import { specGlobals } from '../utils/specGlobals'

let wrapper: VueWrapper | null = null

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
})

const signedInAs = (role: string) => {
  specGlobals.clearNuxtState?.()
  specGlobals.useState<unknown>('current-user', () => null).value = { id: 1, username: role, role }
}

describe('the VAT rate setting', () => {
  it('is blank by default', () => {
    expect(DEFAULT_PREFERENCES.vatRate).toBeNull()
  })

  it('reads a box as a percentage, blank as none, anything else as not a rate', () => {
    expect(parseVatRateInput('')).toBeNull()
    expect(parseVatRateInput('  ')).toBeNull()
    expect(parseVatRateInput('21')).toBe(21)
    expect(parseVatRateInput('7,7 %')).toBe(7.7)
    expect(parseVatRateInput('0')).toBe(0)
    expect(parseVatRateInput('-1')).toBeUndefined()
    expect(parseVatRateInput('101')).toBeUndefined()
    expect(parseVatRateInput('lots')).toBeUndefined()
  })

  it('becomes a fraction for the totals', () => {
    expect(vatFraction(21)).toBeCloseTo(0.21)
    expect(vatFraction('19')).toBeCloseTo(0.19)
    expect(vatFraction(null)).toBeNull()
    expect(vatFraction(undefined)).toBeNull()
    expect(vatFraction('nonsense')).toBeNull()
  })

  it('is set by a brewer, and cleared with a blank box', async () => {
    // Saving goes through the preferences' own save (a PUT of the whole
    // set, tested in useUserPreferences.spec); here the value it saves.
    signedInAs('brewer')
    wrapper = mount(UserPreferencesCard, { global: { stubs: { Icon: true } } })
    await flushPromises()

    const box = wrapper.get('[data-testid="vat-rate"]')
    expect((box.element as HTMLInputElement).value).toBe('')
    expect(box.attributes('placeholder')).toBe('None')
    await box.setValue('21')
    await box.trigger('blur')
    expect(useUserPreferences().preferences.value.vatRate).toBe(21)

    await box.setValue('')
    await box.trigger('keydown', { key: 'Enter' })
    expect(useUserPreferences().preferences.value.vatRate).toBeNull()
  })

  it('says so for a box that is not a rate, and keeps the old one', async () => {
    signedInAs('brewer')
    wrapper = mount(UserPreferencesCard, { global: { stubs: { Icon: true } } })
    await flushPromises()

    const box = wrapper.get('[data-testid="vat-rate"]')
    await box.setValue('lots')
    await box.trigger('blur')
    expect(wrapper.get('[data-testid="vat-rate-error"]').text()).toContain('percentage from 0 to 100')
    expect(useUserPreferences().preferences.value.vatRate).toBeNull()
  })

  it('cannot be changed by a viewer', async () => {
    signedInAs('viewer')
    wrapper = mount(UserPreferencesCard, { global: { stubs: { Icon: true } } })
    await flushPromises()
    expect(wrapper.get('[data-testid="vat-rate"]').attributes('disabled')).toBeDefined()
  })
})

describe('the shopping list’s cards and the VAT rate', () => {
  const wanted = (cost: number): WantedItem =>
    ({ id: 1, quantity: 1, priority: 'normal', status: 'wanted', estimated_cost: cost, created_at: '', updated_at: '' }) as WantedItem

  const cards = (installRate: number | null) =>
    mount(ShoppingListStats, {
      props: { stats: shoppingListStats([wanted(100)], new Map(), installRate) },
      global: { stubs: { Icon: true } },
    }).text()

  it('name no rate when none is set', () => {
    const text = cards(null)
    expect(text).not.toContain('VAT 20%')
    expect(text).not.toMatch(/VAT \d/)
    expect(text).toContain('100,00')
  })

  it('name the install’s rate when one is set', () => {
    const text = cards(0.21)
    expect(text).toContain('121,00')
    expect(text).toContain('VAT 21%: 21,00')
    expect(text).not.toContain('VAT 20%')
  })
})

describe('the currencies', () => {
  it('offer USD and CHF in Settings and on the product and supplier pickers', () => {
    expect(CURRENCY_OPTIONS.map((o) => o.value)).toEqual(expect.arrayContaining(['USD', 'CHF']))
    expect(SUPPORTED_CURRENCIES.map((c) => c.code)).toEqual(expect.arrayContaining(['USD', 'CHF']))
    expect(CURRENCY_SYMBOLS.USD).toBe('$')
    expect(CURRENCY_SYMBOLS.CHF).toBe('CHF')
  })

  it('label a currency whose symbol is its code once', () => {
    expect(currencyOptionLabel({ code: 'CHF', symbol: 'CHF' })).toBe('CHF')
    expect(currencyOptionLabel({ code: 'USD', symbol: '$' })).toBe('$ USD')
  })

  it('format every listed currency with its symbol', () => {
    for (const { value } of CURRENCY_OPTIONS) {
      const text = new Intl.NumberFormat('en-US', { style: 'currency', currency: value }).format(1234.5)
      expect(text).toMatch(/1,234\.50/)
    }
    expect(new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(3)).toBe('$3.00')
    expect(new Intl.NumberFormat('en-US', { style: 'currency', currency: 'CHF' }).format(3)).toMatch(/^CHF\s3\.00$/)
  })

  it('show in the preferences’ own formatter', () => {
    signedInAs('brewer')
    const prefs = useUserPreferences()
    prefs.updatePreference('currency', 'CHF')
    expect(prefs.formatCurrency(3)).toMatch(/^CHF\s3\.00$/)
    expect(prefs.getCurrencySymbol()).toBe('CHF')
    prefs.updatePreference('currency', 'USD')
    expect(prefs.formatCurrency(3)).toBe('$3.00')
  })
})
