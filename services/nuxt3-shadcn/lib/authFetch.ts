/**
 * The app's fetch wrapper, as a plain unit.
 *
 * `plugins/auth.client.ts` installs this over `window.fetch`, which is how the
 * whole app talks to its API: every call site that goes through `fetch` (i.e.
 * `useApi` and the domain composables built on it) gets the CSRF header on its
 * writes for free, and a 401 sends the user to /login.
 *
 * **How a request is authenticated (#614).** By the `hoppybrew_session`
 * cookie, which the backend sets on sign-in. It is `HttpOnly`: nothing in this
 * file, or anywhere else in the page, can read it, which is the point -- the
 * JWT used to sit in localStorage where any injected script could take it. The
 * browser attaches the cookie by itself to every same-origin request, so this
 * wrapper adds no credential at all. What it adds is `X-HoppyBrew-CSRF` on
 * every request that is not a read: the backend refuses a cookie-authenticated
 * write without it, because a form on another site can make the browser send
 * the cookie but cannot add a header.
 *
 * Being that single choke point is also why the diagnosis of a *thrown* request
 * belongs here (#433). An expired Cloudflare Access session makes every API
 * `fetch` throw, and a dozen composables call `fetch` directly -- `useApi`,
 * `useSupplierScraper`, `useInventoryLedger` and the rest. Working out what the throw means per page would mean getting it right
 * in a dozen places and then in every place added later; doing it once here
 * means a page that knows nothing about Cloudflare still shows a sentence
 * instead of "NetworkError when attempting to fetch resource.".
 *
 * It lives here rather than inside the plugin so a test can install the real
 * wrapper around a stubbed network boundary and then exercise a page's save
 * button end to end. That matters: GitHub #365 was four pages calling the API
 * with browser axios, which uses XMLHttpRequest and therefore never touched
 * this wrapper -> no token, 401, and not even a redirect. Nothing caught it
 * because no frontend test issued a real request. Keeping this importable is
 * what makes "the write carries the CSRF header" a testable claim.
 */

/**
 * The header a cookie-authenticated write must carry (#614). Mirrors
 * `CSRF_HEADER` in services/backend/auth.py.
 *
 * Not `X-Requested-With`: Cloudflare Access answers a request carrying
 * `X-Requested-With: XMLHttpRequest` with a readable 401 instead of its 302,
 * and a 401 from our origin means "signed out" here. Only the #433 probe
 * sends that header, on purpose (`composables/useApiNotice.ts`).
 */
export const CSRF_HEADER = 'X-HoppyBrew-CSRF'

/** Methods that only read; they need no CSRF header. */
const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS'])

/**
 * API paths whose 401 is an answer for the caller, not an expired session:
 * the login form's bad password, and the route guard asking "is anybody
 * signed in?" (`useCurrentUser().ensureSession`), which does its own redirect
 * and keeps the page the user was going to. And the Tasting Journal, which
 * goes on without a session: somebody is typing next to a glass, what they
 * type is kept on the phone, and the page says that signing in uploads it.
 */
const OWN_401_PATHS = ['/auth/token', '/auth/me', '/journal/']

export interface AuthFetchOptions {
  /** The `fetch` this wraps. */
  baseFetch: typeof fetch
  /** Configured API base URL; requests starting with it count as ours. */
  apiBase?: string
  /** Called when one of our requests comes back 401. */
  onUnauthorized: () => void
  /**
   * Why did one of our requests *throw*? (#433)
   *
   * A thrown request is not a failed request: behind Cloudflare Access an
   * expired session makes `fetch` throw a `TypeError`, because Access answers
   * with a 302 to another origin that sends no CORS headers and `fetch` may not
   * follow it. The app used to print the browser's own words for that --
   * "NetworkError when attempting to fetch resource." -- which named neither
   * the cause nor the cure.
   *
   * Injected rather than imported so this module stays a plain unit with no
   * Nuxt dependency (see the note above about why that matters), and so a test
   * can drive the real classifier against a stubbed network. Omit it and the
   * wrapper behaves exactly as it did before: the throw propagates untouched.
   *
   * Returns 'access-expired', 'unreachable' or 'transient'; see
   * `composables/useApiNotice.ts`.
   */
  classifyFailure?: (error: unknown) => Promise<ApiFailureVerdict>
  /** The sentence to reject with per verdict, so the wording lives in one place. */
  failureMessages?: Partial<Record<ApiFailureVerdict, string>>
  /**
   * Called whenever one of our requests gets an answer at all (#433).
   *
   * This is what takes the notice back down: the server is demonstrably there
   * and not behind an interstitial, so a banner saying otherwise is now a lie.
   * Without it a transient outage would leave "Can't reach HoppyBrew" on screen
   * until the user thought to reload -- the same class of fault as the one this
   * work fixes.
   */
  onApiReachable?: () => void
}

/** What `classifyFailure` can conclude. Mirrors `composables/useApiNotice.ts`. */
export type ApiFailureVerdict = 'access-expired' | 'unreachable' | 'transient'

/**
 * Does this URL address our backend? Only our own requests get the CSRF
 * header, so a third-party request stays a simple one with no preflight.
 */
export function isApiUrl(url: string, apiBase?: string): boolean {
  return (
    url.startsWith('/api') ||
    url.includes('/api/') ||
    url.endsWith('/api') ||
    (!!apiBase && url.startsWith(apiBase))
  )
}

/** The URL of any of the shapes `fetch` accepts. */
export function requestUrl(input: RequestInfo | URL): string {
  if (typeof input === 'string') return input
  if (input instanceof URL) return input.toString()
  return (input as Request).url
}

/**
 * A rejection the app wrote itself, so a page can tell it from a browser error.
 *
 * Pages print `e.message`, which is how "NetworkError when attempting to fetch
 * resource." reached the dashboard in the first place. Replacing the message
 * with a sentence fixes every one of those call sites at once -- `useApi`'s
 * error toasts included -- without touching them. The `verdict` is there so a
 * page that wants to say nothing (because the app-wide notice is already
 * saying it) can tell which case it is in.
 */
export class ApiFailureError extends Error {
  readonly verdict: ApiFailureVerdict
  /**
   * The browser's original error, kept for the console.
   *
   * `override` because `Error` already declares `cause` (ES2022): this is the
   * standard field for exactly this, so it is narrowed rather than shadowed by
   * a differently named one.
   */
  override readonly cause: unknown

  constructor(message: string, verdict: ApiFailureVerdict, cause: unknown) {
    super(message)
    this.name = 'ApiFailureError'
    this.verdict = verdict
    this.cause = cause
  }
}

/** The method of any of the shapes `fetch` accepts, upper-cased. */
export function requestMethod(input: RequestInfo | URL, init: RequestInit = {}): string {
  const method =
    init.method ?? (typeof input === 'object' && 'method' in input ? input.method : 'GET')
  return method.toUpperCase()
}

export function createAuthFetch(options: AuthFetchOptions): typeof fetch {
  const {
    baseFetch,
    apiBase,
    onUnauthorized,
    classifyFailure,
    failureMessages,
    onApiReachable,
  } = options

  return async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = requestUrl(input)
    const ours = isApiUrl(url, apiBase)

    if (ours && !SAFE_METHODS.has(requestMethod(input, init))) {
      // A `Request` carries its own headers; `init.headers`, when given,
      // replaces them, so start from whichever one fetch would have used.
      const headers = new Headers(
        init.headers ?? (input instanceof Request ? input.headers : undefined)
      )
      if (!headers.has(CSRF_HEADER)) headers.set(CSRF_HEADER, '1')
      init = { ...init, headers }
    }

    let response: Response
    try {
      response = await baseFetch(input, init)
    } catch (error) {
      // Only our own API, and only when a classifier was supplied. A third
      // party being unreachable says nothing about our session, and without a
      // classifier this is the behaviour that shipped before #433.
      // A request its caller gave up on says nothing about the server either.
      if (!ours || !classifyFailure || init.signal?.aborted) throw error

      const verdict = await classifyFailure(error)
      const message = failureMessages?.[verdict]
      // 'transient' means the probe reached the server, so this was one bad
      // request and the original error is the honest thing to report.
      if (verdict === 'transient' || !message) throw error
      throw new ApiFailureError(message, verdict, error)
    }

    if (ours) onApiReachable?.()

    // /auth/token returns 401 for bad credentials and /auth/me for "nobody
    // is signed in"; both are their caller's business (OWN_401_PATHS).
    //
    // Note what cannot reach this line: a Cloudflare Access 401. Access answers
    // our requests with a cross-origin 302, which `fetch` turns into a throw --
    // handled above. The only 401s here come from our own origin, which is what
    // makes it safe for this branch to mean "log out". Were that not true, an
    // expired Access session would end the session, send the user to /login,
    // and the successful login would be followed by the same failure.
    if (
      response.status === 401 &&
      ours &&
      !OWN_401_PATHS.some((path) => url.includes(path))
    ) {
      onUnauthorized()
    }
    return response
  }
}
