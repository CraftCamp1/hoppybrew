/**
 * What `composables/useUserPreferences.ts` exports and does, pinned before it
 * was split into `composables/userPreferences/` (#66).
 *
 * Every export is pinned: the names, the option lists and symbols, the pure
 * helpers over a broad set of inputs, the browser copies (written, read,
 * someone else's, broken), the sync / save / identity functions against a
 * stubbed `fetch` (loaded, refused, failed, overtaken, signed out), and what
 * `useUserPreferences()` returns: its names, its converters and formatters
 * under each unit, and its setters. At each step the snapshot holds the
 * requests, localStorage, the shared state, the toasts and the warnings. It
 * was recorded with the original file; the split must give the same snapshot.
 *
 * The composable's client-only wiring sits behind `import.meta.client`,
 * which vitest resolves to false, so its sync and save on the client are
 * pinned through the functions they call.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { isRef, ref } from 'vue'

import * as prefsModule from '@/composables/useUserPreferences'
import {
  CURRENCY_OPTIONS,
  CURRENCY_SYMBOLS,
  accountOf,
  cachedPreferencesFor,
  fetchInstallPreferences,
  keepsPreferencesLocal,
  mergedPreferences,
  onIdentityChange,
  ownChoicesFor,
  ownChoicesFrom,
  persistPreferences,
  resetPreferencesState,
  savePreferencesFor,
  sendInstallPreferences,
  syncPreferences,
  useUserPreferences,
  type PreferencesState,
} from '@/composables/useUserPreferences'

/** The test setup's stand-in for Nuxt's shared state. */
const nuxtGlobals = globalThis as unknown as { clearNuxtState?: () => void }

const URL = '/api/settings'
const VIEWER = { id: 2, role: 'viewer' as const }
const BREWER = { id: 1, role: 'brewer' as const }
const ADMIN = { id: 5, role: 'admin' as const }

type Answer = { status: number; body?: unknown } | Error

let log: unknown[] = []
let answers: Record<string, (() => Promise<Answer> | Answer)[]> = {}
let state: PreferencesState

const respond = (answer: Answer) => {
  if (answer instanceof Error) throw answer
  const ok = answer.status < 400
  return {
    ok,
    status: answer.status,
    statusText: ok ? 'OK' : 'Refused',
    json: async () => answer.body ?? {},
    text: async () => JSON.stringify(answer.body ?? {}),
    headers: new Headers({ 'content-type': 'application/json' }),
  } as unknown as Response
}

const toast = {
  error: (message: string, options?: unknown) => {
    log.push(['toast.error', message, options])
    return 0
  },
}

const storage = () =>
  Object.fromEntries(
    Object.keys(localStorage)
      .sort()
      .map((k) => [k, localStorage.getItem(k)])
  )

const snap = (label: string) => {
  const out = {
    label,
    log,
    storage: storage(),
    preferences: { ...state.preferences.value },
    install: { ...state.install.value },
  }
  log = []
  return out
}

beforeEach(() => {
  localStorage.clear()
  log = []
  answers = {}
  state = { preferences: ref(mergedPreferences({}, {})), install: ref({}) }
  resetPreferencesState(state)
  vi.spyOn(console, 'warn').mockImplementation((...args: unknown[]) => {
    log.push(['console.warn', String(args[0]), args[1] instanceof Error ? args[1].message : args[1]])
  })
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      log.push(['fetch', method, url, init?.headers, init?.body ? JSON.parse(String(init.body)) : undefined])
      const next = answers[method]?.shift()
      return respond(next ? await next() : { status: 200, body: {} })
    })
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('useUserPreferences module contract', () => {
  it('exports the same names and constants', () => {
    expect(Object.keys(prefsModule).sort()).toMatchSnapshot()
    const constants = Object.fromEntries(
      Object.entries(prefsModule).filter(([, v]) => typeof v !== 'function')
    )
    expect(constants).toMatchSnapshot()
    expect(CURRENCY_SYMBOLS.NOK).toBe('kr')
    // USD and CHF joined the list in 2.1.1.
    expect(CURRENCY_OPTIONS).toHaveLength(9)
    expect(CURRENCY_OPTIONS.map((o) => o.value)).toEqual(expect.arrayContaining(['USD', 'CHF']))
  })

  it('answers the pure helpers as before', () => {
    const users = [null, undefined, VIEWER, BREWER, ADMIN, { id: 9, role: 'guest' }, { id: 0, role: 'viewer' }, {}]
    expect(users.map((u) => [keepsPreferencesLocal(u as never), accountOf(u as never)])).toMatchSnapshot()

    const merged = [
      mergedPreferences({}, {}),
      mergedPreferences({ currency: 'NOK', volumeUnit: 'gallons' }, {}),
      mergedPreferences({ currency: 'NOK' }, { currency: 'CZK', gravityUnit: 'plato' }),
      mergedPreferences({ currency: 'NOK' }, { currency: 'CZK' }, { currency: 'DKK', colorUnit: 'srm' }),
    ]
    expect(merged).toMatchSnapshot()
    // A fresh object each time, never the defaults themselves.
    expect(mergedPreferences({}, {})).not.toBe(mergedPreferences({}, {}))

    const all = mergedPreferences({}, {})
    expect([
      ownChoicesFrom(all, {}),
      ownChoicesFrom({ ...all, currency: 'GBP', pressureUnit: 'bar' }, {}),
      ownChoicesFrom({ ...all, currency: 'GBP' }, { currency: 'GBP', weightUnit: 'lb' }),
      ownChoicesFrom({ ...all, weightUnit: 'kg' }, { weightUnit: 'lb' }),
    ]).toMatchSnapshot()
  })

  it('reads and writes the browser copies as before', async () => {
    const steps: unknown[] = []
    steps.push([cachedPreferencesFor(1), ownChoicesFor(1), cachedPreferencesFor(null)])
    for (const raw of [
      'not json',
      'null',
      '42',
      JSON.stringify({ account: 1 }),
      JSON.stringify({ account: 1, value: 'x' }),
      JSON.stringify({ account: '1', value: { currency: 'NOK' } }),
      JSON.stringify({ account: null, value: { currency: 'NOK' } }),
      JSON.stringify({ account: 1, value: { currency: 'SEK' } }),
      JSON.stringify({ currency: 'PLN' }),
    ]) {
      localStorage.setItem('hoppybrew-preferences-cache', raw)
      localStorage.setItem('hoppybrew-preferences-own', raw)
      steps.push([raw, cachedPreferencesFor(1), cachedPreferencesFor(null), ownChoicesFor(1), ownChoicesFor(null)])
    }
    localStorage.clear()

    const prefs = { ...mergedPreferences({}, {}), currency: 'NOK' as const, weightUnit: 'lb' as const }
    steps.push(['local', await persistPreferences(prefs, { url: URL, localOnly: true, install: { currency: 'NOK' }, account: 2 }), storage()])
    localStorage.clear()
    steps.push(['server', await persistPreferences(prefs, { url: URL, localOnly: false, install: {}, account: 1 }), storage(), log])
    log = []
    localStorage.clear()
    answers.PUT = [() => ({ status: 403, body: { detail: 'Viewers cannot change settings' } })]
    steps.push(['refused', await persistPreferences(prefs, { url: URL, localOnly: false, install: {}, account: 1 }), storage(), log])
    log = []
    answers.PUT = [() => new TypeError('Failed to fetch')]
    steps.push(['offline', await persistPreferences(prefs, { url: URL, localOnly: false, install: {}, account: null }), storage(), log])
    log = []

    answers.GET = [() => ({ status: 200, body: { currency: 'CZK' } })]
    steps.push(['fetch', await fetchInstallPreferences(URL), log])
    log = []
    steps.push(['send', await sendInstallPreferences(URL, prefs).then((r) => (r as Response).status), log])
    log = []

    // Storage that throws.
    const getItem = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('denied')
    })
    const setItem = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('quota')
    })
    steps.push(['broken storage', cachedPreferencesFor(1), await persistPreferences(prefs, { url: URL, localOnly: true, install: {}, account: 1 })])
    getItem.mockRestore()
    setItem.mockRestore()
    expect(steps).toMatchSnapshot()
  })

  it('syncs, saves and follows the identity as before', async () => {
    const steps: unknown[] = []

    localStorage.setItem('hoppybrew-user-preferences', JSON.stringify({ currency: 'PLN' }))
    localStorage.setItem('hoppybrew-user-preferences-own', JSON.stringify({ currency: 'PLN' }))
    localStorage.setItem('hoppybrew-preferences-cache', JSON.stringify({ account: 2, value: { currency: 'SEK', volumeUnit: 'gallons' } }))
    localStorage.setItem('hoppybrew-preferences-own', JSON.stringify({ account: 2, value: { volumeUnit: 'gallons' } }))
    answers.GET = [() => ({ status: 200, body: { currency: 'CZK', gravityUnit: 'plato' } })]
    await syncPreferences(state, VIEWER, URL)
    steps.push(snap('viewer synced'))

    await syncPreferences(state, VIEWER, URL)
    steps.push(snap('viewer synced again: nothing'))

    state.preferences.value = { ...state.preferences.value, weightUnit: 'lb' }
    steps.push(['viewer save', await savePreferencesFor(state, { ...state.preferences.value }, VIEWER, { url: URL, toast })])
    steps.push(snap('viewer saved'))

    steps.push(['save for someone else', await savePreferencesFor(state, { ...state.preferences.value }, BREWER, { url: URL, toast })])
    steps.push(snap('not saved for another account'))

    onIdentityChange(state, VIEWER, true, () => log.push('reload'))
    steps.push(snap('same identity'))
    onIdentityChange(state, BREWER, true, () => log.push('reload'))
    steps.push(snap('another identity loaded'))
    onIdentityChange(state, BREWER, false, () => log.push('reload'))
    steps.push(snap('identity loading'))
    onIdentityChange(state, null, false, () => log.push('reload'))
    steps.push(snap('signed out'))
    onIdentityChange(state, null, false, () => log.push('reload'))
    steps.push(snap('signed out again'))

    answers.GET = [() => ({ status: 200, body: null })]
    await syncPreferences(state, BREWER, URL)
    steps.push(snap('brewer synced, empty answer'))

    answers.PUT = [() => ({ status: 200, body: {} })]
    state.preferences.value = { ...state.preferences.value, currency: 'DKK' }
    steps.push(['brewer save', await savePreferencesFor(state, { ...state.preferences.value }, BREWER, { url: URL, toast })])
    steps.push(snap('brewer saved'))

    answers.PUT = [() => ({ status: 422, body: { detail: 'Unknown currency' } })]
    state.preferences.value = { ...state.preferences.value, currency: 'GBP' }
    steps.push(['brewer refused', await savePreferencesFor(state, { ...state.preferences.value }, BREWER, { url: URL, toast })])
    steps.push(snap('brewer refused'))

    // Overtaken: a newer save answers first.
    let release: (a: Answer) => void = () => {}
    answers.PUT = [() => new Promise<Answer>((resolve) => (release = resolve)), () => ({ status: 200 })]
    state.preferences.value = { ...state.preferences.value, currency: 'SEK' }
    const first = savePreferencesFor(state, { ...state.preferences.value }, BREWER, { url: URL, toast })
    state.preferences.value = { ...state.preferences.value, currency: 'NOK' }
    const second = savePreferencesFor(state, { ...state.preferences.value }, BREWER, { url: URL, toast })
    await second
    release({ status: 500, body: { detail: 'Down' } })
    steps.push(['overtaken', await first])
    steps.push(snap('older save failed after a newer one'))

    // Signed out while the load is out: its answer is dropped.
    answers.GET = [() => new Promise<Answer>((resolve) => (release = resolve))]
    const load = syncPreferences(state, ADMIN, URL)
    resetPreferencesState(state)
    release({ status: 200, body: { currency: 'PLN' } })
    await load
    steps.push(snap('load answered after a reset'))

    answers.GET = [() => new TypeError('Failed to fetch')]
    await syncPreferences(state, null, URL)
    steps.push(snap('nobody, offline'))

    expect(steps).toMatchSnapshot()
  })

  it('returns the same composable', () => {
    nuxtGlobals.clearNuxtState?.()
    const prefs = useUserPreferences()
    const shape = Object.fromEntries(
      Object.entries(prefs).map(([k, v]) => [k, isRef(v) ? 'ref' : typeof v === 'function' ? 'function' : v])
    )
    expect(Object.keys(prefs)).toMatchSnapshot()
    expect(shape).toMatchSnapshot()

    const numbers = [-40, 0, 1.005, 12.345, 20, 100, 1000.5]
    const conversions = numbers.map((n) => [
      prefs.convertTemperature(n, 'celsius', 'fahrenheit'),
      prefs.convertTemperature(n, 'fahrenheit', 'celsius'),
      prefs.convertTemperature(n, 'celsius', 'celsius'),
      prefs.convertVolume(n, 'liters', 'gallons'),
      prefs.convertVolume(n, 'gallons', 'liters'),
      prefs.convertVolume(n, 'gallons', 'gallons'),
      prefs.convertWeight(n, 'kg', 'lb'),
      prefs.convertWeight(n, 'lb', 'kg'),
      prefs.convertWeight(n, 'lb', 'lb'),
      prefs.platoToSG(n),
    ])
    const gravities = [0.99, 1, 1.048, 1.1].map((sg) => prefs.sgToPlato(sg))

    const formatted: unknown[] = []
    const formatAll = (label: string) =>
      formatted.push([
        label,
        { ...prefs.preferences.value },
        [12.3, 0, -5].map(prefs.formatTemperature),
        [23, 0.5].map(prefs.formatVolume),
        [4.5, 0].map(prefs.formatWeight),
        [1.048, 1.0123].map(prefs.formatGravity),
        [12.5, 0, 1234.567].map((n) => prefs.formatCurrency(n)),
        prefs.formatCurrency(3, 'USD'),
        prefs.getCurrencySymbol(),
        prefs.localOnly.value,
      ])
    formatAll('defaults')
    prefs.applyUnitSystem('imperial')
    formatAll('imperial')
    prefs.updatePreference('gravityUnit', 'plato')
    prefs.updatePreference('currency', 'CZK')
    formatAll('plato, CZK')
    prefs.updatePreference('currency', 'USD')
    formatAll('USD')
    prefs.applyUnitSystem('metric')
    formatAll('metric')
    prefs.updatePreference('currency', 'DKK')
    prefs.resetPreferences()
    formatAll('reset')
    prefs.loadPreferences()
    formatAll('loaded on the server side: nothing')

    // Another call shares the same state.
    const again = useUserPreferences()
    again.updatePreference('volumeUnit', 'gallons')
    formatAll('changed through another call')

    expect({ conversions, gravities, formatted, log, storage: storage() }).toMatchSnapshot()
    nuxtGlobals.clearNuxtState?.()
  })
})
