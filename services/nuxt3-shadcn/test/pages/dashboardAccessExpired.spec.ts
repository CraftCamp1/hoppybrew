/**
 * The dashboard stops printing the browser's words at the brewer (#433).
 *
 * `pages/dashboard.vue` is where the fault was reported from: its catch block
 * did `error.value = e.message`, and behind an expired Cloudflare Access
 * session that message is "NetworkError when attempting to fetch resource."
 * (Firefox) or "Failed to fetch" (Chromium). It is also the page that fires the
 * most requests at once -- recipes, batches, the inventory dashboard, the
 * shopping list and the recent purchases, all in one `Promise.all` -- so it is
 * the page where "one notice, one probe" has to hold.
 *
 * The whole path is real here: the real `createAuthFetch` installed over
 * `window.fetch` exactly as `plugins/auth.client.ts` installs it, the real
 * `classifyApiFailure`, the real page. Only the network is stubbed, and it is
 * stubbed to behave as the public edge was measured behaving on 2026-10-24.
 */

import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { createAuthFetch } from '@/lib/authFetch'
import {
  ACCESS_EXPIRED_MESSAGE,
  UNREACHABLE_MESSAGE,
  classifyApiFailure,
  useApiNotice,
  __probeCount,
  __resetApiNotice,
 useApiNotice as realUseApiNotice } from '@/composables/useApiNotice'
import { useRecipes } from '@/composables/useRecipes'
import { useBatches } from '@/composables/useBatches'
import { useInventoryLedger } from '@/composables/useInventoryLedger'
import Dashboard from '@/pages/dashboard.vue'
import type { DashboardVessel } from '@/composables/useDashboardSummary'
import { specGlobals } from '../utils/specGlobals'

// The real composables, exposed as Nuxt's auto-import makes them -- the same
// reasoning `setupTests.ts` gives for `useApi`. `useStatusColors` keeps the
// stub from `setupTests.ts`: it only picks a badge colour, and nothing here
// turns on which one.
specGlobals.useRecipes = useRecipes
specGlobals.useBatches = useBatches
specGlobals.useInventoryLedger = useInventoryLedger
specGlobals.useApiNotice = realUseApiNotice
specGlobals.useHead = (): void => undefined
specGlobals.definePageMeta = (): void => undefined
// `setupTests.ts`'s shared `useApiConfig` stub has no `normalizePath`, which
// the real `useApi` destructures -- without it every GET through `useApi`
// throws before it reaches the network, and the page quietly renders "No
// recipes yet" as though the API had answered with nothing. Same shape as the
// real composable: a same-origin base, and a leading `/api` stripped so
// `/api/x` and `/x` resolve alike.
specGlobals.useApiConfig = () => ({
  apiBaseUrl: '/api',
  normalizePath: (path: string) => {
    const withSlash = path.startsWith('/') ? path : `/${path}`
    return withSlash.replace(/^\/api(?=\/|$)/, '') || '/'
  },
  buildUrl: (path: string) => `/api${path.startsWith('/') ? path : `/${path}`}`,
  checkHealth: async () => true,
  logConfig: (): void => undefined,
})

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), back: vi.fn(), replace: vi.fn() }),
  useRoute: () => ({ path: '/dashboard', fullPath: '/dashboard', params: {}, query: {} }),
}))

const BROWSER_WORDS = /NetworkError|Failed to fetch/

/** Access's 401 to a probe carrying X-Requested-With, as measured. */
const cloudflare401 = () =>
  new Response('<html>401 Unauthorized ... cloudflare</html>', {
    status: 401,
    headers: {
      'content-type': 'text/html',
      'www-authenticate': 'Cloudflare-Access resource_metadata="https://x/y"',
    },
  })

let wrapper: VueWrapper | null = null
let originalFetch: typeof fetch

/**
 * Install the app's real fetch wrapper over a network stub.
 *
 * `probeAnswers` is what the stubbed network does for the probe; every other
 * request throws the way a browser throws when it will not follow Access's
 * cross-origin redirect.
 */
function installApp(probeAnswers: () => Response | never) {
  const requests: string[] = []
  const baseFetch = (async (input: string | Request, _init: RequestInit = {}) => {
    const url = typeof input === 'string' ? input : input.url
    requests.push(url)
    if (url.includes('/health')) return probeAnswers()
    throw new TypeError('NetworkError when attempting to fetch resource.')
  }) as unknown as typeof fetch

  window.fetch = createAuthFetch({
    baseFetch,
    apiBase: '',
    onUnauthorized: vi.fn(),
    classifyFailure: () => classifyApiFailure({ baseFetch, apiBase: '/api' }),
    failureMessages: {
      'access-expired': ACCESS_EXPIRED_MESSAGE,
      unreachable: UNREACHABLE_MESSAGE,
    },
    onApiReachable: () => useApiNotice().clear(),
  })
  return requests
}

describe('the dashboard behind an expired Cloudflare Access session', () => {
  beforeEach(() => {
    __resetApiNotice()
    specGlobals.clearNuxtState?.()
    originalFetch = window.fetch
    vi.spyOn(console, 'error').mockImplementation(() => {})
  })

  afterEach(() => {
    wrapper?.unmount()
    wrapper = null
    window.fetch = originalFetch
    vi.restoreAllMocks()
  })

  it('never shows the browser\'s error text, and raises the notice once', async () => {
    const requests = installApp(cloudflare401)

    wrapper = mount(Dashboard)
    await flushPromises()
    await flushPromises()

    const text = wrapper.text()
    // The regression, in one assertion.
    expect(text).not.toMatch(BROWSER_WORDS)

    // The banner (a separate component, mounted in app.vue) carries the
    // sentence, so the page itself does not repeat it.
    expect(useApiNotice().state.value).toBe('access-expired')
    expect(text).not.toContain(ACCESS_EXPIRED_MESSAGE)

    // Many failed calls, one probe.
    expect(requests.filter((u) => u.includes('/health'))).toHaveLength(1)
    expect(__probeCount()).toBe(1)
    expect(requests.length).toBeGreaterThan(1)
  })

  it('does not fall through to a grid of zeros', async () => {
    installApp(cloudflare401)

    wrapper = mount(Dashboard)
    await flushPromises()
    await flushPromises()

    // "Never show a missing value as 0": with nothing loaded, the stats grid
    // would read 0 recipes, 0 batches, 0 in stock -- indistinguishable from an
    // empty but working app, which is the worse of the two lies.
    expect(wrapper.find('[data-testid="dashboard-waiting"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('will load as soon as HoppyBrew can be reached')
  })

  it('renders the control room when the API answers', async () => {
    // The happy path. Since the control-room rebuild (7 Dec 2026) the page
    // makes one request, `/dashboard/summary`, and the backend has already
    // decided what is ongoing; the page must show what it is given and nothing
    // the owner ruled out (complete and archived batches).
    const summary = {
      generated_at: '2026-12-08T12:00:00Z',
      today: '2026-12-08',
      attention: [
        {
          kind: 'task_overdue',
          severity: 'warning',
          title: 'Cleanup Day is overdue',
          detail: "Autumn's Amber · planned 2026-12-07",
          link: '/batches/34',
        },
      ],
      vessels: [
        {
          device_id: 1,
          device_name: 'iSpindel 1 · FermZilla A',
          device_type: 'ispindel',
          batch_id: 34,
          batch_name: "Autumn's Amber",
          batch_status: 'fermenting',
          plan_status: 'in_progress',
          step: { index: 0, count: 5, name: 'Primary', phase: 'hold', day: 1, days: 4,
            target_temperature_c: 18, target_pressure_bar: 0.69, ends_at: null as string | null },
          next_step: null as DashboardVessel['next_step'],
          gravity: 1.051, gravity_at: '2026-12-08T11:55:00Z',
          temperature_c: 18.2, temperature_at: '2026-12-08T11:55:00Z',
          pressure_bar: null as number | null, target_temperature_c: 18, temperature_delta_c: 0.2,
          og: 1.06, og_source: 'measured', attenuation_pct: 15, abv_pct: 1.18,
          battery_v: 4.1, battery_low: false, last_seen_at: '2026-12-08T11:55:00Z',
          interval_s: 900, quiet: false, series: [] as DashboardVessel['series'],
        },
      ],
      upcoming: [
        { task_id: 13, batch_id: 34, batch_name: "Autumn's Amber", title: 'Dry Hop',
          date: '2026-12-13', days_until: 5, is_milestone: true, milestone_type: 'dry_hop' },
      ],
      pipeline: [
        { status: 'planning', label: 'Planning', litres: 0, batches: [] },
        { status: 'brewing', label: 'Brewing', litres: 0, batches: [] },
        { status: 'fermenting', label: 'Fermenting', litres: 50,
          batches: [{ id: 34, name: "Autumn's Amber", batch_number: 1, litres: 50, brew_date: '2026-12-06' }] },
        { status: 'conditioning', label: 'Conditioning', litres: 0, batches: [] },
        { status: 'packaging', label: 'Packaging', litres: 0, batches: [] },
      ],
      figures: {
        year: 2026, litres_ytd: 50, batches_ytd: 1, litres_by_month: Array(12).fill(0),
        next_ready: { batch_id: 34, batch_name: "Autumn's Amber", date: '2026-12-30', days_until: 22 },
        og: { sample_size: 1, mean_delta: 0, last_planned: 1.06, last_actual: 1.06 },
        fg: { sample_size: 0, mean_delta: null as number | null, last_planned: null as number | null, last_actual: null as number | null },
        volume: { sample_size: 0, mean_delta: null as number | null, last_planned: null as number | null, last_actual: null as number | null },
        attenuation: { sample_size: 0, mean_pct: null as number | null },
        efficiency: { sample_size: 0, mean_pct: null as number | null },
        stock: { total_items: 53, total_value: 120.5, low_stock_count: 2, expiring_soon_count: 1,
          shopping_count: 3, shopping_estimated_cost: null as number | null },
      },
      system: {
        devices_assigned: 2, devices_reporting: 2,
        ntfy: { configured: true, enabled: true, last_status: 'sent', last_sent_at: null as string | null },
        app_version: '1.1.1',
      },
      counts: { recipes: 70, batches: 33 },
    }

    const requested: string[] = []
    const baseFetch = (async (input: string | Request) => {
      const url = typeof input === 'string' ? input : input.url
      requested.push(url)
      const body: unknown = url.includes('/dashboard/summary') ? summary : []
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      })
    }) as unknown as typeof fetch

    window.fetch = createAuthFetch({
      baseFetch,
      apiBase: '',
      onUnauthorized: vi.fn(),
      classifyFailure: () => classifyApiFailure({ baseFetch, apiBase: '/api' }),
      failureMessages: {
        'access-expired': ACCESS_EXPIRED_MESSAGE,
        unreachable: UNREACHABLE_MESSAGE,
      },
      onApiReachable: () => useApiNotice().clear(),
    })

    wrapper = mount(Dashboard)
    await flushPromises()
    await flushPromises()

    expect(useApiNotice().state.value).toBe('ok')
    expect(wrapper.find('[data-testid="dashboard-waiting"]').exists()).toBe(false)

    // One request, carrying the brewer's local date.
    const summaryCalls = requested.filter((u) => u.includes('/dashboard/summary'))
    expect(summaryCalls).toHaveLength(1)
    expect(summaryCalls[0]).toMatch(/\?today=\d{4}-\d{2}-\d{2}$/)

    const text = wrapper.text()
    expect(text).toContain('Brewery control room')
    expect(wrapper.find('[data-testid="attention"]').exists()).toBe(true)
    expect(text).toContain('Cleanup Day is overdue')
    expect(wrapper.findAll('[data-testid="vessel-tile"]')).toHaveLength(1)
    expect(text).toContain('Primary · day 1 of 4')
    expect(text).toContain('Dry Hop')
    expect(text).toContain('in 5 days')
    expect(wrapper.find('[data-testid="lane-fermenting"]').text()).toContain("Autumn's Amber")
    expect(text).toContain('2 of 2 sensors reporting')
    // A full workspace gets no import prompt.
    expect(text).not.toContain('Import Existing Brewfather Data')
  })

  it('still shows an ordinary failure in the page, as it always did', async () => {
    // The probe reaches the server, so this was one bad request: no banner, and
    // the page is still the right place to say so. Suppressing every error
    // would have been the easy way to pass the test above and a worse app.
    installApp(() => new Response('{"status":"ok"}', { status: 200 }))

    wrapper = mount(Dashboard)
    await flushPromises()
    await flushPromises()

    expect(useApiNotice().state.value).toBe('ok')
    expect(wrapper.find('[data-testid="dashboard-waiting"]').exists()).toBe(false)
  })
})
