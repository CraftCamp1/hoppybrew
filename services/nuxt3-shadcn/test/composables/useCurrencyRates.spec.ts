/**
 * Exchange rates come from the app's own API, and only when a price is
 * actually converted (#639).
 *
 * `useCurrency` used to ask api.exchangerate-api.com from the browser every
 * time a component using it mounted, so every visitor's browser called a
 * third party. Now it asks `GET /currency/rates` on the app's API, for the
 * currencies a conversion needs, once per page session; until the answer
 * arrives, or when there is none, its fixed rates apply.
 *
 * The composable keeps its state at module level (shared by every component),
 * so each test imports a fresh copy.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'

type FetchMock = ReturnType<typeof vi.fn>

const freshUseCurrency = async () => {
  vi.resetModules()
  return (await import('@/composables/useCurrency')).useCurrency
}

const answer = (status: number, body: unknown) => ({
  ok: status >= 200 && status < 300,
  status,
  statusText: '',
  headers: new Headers({ 'content-type': 'application/json' }),
  json: async () => body,
  text: async () => JSON.stringify(body),
  clone() {
    return this
  },
})

const urls = (fetchMock: FetchMock) => fetchMock.mock.calls.map((call) => String(call[0]))

let fetchMock: FetchMock

beforeEach(() => {
  localStorage.removeItem('displayCurrency')
  fetchMock = vi.fn(async () => answer(200, { base: 'EUR', rates: { CZK: 24.5, DKK: 7.45 } }))
  vi.stubGlobal('fetch', fetchMock)
})
afterEach(() => vi.unstubAllGlobals())

describe('useCurrency exchange rates (#639)', () => {
  it('asks nobody when a component mounts and every price is in EUR', async () => {
    const useCurrency = await freshUseCurrency()
    let formatted = ''
    const Prices = defineComponent({
      setup() {
        const { formatPrice } = useCurrency()
        formatted = formatPrice(12.5, 'EUR')
        return () => h('span', formatted)
      },
    })

    mount(Prices)
    await flushPromises()

    expect(formatted).toBe('€12.50')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('asks the app API, not a third party, for the currencies a conversion needs', async () => {
    const useCurrency = await freshUseCurrency()
    const { convertCurrency, formatPrice } = useCurrency()

    // The fixed rate answers at once...
    expect(convertCurrency(252.5, 'CZK', 'EUR')).toBeCloseTo(10, 6)
    formatPrice(100, 'DKK')
    await flushPromises()

    // ...one request for both currencies, on the app's own origin...
    expect(urls(fetchMock)).toEqual([
      'http://localhost:8000/currency/rates?currencies=CZK,DKK',
    ])
    expect(urls(fetchMock).some((u) => u.includes('exchangerate-api'))).toBe(false)

    // ...and the API's rates replace the fixed ones.
    expect(convertCurrency(245, 'CZK', 'EUR')).toBeCloseTo(10, 6)
    expect(convertCurrency(10, 'EUR', 'DKK')).toBeCloseTo(74.5, 6)

    // Asked once per page session.
    convertCurrency(1, 'CZK', 'DKK')
    await flushPromises()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('keeps the fixed rates, and does not ask again, when the API cannot answer', async () => {
    fetchMock.mockImplementation(async () => answer(503, { detail: 'down' }))
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const useCurrency = await freshUseCurrency()
    const { convertCurrency } = useCurrency()

    convertCurrency(1, 'CZK', 'EUR')
    await flushPromises()
    expect(convertCurrency(252.5, 'CZK', 'EUR')).toBeCloseTo(10, 6)

    await flushPromises()
    expect(fetchMock).toHaveBeenCalledTimes(1)
    warn.mockRestore()
  })

  it('keeps the fixed rate for a currency the API left out', async () => {
    fetchMock.mockImplementation(async () => answer(200, { base: 'EUR', rates: {} }))
    const useCurrency = await freshUseCurrency()
    const { convertCurrency } = useCurrency()

    convertCurrency(1, 'CZK', 'EUR')
    await flushPromises()
    expect(convertCurrency(252.5, 'CZK', 'EUR')).toBeCloseTo(10, 6)
  })
})
