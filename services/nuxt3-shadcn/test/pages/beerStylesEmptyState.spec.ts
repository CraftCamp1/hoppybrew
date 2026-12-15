/**
 * The beer-style list with no styles at all: what every fresh install shows,
 * because HoppyBrew ships no style list and downloads one on request.
 *
 * Before 2.1.0 it said "Import styles to get started." while the one way in
 * was "Refresh from Source" behind the ⋮ menu, and a stray "0 styles:" sat
 * above it. Now the empty state explains where styles come from and that the
 * server needs internet access, a writer gets a "Load styles" button that
 * starts the same refresh, a viewer gets the explanation only, and a failed
 * download (most often an offline server) is said in plain words.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import BeerStylesLoadPanel from '@/components/beer-styles/BeerStylesLoadPanel.vue'
import { BEER_STYLE_OFFLINE_MESSAGE, beerStyleLoadError, type BeerStyleRefreshRun } from '@/composables/beerStyleList'
import { clearCurrentUser } from '@/composables/useCurrentUser'
import { useUserPreferences } from '@/composables/useUserPreferences'
import { useViewMode } from '@/composables/useViewMode'
import BeerStylesPage from '@/pages/beer-styles/index.vue'

const OFFLINE_RUN: BeerStyleRefreshRun = {
  id: 1,
  status: 'failed',
  finished_at: '2026-12-15T08:00:00Z',
  error_message:
    "HTTPSConnectionPool(host='www.worldbeercup.org', port=443): Max retries exceeded with url: /compete/beer-styles/ " +
    "(Caused by NameResolutionError(\"Failed to resolve 'www.worldbeercup.org'\"))",
}

const STUBS = { Icon: true, BeerGlass: true, NuxtLink: true }

let wrapper: VueWrapper<any> | null = null

/**
 * Answers the page's reads: `/auth/me` as `role` (null: auth off, 401),
 * no styles and no sources, `run` as the last refresh. A POST to
 * `/refresh-beer-styles` is queued.
 */
function serve(role: string | null, run: BeerStyleRefreshRun | null = null) {
  const fetchMock = vi.fn(async (input: unknown, init?: RequestInit) => {
    const url = String(input)
    let status = 200
    let body: unknown = []
    if (url.includes('/auth/me')) {
      if (role) body = { id: 1, username: 'u', role, is_active: true }
      else status = 401
    } else if (url.includes('/refresh-beer-styles/status')) {
      body = run
    } else if (url.includes('/refresh-beer-styles') && init?.method === 'POST') {
      body = { message: 'queued', task_id: '2' }
    }
    return {
      ok: status < 300,
      status,
      statusText: '',
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => body,
      text: async () => JSON.stringify(body),
    }
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

async function mountPage() {
  wrapper = mount(BeerStylesPage, {
    global: { stubs: STUBS, config: { warnHandler: () => {} } },
    attachTo: document.body,
  })
  await flushPromises()
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  clearCurrentUser()
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useUserPreferences', useUserPreferences)
  vi.stubGlobal('useViewMode', useViewMode)
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('the beer-style list with no styles', () => {
  it('explains where styles come from, with no stray "0 styles:"', async () => {
    serve('brewer')
    const page = await mountPage()

    const empty = page.get('[data-testid="list-empty"]')
    expect(empty.text()).toContain('No beer styles yet')
    expect(empty.text()).toContain('worldbeercup.org')
    expect(empty.text()).toContain('needs internet access')
    expect(page.text()).not.toContain('0 styles:')
    expect(page.text()).not.toContain('Import styles to get started')
  })

  it('offers a brewer "Load styles", which starts the style download', async () => {
    const fetchMock = serve('brewer')
    const page = await mountPage()

    const button = page.get('[data-testid="beer-styles-load"]')
    expect(button.text()).toContain('Load styles')
    vi.useFakeTimers()
    await button.trigger('click')
    await flushPromises()

    const posts = fetchMock.mock.calls.filter(
      ([url, init]) => String(url).endsWith('/refresh-beer-styles') && init?.method === 'POST'
    )
    expect(posts).toHaveLength(1)
  })

  it('offers an admin the button too, and nobody signed in when auth is off', async () => {
    serve('admin')
    expect((await mountPage()).find('[data-testid="beer-styles-load"]').exists()).toBe(true)
    wrapper?.unmount()
    clearCurrentUser()

    serve(null)
    expect((await mountPage()).find('[data-testid="beer-styles-load"]').exists()).toBe(true)
  })

  it('gives a viewer the explanation without the button', async () => {
    serve('viewer')
    const page = await mountPage()

    expect(page.find('[data-testid="beer-styles-load"]').exists()).toBe(false)
    expect(page.get('[data-testid="list-empty"]').text()).toContain('worldbeercup.org')
    expect(page.get('[data-testid="beer-styles-load-viewer"]').text()).toContain(
      'A brewer or an administrator can load them'
    )
  })

  it('says in plain words that an offline server could not download the list', async () => {
    serve('brewer', OFFLINE_RUN)
    const page = await mountPage()

    const error = page.get('[data-testid="beer-styles-load-error"]')
    expect(error.text()).toBe(BEER_STYLE_OFFLINE_MESSAGE)
    expect(error.text()).not.toContain('HTTPSConnectionPool')
    // The panel carries the failure; the raw status line is not shown twice.
    expect(page.text()).not.toContain('Max retries exceeded')
    // And the button is still there to try again.
    expect(page.find('[data-testid="beer-styles-load"]').exists()).toBe(true)
  })
})

describe('BeerStylesLoadPanel', () => {
  const mountPanel = (props: Partial<{ canLoad: boolean; inProgress: boolean; run: BeerStyleRefreshRun | null }>) =>
    mount(BeerStylesLoadPanel, {
      props: { canLoad: true, inProgress: false, run: null, ...props },
      global: { stubs: STUBS },
    })

  it('shows the download as running and does not offer a second one', () => {
    const panel = mountPanel({ inProgress: true, run: OFFLINE_RUN })
    const button = panel.get('[data-testid="beer-styles-load"]')
    expect(button.text()).toContain('Loading styles…')
    expect(button.attributes('disabled')).toBeDefined()
    // The old failure is not shown while a new attempt runs.
    expect(panel.find('[data-testid="beer-styles-load-error"]').exists()).toBe(false)
  })

  it('emits load from the button', async () => {
    const panel = mountPanel({})
    await panel.get('[data-testid="beer-styles-load"]').trigger('click')
    expect(panel.emitted('load')).toHaveLength(1)
  })
})

describe('beerStyleLoadError', () => {
  it('is null unless the last run failed', () => {
    expect(beerStyleLoadError(null)).toBeNull()
    expect(beerStyleLoadError({ id: 1, status: 'success' })).toBeNull()
    expect(beerStyleLoadError({ id: 1, status: 'running' })).toBeNull()
  })

  it('reads connection errors and timeouts as an offline server', () => {
    expect(beerStyleLoadError(OFFLINE_RUN)).toBe(BEER_STYLE_OFFLINE_MESSAGE)
    expect(
      beerStyleLoadError({
        id: 1,
        status: 'failed',
        error_message: "HTTPSConnectionPool(host='www.worldbeercup.org', port=443): Read timed out. (read timeout=30)",
      })
    ).toBe(BEER_STYLE_OFFLINE_MESSAGE)
  })

  it('keeps any other failure in its own words', () => {
    expect(beerStyleLoadError({ id: 1, status: 'failed', error_message: 'BA page: 0 styles parsed' })).toBe(
      'Loading the styles failed: BA page: 0 styles parsed'
    )
    expect(beerStyleLoadError({ id: 1, status: 'failed', error_message: '' })).toBe(
      'Loading the styles failed. Try again.'
    )
  })
})
