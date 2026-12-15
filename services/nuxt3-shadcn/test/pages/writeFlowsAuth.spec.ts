/**
 * Regression tests for GitHub #365 / #323.
 *
 * Four write flows -- create recipe, create mash profile, create reference,
 * edit reference -- called the API with browser axios. axios uses
 * XMLHttpRequest, so it never passed through the `window.fetch` wrapper that
 * attaches the bearer token: every save 401'd, with no error shown and not even
 * the plugin's redirect to /login.
 *
 * Nothing caught that because no frontend test issued a real request. So these
 * tests deliberately go through the real path: the real `createAuthFetch` from
 * `lib/authFetch.ts` (the exact wrapper `plugins/auth.client.ts` installs) is
 * put in front of a stubbed network boundary, the real page component is
 * mounted, and its real Save button is clicked. Nothing about the page's own
 * request layer is mocked -- which is why these fail against the axios version
 * of the pages: the header assertions see no request on `fetch` at all.
 *
 * Since #614 the session is an HttpOnly cookie the browser attaches by itself,
 * so what the wrapper adds -- and what proves a save went through it -- is the
 * `X-HoppyBrew-CSRF` header, without which the backend refuses a
 * cookie-authenticated write.
 *
 * Each flow is checked twice:
 *   1. signed in  -> the save reaches the API carrying `X-HoppyBrew-CSRF`
 *   2. 401        -> the user is told, and the session-expired handler fires
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { CSRF_HEADER, createAuthFetch } from '@/lib/authFetch'
import { useToast } from '@/composables/useToast'
// The page imports below depend on the vi.mock calls that follow them; vitest
// hoists those above every import, so the order here is only cosmetic.
import NewRecipe from '@/pages/recipes/newRecipe.vue'
import NewReference from '@/pages/references/newReferences.vue'
import EditReference from '@/pages/references/[id].vue'
import NewMash from '@/pages/profiles/mash/newMash.vue'
import { specGlobals } from '../utils/specGlobals'

// The pages import useRouter/useRoute from vue-router explicitly, so they need
// a real module stub (the globals in setupTests.ts only cover auto-imports).
const routerPush = vi.fn()
const routerBack = vi.fn()
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: routerPush, back: routerBack, replace: vi.fn() }),
  useRoute: () => ({ path: '/', params: { id: '9' }, query: {} }),
}))

// newMash pulls in two heavy child components that fetch on their own; they are
// irrelevant to the save path under test.
vi.mock('~/components/mash/MashStepDesigner.vue', () => ({
  default: { name: 'MashStepDesigner', template: '<div />' },
}))
vi.mock('~/components/mash/MashTemplateSelector.vue', () => ({
  default: { name: 'MashTemplateSelector', template: '<div />' },
}))

interface Recorded {
  url: string
  method: string
  csrf: string | null
}

/**
 * Install the real auth wrapper over a canned response and record what reaches
 * the network. `apiBase` matches the live frontend ('/api', same-origin).
 */
function installAuthFetch(responses: Array<{ status: number; body?: unknown }>) {
  const recorded: Recorded[] = []
  let call = 0

  const baseFetch = vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const headers = new Headers(init.headers || {})
    recorded.push({
      url: typeof input === 'string' ? input : String(input),
      method: (init.method || 'GET').toUpperCase(),
      csrf: headers.get(CSRF_HEADER),
    })
    const r = responses[Math.min(call++, responses.length - 1)]
    return {
      ok: r.status >= 200 && r.status < 300,
      status: r.status,
      statusText: r.status === 401 ? 'Unauthorized' : 'OK',
      json: async () =>
        r.body ?? (r.status === 401 ? { detail: 'Not authenticated' } : {}),
    } as unknown as Response
  })

  const onUnauthorized = vi.fn()
  vi.stubGlobal(
    'fetch',
    createAuthFetch({
      baseFetch: baseFetch as unknown as typeof fetch,
      apiBase: '/api',
      onUnauthorized,
    })
  )

  return { recorded, onUnauthorized }
}

/** Click the first button whose label matches. */
async function clickButton(wrapper: VueWrapper, label: RegExp) {
  const button = wrapper
    .findAll('button')
    .find((b) => label.test(b.text().trim()))
  if (!button) {
    throw new Error(
      `no button matching ${label}; found: ${wrapper
        .findAll('button')
        .map((b) => JSON.stringify(b.text().trim()))
        .join(', ')}`
    )
  }
  await button.trigger('click')
  await flushPromises()
}

/** Whatever visible text the page ended up showing. */
const visibleText = (wrapper: VueWrapper) =>
  `${wrapper.text()} ${useToast()
    .toasts.value.map((t) => t.message)
    .join(' ')}`

const mountOptions = {
  global: {
    stubs: {
      // Nuxt auto-imported components; `Loading` takes a `title`, `Button`
      // must stay a real <button> so the save can be clicked.
      Loading: {
        props: ['title'],
        template: '<div class="loading">{{ title }}</div>',
      },
      Button: {
        props: ['disabled', 'variant', 'size'],
        template: '<button :disabled="disabled"><slot /></button>',
      },
      NuxtLink: { template: '<a><slot /></a>' },
    },
  },
}

describe('authenticated write flows (GitHub #365)', () => {
  beforeEach(() => {
    useToast().clear()
    routerPush.mockClear()
    routerBack.mockClear()
    // useApi destructures normalizePath from useApiConfig; the global setup
    // mock omits it. '/api' is the real same-origin base the frontend ships.
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '/api',
      normalizePath: (p: string) => {
        const withSlash = p.startsWith('/') ? p : `/${p}`
        return withSlash.replace(/^\/api(?=\/|$)/, '') || '/'
      },
    }))
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    useToast().clear()
    localStorage.clear()
  })

  describe('create recipe', () => {
    const fill = async (wrapper: VueWrapper) => {
      await wrapper.find('input#name').setValue('Test IPA')
      await wrapper.find('select#type').setValue('All Grain')
      await wrapper.find('input#batch_size').setValue('20')
      await wrapper.find('input#boil_time').setValue('60')
    }

    it('sends the POST through the app\'s fetch, CSRF header on', async () => {
      const { recorded } = installAuthFetch([{ status: 201, body: { id: 1 } }])
      const wrapper = mount(NewRecipe, mountOptions)

      await fill(wrapper)
      await clickButton(wrapper, /Save Recipe/)

      const post = recorded.find((r) => r.method === 'POST')
      expect(post, 'the save never reached fetch').toBeTruthy()
      expect(post!.url).toBe('/api/recipes')
      expect(post!.csrf).toBe('1')
    })

    it('shows an error and flags the expired session on 401', async () => {
      const { onUnauthorized } = installAuthFetch([{ status: 401 }])
      const wrapper = mount(NewRecipe, mountOptions)

      await fill(wrapper)
      await clickButton(wrapper, /Save Recipe/)

      expect(visibleText(wrapper)).toMatch(/Not authenticated|could not save/i)
      expect(onUnauthorized).toHaveBeenCalled()
    })

    it('keeps the loading state until the request settles', async () => {
      let release: (v: unknown) => void = () => {}
      const pending = new Promise((resolve) => (release = resolve))
      vi.stubGlobal(
        'fetch',
        vi.fn(async () => {
          await pending
          return {
            ok: true,
            status: 201,
            json: async () => ({ id: 1 }),
          } as unknown as Response
        })
      )

      const wrapper = mount(NewRecipe, mountOptions)
      await fill(wrapper)
      // Not awaited: inspect the component mid-request. `isLoading` used to be
      // cleared synchronously right after firing the POST (GitHub #323).
      const saving = clickButton(wrapper, /Save Recipe/)
      await flushPromises()
      expect(wrapper.find('.loading').exists()).toBe(true)

      release(null)
      await saving
      expect(wrapper.find('.loading').exists()).toBe(false)
    })
  })

  describe('create reference', () => {
    const fill = async (wrapper: VueWrapper) => {
      await wrapper.find('input#name').setValue('BJCP')
      await wrapper.find('input#url').setValue('https://example.com')
    }

    it('sends the POST through the app\'s fetch, CSRF header on', async () => {
      const { recorded } = installAuthFetch([{ status: 201, body: { id: 2 } }])
      const wrapper = mount(NewReference, mountOptions)

      await fill(wrapper)
      await clickButton(wrapper, /^Save$/)

      const post = recorded.find((r) => r.method === 'POST')
      expect(post, 'the save never reached fetch').toBeTruthy()
      expect(post!.url).toBe('/api/references')
      expect(post!.csrf).toBe('1')
    })

    it('shows an error and flags the expired session on 401', async () => {
      const { onUnauthorized } = installAuthFetch([{ status: 401 }])
      const wrapper = mount(NewReference, mountOptions)

      await fill(wrapper)
      await clickButton(wrapper, /^Save$/)

      expect(visibleText(wrapper)).toMatch(/Not authenticated/i)
      expect(onUnauthorized).toHaveBeenCalled()
    })
  })

  describe('edit reference', () => {
    const existing = {
      id: 9,
      name: 'BJCP',
      url: 'https://example.com',
      description: '',
      category: '',
    }

    it('sends the GET and the PUT through the app\'s fetch', async () => {
      const { recorded } = installAuthFetch([
        { status: 200, body: existing },
        { status: 200, body: existing },
      ])
      const wrapper = mount(EditReference, mountOptions)
      await flushPromises()

      await clickButton(wrapper, /^Save$/)

      const get = recorded.find((r) => r.method === 'GET')
      const put = recorded.find((r) => r.method === 'PUT')
      expect(get, 'the load never reached fetch').toBeTruthy()
      // A read needs no CSRF header; the write does.
      expect(get!.csrf).toBeNull()
      expect(put, 'the save never reached fetch').toBeTruthy()
      expect(put!.url).toBe('/api/references/9')
      expect(put!.csrf).toBe('1')
    })

    it('shows an error and flags the expired session when the PUT 401s', async () => {
      const { onUnauthorized } = installAuthFetch([
        { status: 200, body: existing },
        { status: 401 },
      ])
      const wrapper = mount(EditReference, mountOptions)
      await flushPromises()
      onUnauthorized.mockClear()

      await clickButton(wrapper, /^Save|Saving/)

      expect(visibleText(wrapper)).toMatch(/Not authenticated/i)
      expect(onUnauthorized).toHaveBeenCalled()
    })

    it('says so when the reference cannot be loaded', async () => {
      installAuthFetch([{ status: 500 }])
      const wrapper = mount(EditReference, mountOptions)
      await flushPromises()

      expect(visibleText(wrapper)).toMatch(/could not load this reference/i)
    })
  })

  describe('create mash profile', () => {
    it('sends the POST through the app\'s fetch, CSRF header on', async () => {
      const { recorded } = installAuthFetch([{ status: 201, body: { id: 3 } }])
      const wrapper = mount(NewMash, mountOptions)

      await wrapper.find('input#name').setValue('Single Infusion')
      await clickButton(wrapper, /Save Profile/)

      const post = recorded.find((r) => r.method === 'POST')
      expect(post, 'the save never reached fetch').toBeTruthy()
      expect(post!.url).toBe('/api/mash')
      expect(post!.csrf).toBe('1')
    })

    it('shows an error and flags the expired session on 401', async () => {
      const { onUnauthorized } = installAuthFetch([{ status: 401 }])
      const wrapper = mount(NewMash, mountOptions)

      await wrapper.find('input#name').setValue('Single Infusion')
      await clickButton(wrapper, /Save Profile|Saving/)

      expect(visibleText(wrapper)).toMatch(/Not authenticated/i)
      expect(onUnauthorized).toHaveBeenCalled()
    })

    it('does not post an unnamed profile, and says why', async () => {
      const { recorded } = installAuthFetch([{ status: 201, body: { id: 3 } }])
      const wrapper = mount(NewMash, mountOptions)

      await clickButton(wrapper, /Save Profile/)

      expect(recorded.filter((r) => r.method === 'POST')).toHaveLength(0)
      expect(wrapper.text()).toMatch(/provide a name/i)
    })
  })
})

describe('createAuthFetch', () => {
  afterEach(() => vi.unstubAllGlobals())

  const run = async (
    url: string,
    opts: { method?: string; status?: number; apiBase?: string } = {}
  ) => {
    const seen: Headers[] = []
    const baseFetch = vi.fn(async (_i: any, init: RequestInit = {}) => {
      seen.push(new Headers(init.headers || {}))
      return { status: opts.status ?? 200 } as unknown as Response
    })
    const onUnauthorized = vi.fn()
    const f = createAuthFetch({
      baseFetch: baseFetch as unknown as typeof fetch,
      apiBase: opts.apiBase ?? '/api',
      onUnauthorized,
    })
    await f(url, { method: opts.method ?? 'POST' })
    return {
      csrf: seen[0].get(CSRF_HEADER),
      authorization: seen[0].get('Authorization'),
      onUnauthorized,
    }
  }

  it('marks writes to our API for the CSRF check', async () => {
    expect((await run('/api/recipes')).csrf).toBe('1')
  })

  it('never sends a credential from JavaScript (#614)', async () => {
    expect((await run('/api/recipes')).authorization).toBeNull()
  })

  it('leaves third-party requests alone', async () => {
    expect((await run('https://example.com/data')).csrf).toBeNull()
  })

  it('reports a 401 on our API', async () => {
    const { onUnauthorized } = await run('/api/recipes', { status: 401 })
    expect(onUnauthorized).toHaveBeenCalled()
  })

  it('ignores a 401 from the login endpoint', async () => {
    // Bad credentials are the login form's business, not an expired session.
    const { onUnauthorized } = await run('/api/auth/token', { status: 401 })
    expect(onUnauthorized).not.toHaveBeenCalled()
  })

  it('ignores a 401 from a third party', async () => {
    const { onUnauthorized } = await run('https://example.com/data', {
      status: 401,
    })
    expect(onUnauthorized).not.toHaveBeenCalled()
  })
})
