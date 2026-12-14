/**
 * What `plugins/auth.client.ts` actually wires into the fetch wrapper.
 *
 * This plugin is the whole of the app's auth and, since #433, the whole of its
 * API failure diagnosis -- and it had no test at all. That matters more than
 * the coverage number: every assertion below is about a wiring mistake that
 * would be invisible in `lib/authFetch.ts`'s own tests, because those construct
 * the wrapper themselves with the right arguments. A plugin that passes the
 * wrong ones would pass every one of them.
 *
 * In particular the probe must be given the **unwrapped** `fetch`. Hand it
 * `window.fetch` after installation and the probe goes back through the wrapper
 * it was called from: a failing probe is itself an API request that throws, so
 * it would be classified, which would probe again. One expired session would
 * become an unbounded recursion of requests at an origin that is already
 * refusing them.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import authPlugin from '@/plugins/auth.client'
import { LEGACY_TOKEN_KEY } from '@/composables/useAuth'
import { useCurrentUser } from '@/composables/useCurrentUser'
import {
  ACCESS_EXPIRED_MESSAGE,
  UNREACHABLE_MESSAGE,
  useApiNotice,
  __probeCount,
  __resetApiNotice,
} from '@/composables/useApiNotice'
import { specGlobals } from '../utils/specGlobals'

/** Access's 401 to a probe carrying X-Requested-With, as measured at the edge. */
const cloudflare401 = () =>
  new Response('<html>401 Unauthorized ... cloudflare</html>', {
    status: 401,
    headers: {
      'content-type': 'text/html',
      'www-authenticate': 'Cloudflare-Access resource_metadata="https://x/y"',
    },
  })

const LEGACY_TOKEN = 'a-token-from-before-614'

describe('plugins/auth.client.ts', () => {
  let originalFetch: typeof fetch
  let network: ReturnType<typeof vi.fn>
  let seen: Array<{
    url: string
    requestedWith: string | null
    csrf: string | null
    authorization: string | null
  }>

  /** Install the plugin over a stubbed network, as Nuxt would at boot. */
  const install = (
    respond: (url: string) => Response | never,
    apiBase = ''
  ) => {
    seen = []
    network = vi.fn(async (input: string | Request, init: RequestInit = {}) => {
      const url = typeof input === 'string' ? input : input.url
      const headers = new Headers(init.headers || {})
      seen.push({
        url,
        requestedWith: headers.get('X-Requested-With'),
        csrf: headers.get('X-HoppyBrew-CSRF'),
        authorization: headers.get('Authorization'),
      })
      return respond(url)
    })
    window.fetch = network as unknown as typeof fetch
    specGlobals.useRuntimeConfig = vi.fn(() => ({
      public: { API_BASE_URL: apiBase },
    }))
    ;(authPlugin as unknown as () => void)()
  }

  beforeEach(() => {
    __resetApiNotice()
    specGlobals.clearNuxtState?.()
    originalFetch = window.fetch
    localStorage.setItem(LEGACY_TOKEN_KEY, LEGACY_TOKEN)
    specGlobals.navigateTo = vi.fn()
    specGlobals.useRoute = vi.fn(() => ({ path: '/dashboard' }))
  })

  afterEach(() => {
    window.fetch = originalFetch
    localStorage.clear()
    vi.restoreAllMocks()
  })

  it('replaces window.fetch with a wrapper that marks writes for CSRF (#614)', async () => {
    install(() => new Response('[]', { status: 200 }))

    expect(window.fetch).not.toBe(network)
    const response = await window.fetch('/api/recipes')
    await window.fetch('/api/recipes', { method: 'POST', body: '{}' })

    expect(response.status).toBe(200)
    expect(network).toHaveBeenCalledTimes(2)
    // A read is left as it was; a write carries the header.
    expect(seen[0].csrf).toBeNull()
    expect(seen[1].csrf).toBe('1')
    // And no credential from JavaScript at all: the cookie is the browser's.
    expect(seen.map((s) => s.authorization)).toEqual([null, null])
  })

  it('removes a token left in localStorage from before #614', () => {
    install(() => new Response('[]', { status: 200 }))

    expect(localStorage.getItem(LEGACY_TOKEN_KEY)).toBeNull()
  })

  it('probes with the ORIGINAL fetch, so a failing probe cannot recurse', async () => {
    // The wiring mistake this exists to catch. If the plugin passed the
    // installed `window.fetch` to the classifier, a probe that throws would
    // itself be an API request that throws -- classified, and probed again.
    install((url) => {
      if (url.includes('/health')) throw new TypeError('Failed to fetch')
      throw new TypeError('Failed to fetch')
    })

    const failure = await window.fetch('/api/recipes').catch((e) => e)

    expect(failure.message).toBe(UNREACHABLE_MESSAGE)
    // Exactly two requests reached the network: the original and one probe.
    // A recursing probe would show many more, or hang.
    expect(seen).toHaveLength(2)
    expect(__probeCount()).toBe(1)
  })

  it('wires the Cloudflare diagnosis through to the notice', async () => {
    install((url) => {
      if (url.includes('/health')) return cloudflare401()
      throw new TypeError('NetworkError when attempting to fetch resource.')
    })

    const failure = await window.fetch('/api/recipes').catch((e) => e)

    expect(failure.message).toBe(ACCESS_EXPIRED_MESSAGE)
    expect(useApiNotice().state.value).toBe('access-expired')
    // The probe is the only request carrying the header; the real one is not.
    expect(seen.find((s) => s.url.includes('/health'))?.requestedWith).toBe(
      'XMLHttpRequest'
    )
    expect(seen.find((s) => s.url.includes('/recipes'))?.requestedWith).toBeNull()
    // And it is emphatically not a logout.
    expect(useCurrentUser().session.value).not.toBe('signed-out')
    expect(specGlobals.navigateTo).not.toHaveBeenCalled()
  })

  it('probes the configured API base, not a hardcoded path', async () => {
    // `useApiConfig` supports an absolute backend URL; the probe has to follow
    // it or it would ask a path that does not exist on this origin and read
    // the 404 as "the server is fine".
    install((url) => {
      if (url.includes('/health')) return cloudflare401()
      throw new TypeError('Failed to fetch')
    }, 'https://backend.example.com')

    await window.fetch('https://backend.example.com/recipes').catch(() => {})

    expect(seen.map((s) => s.url)).toContain(
      'https://backend.example.com/health'
    )
  })

  it('still logs out on the app\'s own 401', async () => {
    install(() => new Response('{"detail":"Invalid or expired token"}', {
      status: 401,
      headers: { 'content-type': 'application/json' },
    }))

    const { user, loaded, isAdmin } = useCurrentUser()
    user.value = {
      id: 1,
      username: 'admin',
      email: 'admin@example.com',
      full_name: 'admin',
      role: 'admin',
      is_active: true,
      is_verified: true,
      created_at: '2026-01-01T00:00:00Z',
    }
    loaded.value = true

    await window.fetch('/api/recipes')

    // The guard must now know nobody is signed in, or it would send /login
    // straight back to the page that failed.
    expect(useCurrentUser().session.value).toBe('signed-out')
    // And the cached account goes with the session: whoever signs in next on
    // this page must not inherit its name, role or preferences (#660).
    expect(user.value).toBeNull()
    expect(loaded.value).toBe(false)
    expect(isAdmin.value).toBe(false)
    expect(specGlobals.navigateTo).toHaveBeenCalledWith('/login')
    // No probe: a 401 is an answer.
    expect(__probeCount()).toBe(0)
    expect(useApiNotice().state.value).toBe('ok')
  })

  it('does not redirect when the 401 happens on /login itself', async () => {
    specGlobals.useRoute = vi.fn(() => ({ path: '/login' }))
    install(() => new Response('{}', { status: 401 }))

    await window.fetch('/api/users/1')

    // The session still ends, but routing to the page you are already on
    // would throw away whatever the login form was showing.
    expect(useCurrentUser().session.value).toBe('signed-out')
    expect(specGlobals.navigateTo).not.toHaveBeenCalled()
  })

  it('leaves the route guard\'s own /auth/me 401 to the guard', async () => {
    install(() => new Response('{}', { status: 401 }))

    await window.fetch('/api/auth/me')

    // The guard redirects itself, keeping ?redirect= to the page asked for.
    expect(specGlobals.navigateTo).not.toHaveBeenCalled()
  })

  it('takes the notice back down when the API answers again', async () => {
    let reachable = false
    install((url) => {
      if (reachable) return new Response('{}', { status: 200 })
      if (url.includes('/health')) return cloudflare401()
      throw new TypeError('Failed to fetch')
    })

    await window.fetch('/api/recipes').catch(() => {})
    expect(useApiNotice().state.value).toBe('access-expired')

    reachable = true
    await window.fetch('/api/recipes')
    expect(useApiNotice().state.value).toBe('ok')
  })
})
