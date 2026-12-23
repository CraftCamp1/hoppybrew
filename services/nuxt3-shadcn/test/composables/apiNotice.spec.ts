/**
 * Telling three failures apart, in one place (GitHub #433).
 *
 * The fault these tests pin: behind Cloudflare Access the session lasts 168
 * hours, and when it lapses the service worker still serves the precached
 * shell, so the page loads and Cloudflare is never consulted. Every
 * `fetch('/api/...')` then gets Access's 302 to another origin that sends no
 * CORS headers -- which `fetch` may not follow, so it throws a `TypeError`.
 * `pages/dashboard.vue` printed `e.message`: "NetworkError when attempting to
 * fetch resource." in Firefox, "Failed to fetch" in Chromium.
 *
 * These drive the **real** `createAuthFetch` and the **real**
 * `classifyApiFailure` against a stubbed network boundary, in the exact
 * configuration `plugins/auth.client.ts` installs. Nothing about the detection
 * is mocked; the only stub is the network, and it is stubbed to answer the way
 * the public edge was measured answering on 2026-10-24:
 *
 *   plain / Accept: json / Sec-Fetch-Mode: cors   -> 302 to
 *                                        example.cloudflareaccess.com, no CORS
 *   X-Requested-With: XMLHttpRequest             -> 401, text/html,
 *                        www-authenticate: Cloudflare-Access resource_metadata=...
 *   fetch(..., {redirect: 'manual'})              -> type 'opaqueredirect',
 *                                                   status 0
 *
 * The third case is the one that must NOT change: the app's own 401 still
 * clears the token and goes to /login. A Cloudflare 401 read as our logout
 * would mean the user logs into HoppyBrew successfully and the next request
 * fails identically -- the trap this work had to avoid.
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { createAuthFetch, ApiFailureError } from '@/lib/authFetch'
import {
  ACCESS_EXPIRED_MESSAGE,
  UNREACHABLE_MESSAGE,
  classifyApiFailure,
  isAccessChallenge,
  useApiNotice,
  __resetApiNotice,
  __probeCount,
} from '@/composables/useApiNotice'

const API_BASE = '/api'

/** What the browser throws when it will not follow Access's redirect. */
const browserFetchError = () =>
  new TypeError('NetworkError when attempting to fetch resource.')

/** Access's answer to a request carrying X-Requested-With, as measured. */
const cloudflare401 = () =>
  new Response('<html>401 Unauthorized ... cloudflare</html>', {
    status: 401,
    headers: {
      'content-type': 'text/html; charset=UTF-8',
      'www-authenticate':
        'Cloudflare-Access resource_metadata="https://hoppybrew.example.com/.well-known/cloudflare-access-protected-resource/api/health"',
    },
  })

/**
 * Access's answer to a probe sent with `redirect: 'manual'`.
 *
 * `Response` cannot be constructed with `type: 'opaqueredirect'`, so the shape
 * is faked the only way it can be: status 0 and the type overridden. Both are
 * what the real thing presents to JavaScript -- a response with nothing
 * readable in it.
 */
const opaqueRedirect = () => {
  const response = new Response(null, { status: 200 })
  Object.defineProperty(response, 'type', { value: 'opaqueredirect' })
  Object.defineProperty(response, 'status', { value: 0 })
  return response
}

/** A 401 from our own API: JSON, and no Cloudflare header anywhere. */
const appOwn401 = () =>
  new Response(JSON.stringify({ detail: 'Invalid or expired token' }), {
    status: 401,
    headers: { 'content-type': 'application/json' },
  })

interface Harness {
  authFetch: typeof fetch
  /** Every request the stubbed network saw, in order. */
  seen: Array<{ url: string; requestedWith: string | null; redirect?: string }>
  onUnauthorized: ReturnType<typeof vi.fn>
}

/**
 * Install the real wrapper over a network stub, wired exactly as the plugin
 * wires it -- including the detail that the probe uses the *unwrapped* fetch.
 *
 * `respond` decides what the network does per request. Returning a `Response`
 * answers; throwing simulates a browser that refuses the request.
 */
function harness(
  respond: (url: string, init: RequestInit) => Response | never
): Harness {
  const seen: Harness['seen'] = []
  const onUnauthorized = vi.fn()

  const baseFetch = vi.fn(async (input: string | Request, init: RequestInit = {}) => {
    const url = typeof input === 'string' ? input : input.url
    const headers = new Headers(init.headers || {})
    seen.push({
      url,
      requestedWith: headers.get('X-Requested-With'),
      redirect: init.redirect,
    })
    return respond(url, init)
  }) as unknown as typeof fetch

  const authFetch = createAuthFetch({
    baseFetch,
    apiBase: API_BASE,
    onUnauthorized,
    classifyFailure: () =>
      classifyApiFailure({ baseFetch, apiBase: API_BASE }),
    failureMessages: {
      'access-expired': ACCESS_EXPIRED_MESSAGE,
      unreachable: UNREACHABLE_MESSAGE,
    },
    onApiReachable: () => useApiNotice().clear(),
  })

  return { authFetch, seen, onUnauthorized }
}

const isProbe = (entry: { url: string }) => entry.url === '/api/health'
const probes = (seen: Harness['seen']) => seen.filter(isProbe)

beforeEach(() => {
  __resetApiNotice()
})

// --- the shape recogniser, on its own ------------------------------------

describe('isAccessChallenge', () => {
  it('recognises the opaqueredirect a manual-redirect probe gets', () => {
    expect(isAccessChallenge(opaqueRedirect())).toBe(true)
  })

  it('recognises the 401 that carries www-authenticate: Cloudflare-Access', () => {
    expect(isAccessChallenge(cloudflare401())).toBe(true)
  })

  it('does NOT mistake our own 401 for Cloudflare', () => {
    // The negative the whole design rests on. Our 401 is a logout; Cloudflare's
    // is a sign-in. Reading one as the other is the bug that would survive
    // every happy-path test.
    expect(isAccessChallenge(appOwn401())).toBe(false)
  })

  it('does NOT accept a 401 whose www-authenticate is some other scheme', () => {
    const basic = new Response('nope', {
      status: 401,
      headers: { 'www-authenticate': 'Basic realm="proxy"' },
    })
    expect(isAccessChallenge(basic)).toBe(false)
  })

  it('leaves an ordinary 200 alone', () => {
    expect(isAccessChallenge(new Response('{}', { status: 200 }))).toBe(false)
  })
})

// --- Access expired -------------------------------------------------------

describe('an expired Cloudflare Access sign-in', () => {
  it('is diagnosed from the 401 shape, and says so instead of "NetworkError"', async () => {
    const { authFetch, seen, onUnauthorized } = harness((url, init) => {
      if (url === '/api/health') {
        // The probe carries X-Requested-With, so the edge answers 401.
        const requestedWith = new Headers(init.headers || {}).get(
          'X-Requested-With'
        )
        expect(requestedWith).toBe('XMLHttpRequest')
        return cloudflare401()
      }
      throw browserFetchError()
    })

    const failure = await authFetch('/api/recipes').catch((e) => e)

    expect(failure).toBeInstanceOf(ApiFailureError)
    expect(failure.message).toBe(ACCESS_EXPIRED_MESSAGE)
    expect(failure.message).not.toMatch(/NetworkError|Failed to fetch/)
    // Names the kind of sign-in, never one install's domain.
    expect(ACCESS_EXPIRED_MESSAGE).toBe('Your Cloudflare Access sign-in has expired')
    expect(failure.verdict).toBe('access-expired')
    // The browser's error is kept for the console, not for the user.
    expect(failure.cause).toBeInstanceOf(TypeError)

    expect(useApiNotice().state.value).toBe('access-expired')
    expect(useApiNotice().message.value).toBe(ACCESS_EXPIRED_MESSAGE)
    // Emphatically not a logout.
    expect(onUnauthorized).not.toHaveBeenCalled()
    expect(probes(seen)).toHaveLength(1)
  })

  it('is diagnosed from the opaqueredirect shape as well', async () => {
    // The other measured shape. Either one alone would be enough; relying on
    // both means a browser or edge change in one of them is not an outage.
    const { authFetch, onUnauthorized } = harness((url) => {
      if (url === '/api/health') return opaqueRedirect()
      throw browserFetchError()
    })

    const failure = await authFetch('/api/batches').catch((e) => e)

    expect(failure.message).toBe(ACCESS_EXPIRED_MESSAGE)
    expect(useApiNotice().state.value).toBe('access-expired')
    expect(onUnauthorized).not.toHaveBeenCalled()
  })

  it('sends the probe with redirect: manual and no-store', async () => {
    let probeInit: RequestInit | null = null
    const { authFetch } = harness((url, init) => {
      if (url === '/api/health') {
        probeInit = init
        return cloudflare401()
      }
      throw browserFetchError()
    })

    await authFetch('/api/recipes').catch(() => {})

    // `manual` is what turns the 302 into something inspectable rather than a
    // second throw; `no-store` stops a 200 cached before the session lapsed
    // from answering the wrong question.
    expect(probeInit!.redirect).toBe('manual')
    expect(probeInit!.cache).toBe('no-store')
  })

  it('offers a sign-in that returns to the page the user was on', () => {
    const { reauthUrl } = useApiNotice()
    // /api/reauth and no other spelling: the service worker's denylist is
    // /^\/api\//, so this is the one path where a navigation really leaves the
    // browser and Access can show its PIN page.
    expect(reauthUrl('/dashboard')).toBe('/api/reauth?next=%2Fdashboard')
    expect(reauthUrl('/batches/12?tab=notes')).toBe(
      '/api/reauth?next=%2Fbatches%2F12%3Ftab%3Dnotes'
    )
    expect(reauthUrl('')).toBe('/api/reauth?next=%2F')
  })

  it('never asks to come back to the Access callback or an API path', () => {
    const { reauthUrl } = useApiNotice()
    expect(reauthUrl('/cdn-cgi/access/authorized?nonce=abc')).toBe(
      '/api/reauth?next=%2F'
    )
    expect(reauthUrl('/api/reauth?next=/x')).toBe('/api/reauth?next=%2F')
  })
})

// --- unreachable ----------------------------------------------------------

describe('a server or network that is not there', () => {
  it('says so plainly, and does not offer a sign-in', async () => {
    // Both the request and the probe throw: nothing is intercepting, there is
    // simply nothing to talk to.
    const { authFetch, seen, onUnauthorized } = harness(() => {
      throw browserFetchError()
    })

    const failure = await authFetch('/api/recipes').catch((e) => e)

    expect(failure).toBeInstanceOf(ApiFailureError)
    expect(failure.message).toBe(UNREACHABLE_MESSAGE)
    expect(failure.message).not.toMatch(/NetworkError|Failed to fetch/)
    expect(failure.verdict).toBe('unreachable')
    expect(useApiNotice().state.value).toBe('unreachable')
    expect(onUnauthorized).not.toHaveBeenCalled()
    expect(probes(seen)).toHaveLength(1)
  })
})

// --- our own 401: unchanged ----------------------------------------------

describe("the app's own session expiring", () => {
  it('still clears the token and goes to /login, with no probe at all', async () => {
    const { authFetch, seen, onUnauthorized } = harness(() => appOwn401())

    const response = await authFetch('/api/recipes')

    expect(response.status).toBe(401)
    expect(onUnauthorized).toHaveBeenCalledTimes(1)
    // No probe: a 401 is an answer. Probing would be a request for nothing on
    // a path that already knows what to do.
    expect(probes(seen)).toHaveLength(0)
    expect(useApiNotice().state.value).toBe('ok')
  })

  it('leaves /auth/token alone, as before', async () => {
    const { authFetch, onUnauthorized } = harness(() => appOwn401())

    await authFetch('/api/auth/token', { method: 'POST' })

    // Bad credentials on the login form are the form's business.
    expect(onUnauthorized).not.toHaveBeenCalled()
  })
})

// --- the ordinary case ----------------------------------------------------

describe('a request that works', () => {
  it('is untouched: no probe, no notice, no header added to a read', async () => {
    const seenHeaders: Array<string[]> = []
    const baseFetch = vi.fn(async (input: unknown, init: RequestInit = {}) => {
      seenHeaders.push([...new Headers(init.headers || {}).keys()])
      return new Response(JSON.stringify([{ id: 1 }]), { status: 200 })
    }) as unknown as typeof fetch

    const authFetch = createAuthFetch({
      baseFetch,
      apiBase: API_BASE,
      onUnauthorized: vi.fn(),
      classifyFailure: () =>
        classifyApiFailure({ baseFetch, apiBase: API_BASE }),
      failureMessages: {
        'access-expired': ACCESS_EXPIRED_MESSAGE,
        unreachable: UNREACHABLE_MESSAGE,
      },
    })

    const response = await authFetch('/api/recipes')

    expect(response.status).toBe(200)
    expect(await response.json()).toEqual([{ id: 1 }])
    // The session is the browser's cookie (#614); a read needs nothing more.
    expect(seenHeaders).toEqual([[]])
    // One request, which is the whole assertion: the detection costs nothing
    // on the path every user takes every time.
    expect(baseFetch).toHaveBeenCalledTimes(1)
    expect(__probeCount()).toBe(0)
    expect(useApiNotice().state.value).toBe('ok')
  })

  it('does not send X-Requested-With on ordinary API requests', async () => {
    // Deliberate: sending it everywhere would change every request on the LAN,
    // where there is no Access to recognise, and would make each one non-simple
    // so a cross-origin API_BASE_URL would start needing a CORS preflight.
    const { authFetch, seen } = harness(
      () => new Response('{}', { status: 200 })
    )

    await authFetch('/api/recipes')

    expect(seen).toHaveLength(1)
    expect(seen[0].requestedWith).toBeNull()
  })

  it('takes the notice back down once the API answers again', async () => {
    let reachable = false
    const { authFetch } = harness((url) => {
      if (reachable) return new Response('{}', { status: 200 })
      if (url === '/api/health') return cloudflare401()
      throw browserFetchError()
    })

    await authFetch('/api/recipes').catch(() => {})
    expect(useApiNotice().state.value).toBe('access-expired')

    // After signing in again, the next successful call clears it, so the banner
    // does not outlive the problem.
    reachable = true
    await authFetch('/api/recipes')
    expect(useApiNotice().state.value).toBe('ok')
  })

  it('leaves a throw from somebody else to the caller', async () => {
    // Only our API is diagnosed. A third party being down says nothing about
    // our session, so the original error travels on untouched.
    const { authFetch, seen } = harness((url) => {
      if (url.startsWith('https://example.com')) throw browserFetchError()
      return new Response('{}', { status: 200 })
    })

    const failure = await authFetch('https://example.com/thing').catch((e) => e)

    expect(failure).toBeInstanceOf(TypeError)
    expect(failure).not.toBeInstanceOf(ApiFailureError)
    expect(probes(seen)).toHaveLength(0)
    expect(useApiNotice().state.value).toBe('ok')
  })
})

// --- a probe that finds the server fine ----------------------------------

describe('one request that fails while the server is fine', () => {
  it('raises no notice and reports the original error', async () => {
    // Not a case the task enumerated, but the one the probe exists to rule out:
    // if the server answers, neither "sign in again" nor "can't reach
    // HoppyBrew" is true, and inventing either would be a new wrong message in
    // place of the old one.
    const { authFetch, onUnauthorized } = harness((url) => {
      if (url === '/api/health') return new Response('{"status":"ok"}')
      throw browserFetchError()
    })

    const failure = await authFetch('/api/recipes').catch((e) => e)

    expect(failure).toBeInstanceOf(TypeError)
    expect(failure).not.toBeInstanceOf(ApiFailureError)
    expect(useApiNotice().state.value).toBe('ok')
    expect(onUnauthorized).not.toHaveBeenCalled()
  })
})

// --- concurrency ---------------------------------------------------------

describe('ten calls failing at once', () => {
  it('probes once and raises one notice', async () => {
    // This is what a dashboard load looks like: recipes, batches, the inventory
    // dashboard, the shopping list and the recent purchases all go out
    // together, and behind an expired session they all throw together. Ten
    // probes would be a thundering herd aimed at a server that may be down,
    // and ten notices would be unreadable.
    const { authFetch, seen } = harness((url) => {
      if (url === '/api/health') return cloudflare401()
      throw browserFetchError()
    })

    const endpoints = [
      '/api/recipes',
      '/api/batches',
      '/api/inventory/dashboard',
      '/api/inventory/wanted',
      '/api/inventory/transactions',
      '/api/devices',
      '/api/settings',
      '/api/fermentation/profiles',
      '/api/suppliers',
      '/api/beer-styles',
    ]

    const results = await Promise.all(
      endpoints.map((e) => authFetch(e).catch((err) => err))
    )

    expect(results).toHaveLength(10)
    for (const result of results) {
      expect(result).toBeInstanceOf(ApiFailureError)
      expect(result.message).toBe(ACCESS_EXPIRED_MESSAGE)
    }
    expect(probes(seen)).toHaveLength(1)
    expect(__probeCount()).toBe(1)
    // One piece of shared state -> one banner, since ApiNotice.vue is mounted
    // once in app.vue.
    expect(useApiNotice().state.value).toBe('access-expired')
  })

  it('does not probe again for a failure that arrives after the verdict', async () => {
    const { authFetch, seen } = harness((url) => {
      if (url === '/api/health') return cloudflare401()
      throw browserFetchError()
    })

    await authFetch('/api/recipes').catch(() => {})
    expect(probes(seen)).toHaveLength(1)

    // A later page load, still behind the same expired session. The answer
    // cannot have changed while the notice is up.
    await authFetch('/api/batches').catch(() => {})
    await authFetch('/api/devices').catch(() => {})
    expect(probes(seen)).toHaveLength(1)
  })
})

describe('a probe that never gets an answer', () => {
  it('has a time limit, so the requests that wait for it do not hang', async () => {
    __resetApiNotice()
    const seen: (AbortSignal | null | undefined)[] = []
    await classifyApiFailure({
      apiBase: API_BASE,
      baseFetch: (async (_url: unknown, init?: RequestInit) => {
        seen.push(init?.signal)
        throw new DOMException('Timed out', 'TimeoutError')
      }) as unknown as typeof fetch,
    })
    expect(seen[0]).toBeInstanceOf(AbortSignal)
    expect(useApiNotice().state.value).toBe('unreachable')
  })
})
