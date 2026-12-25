/**
 * Reset to Defaults in a fresh browser (#568 item 1).
 *
 * The shared state used to be seeded with the `DEFAULT_PREFERENCES` object
 * itself, so the first unit change in a browser with nothing stored wrote into
 * the defaults, and Reset then put the brewer's own choice back as "default"
 * -- and sent it to `PUT /settings`.
 *
 * `savePreferences` sends `preferences.value` as the body, behind
 * `import.meta.client`, which vitest resolves to false (see the note in
 * useAuthSession.spec.ts). So what is asserted is the object that would be
 * the body; the request itself cannot be observed here.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  fetchInstallPreferences,
  keepsPreferencesLocal,
  mergedPreferences,
  ownChoicesFrom,
  ownChoicesFor,
  cachedPreferencesFor,
  persistPreferences,
  useUserPreferences,
} from '@/composables/useUserPreferences'
import { specGlobals } from '../utils/specGlobals'

declare const useState: <T>(key: string, init?: () => T) => { value: T }

const TRUE_DEFAULTS = {
  unitSystem: 'metric',
  currency: 'EUR',
  gravityUnit: 'sg',
  temperatureUnit: 'celsius',
  volumeUnit: 'liters',
  weightUnit: 'kg',
  colorUnit: 'ebc',
  // Which pressure unit is said first; both are always shown (12 Dec 2026).
  pressureUnit: 'psi',
  // The install's VAT rate: none until it is set (2.1.1).
  vatRate: null,
  country: null,
}

beforeEach(() => {
  specGlobals.clearNuxtState?.()
})

describe('Reset to Defaults', () => {
  it('goes back to metric after choosing imperial in a fresh browser', () => {
    const prefs = useUserPreferences()
    expect(prefs.preferences.value).toEqual(TRUE_DEFAULTS)

    prefs.applyUnitSystem('imperial')
    expect(prefs.preferences.value.volumeUnit).toBe('gallons')

    prefs.resetPreferences()
    expect(prefs.preferences.value).toEqual(TRUE_DEFAULTS)
  })

  it('is not changed by a single preference either', () => {
    const prefs = useUserPreferences()
    prefs.updatePreference('currency', 'DKK')
    prefs.updatePreference('gravityUnit', 'plato')

    prefs.resetPreferences()
    expect(prefs.preferences.value).toEqual(TRUE_DEFAULTS)
  })

  it('keeps the VAT rate and the country: they are not display units (2.1.1)', () => {
    const prefs = useUserPreferences()
    prefs.updatePreference('country', 'SK')
    prefs.updatePreference('vatRate', 21)
    prefs.applyUnitSystem('imperial')
    prefs.resetPreferences()
    expect(prefs.preferences.value).toEqual({ ...TRUE_DEFAULTS, vatRate: 21, country: 'SK' })
  })

  it('leaves the defaults alone for the next page load', () => {
    useUserPreferences().applyUnitSystem('imperial')

    // A new page load starts from the defaults again, not from the last choice.
    specGlobals.clearNuxtState()
    expect(useUserPreferences().preferences.value).toEqual(TRUE_DEFAULTS)
  })
})

// ---------------------------------------------------------------------------
// Who may change the install's preferences (#568)
// ---------------------------------------------------------------------------

describe('a viewer keeps their choices in this browser', () => {
  let calls: { url: string; init?: RequestInit }[]
  let answer: { ok: boolean; status: number; body: unknown }

  beforeEach(() => {
    calls = []
    answer = { ok: true, status: 200, body: { currency: 'DKK' } }
    localStorage.clear()
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        calls.push({ url, init })
        return {
          ok: answer.ok,
          status: answer.status,
          statusText: answer.ok ? 'OK' : 'Forbidden',
          json: async () => answer.body,
          text: async () => JSON.stringify(answer.body),
          headers: new Headers({ 'content-type': 'application/json' }),
        } as unknown as Response
      })
    )
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('decides by role: a viewer or an unknown role keeps it local, a writer or nobody does not', () => {
    expect(keepsPreferencesLocal({ role: 'viewer' })).toBe(true)
    expect(keepsPreferencesLocal({ role: 'something new' as any })).toBe(true)
    expect(keepsPreferencesLocal({ role: 'brewer' })).toBe(false)
    expect(keepsPreferencesLocal({ role: 'admin' })).toBe(false)
    // Auth off: /auth/me has nobody to return, and the API takes the PUT.
    expect(keepsPreferencesLocal(null)).toBe(false)
  })

  it('sends nothing for a viewer and keeps only what differs from the install', async () => {
    const prefs = mergedPreferences({}, { currency: 'DKK' }, { gravityUnit: 'plato' })
    const { where } = await persistPreferences(prefs, {
      url: '/api/settings',
      localOnly: true,
      install: { currency: 'DKK' },
      account: 2,
    })

    expect(where).toBe('local')
    expect(calls).toEqual([])
    expect(ownChoicesFor(2)).toEqual({ gravityUnit: 'plato' })
    // Marked as viewer 2's: nobody else is started from them (#660).
    expect(ownChoicesFor(1)).toEqual({})
    expect(cachedPreferencesFor(1)).toEqual({})
  })

  it("puts a writer's choice to the server through useApi's request helper", async () => {
    const prefs = mergedPreferences({}, {}, { currency: 'NOK' })
    const { where } = await persistPreferences(prefs, {
      url: '/api/settings',
      localOnly: false,
      install: {},
      account: 1,
    })

    expect(where).toBe('server')
    expect(calls).toHaveLength(1)
    expect(calls[0].url).toBe('/api/settings')
    expect(calls[0].init?.method).toBe('PUT')
    expect(JSON.parse(String(calls[0].init?.body))).toEqual(prefs)
    expect(ownChoicesFor(1)).toEqual({})
    expect(cachedPreferencesFor(1)).toEqual(prefs)
  })

  it("does not reject when the server refuses, and keeps nothing in the browser", async () => {
    answer = { ok: false, status: 403, body: { detail: 'Insufficient permissions' } }
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const result = await persistPreferences(mergedPreferences({}, {}, { currency: 'NOK' }), {
      url: '/api/settings',
      localOnly: false,
      install: {},
      account: 1,
    })
    expect(result).toEqual({ where: 'failed', message: 'Insufficient permissions' })
    expect(cachedPreferencesFor(1)).toEqual({})
    expect(warn).toHaveBeenCalled()
    warn.mockRestore()
  })

  it('reads the install preferences with a GET through the same helper', async () => {
    expect(await fetchInstallPreferences('/api/settings')).toEqual({ currency: 'DKK' })
    expect(calls[0].url).toBe('/api/settings')
    expect(calls[0].init?.method).toBeUndefined()
  })

  it("lays a viewer's own choices over the install's, and the install's over the browser copy", () => {
    expect(
      mergedPreferences(
        { currency: 'GBP', volumeUnit: 'gallons' },
        { currency: 'DKK' },
        { gravityUnit: 'plato' }
      )
    ).toEqual({
      ...TRUE_DEFAULTS,
      currency: 'DKK',
      volumeUnit: 'gallons',
      gravityUnit: 'plato',
    })
    expect(
      ownChoicesFrom({ ...TRUE_DEFAULTS, currency: 'DKK' } as any, { currency: 'DKK' })
    ).toEqual({})
    expect(ownChoicesFrom({ ...TRUE_DEFAULTS } as any, { currency: 'DKK' })).toEqual({
      currency: 'EUR',
    })
  })

  it("says it is local only for a viewer, and Reset goes back to the install's", () => {
    useState<unknown>('current-user', () => null).value = { id: 2, username: 'vera', role: 'viewer' }
    useState<unknown>('install-preferences', () => ({})).value = { currency: 'DKK' }
    const prefs = useUserPreferences()
    expect(prefs.localOnly.value).toBe(true)

    prefs.updatePreference('gravityUnit', 'plato')
    prefs.resetPreferences()
    expect(prefs.preferences.value).toEqual({ ...TRUE_DEFAULTS, currency: 'DKK' })
  })

  it('is not local only for a brewer', () => {
    useState<unknown>('current-user', () => null).value = { id: 1, username: 'bo', role: 'brewer' }
    expect(useUserPreferences().localOnly.value).toBe(false)
  })
})

describe('pressure unit (12 Dec 2026)', () => {
  it('is psi first by default, bar on request, and kept out of the metric/imperial preset', () => {
    const prefs = useUserPreferences()
    expect(prefs.preferences.value.pressureUnit).toBe('psi')
    prefs.updatePreference('pressureUnit', 'bar')
    // Both units are shown either way: the preset does not reorder them.
    prefs.applyUnitSystem('imperial')
    expect(prefs.preferences.value.pressureUnit).toBe('bar')
    expect(prefs.PRESSURE_OPTIONS.map((o) => o.value)).toEqual(['psi', 'bar'])
  })
})
