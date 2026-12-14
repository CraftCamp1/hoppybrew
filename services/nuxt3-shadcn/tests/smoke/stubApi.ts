/**
 * Browser-side session and network stubs for the route smoke sweep (#364).
 *
 * The sweep exists to prove that every page of a *built* app still mounts, so
 * it must not depend on a running backend or on real data: a smoke run has to
 * be cheap enough to sit in PR CI next to the unit tests. Two things make that
 * possible:
 *
 *   - "logged in" is an `/auth/me` answer. `middleware/auth.global.ts` asks
 *     that endpoint whether anybody is signed in (the real session is an
 *     HttpOnly cookie no script can see, #614), so a context passed to
 *     `seedSession` gets a stub account there and any other gets a 401.
 *     Nothing signs anything; no request is verified.
 *   - every request that would leave the app (its own `/api/**`, an absolute
 *     backend URL, any third-party host such as the exchange-rate service) is
 *     answered in the browser with a benign empty payload.
 *
 * `[]` is the default payload because it is the shape that breaks the fewest
 * call sites: array methods work on it, and property access returns undefined
 * so the usual `data.items || []` fallbacks hold. Endpoints that are known to
 * return an envelope get an explicit entry in EMPTY_ENVELOPES.
 *
 * What this does NOT do is assert anything about rendered data -- with empty
 * responses there is none. It only answers "does this route render at all".
 */
import type { BrowserContext, Page, Route } from '@playwright/test'

/**
 * What `/auth/me` answers in a seeded context: the catch-all's `[]`, exactly
 * what it answered before #614. A 200 is all the route guard needs. `[]` has
 * no role, so every sweep has always rendered the pages read-only (as an
 * unknown role); a real account here would show write controls that the
 * tap-target and overflow sweeps have never measured, which is a change of
 * its own and not part of moving the session into a cookie.
 */
const SEEDED_ME: unknown = []

/** Contexts that `seedSession` signed in. Checked when `/auth/me` is asked. */
const signedIn = new WeakSet<BrowserContext>()

/**
 * Endpoints whose consumers index into a wrapper object, where a bare array
 * would crash the page for a reason that has nothing to do with the page.
 */
const EMPTY_ENVELOPES: Array<[RegExp, unknown]> = [
  [/\/health$/, { status: 'ok' }],
  [/\/supplier-products\/grouped/, { products: [] }],
]

const emptyPayloadFor = (url: string): unknown => {
  for (const [pattern, payload] of EMPTY_ENVELOPES) {
    if (pattern.test(url)) return payload
  }
  return []
}

const fulfillJson = (route: Route, payload: unknown) =>
  route.fulfill({
    status: 200,
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(payload),
  })

const fulfillEmpty = (route: Route) =>
  fulfillJson(route, emptyPayloadFor(route.request().url()))

/**
 * Hosts that serve icon data. Nothing in a built app may talk to one (#374).
 *
 * This used to be a stub rather than an assertion. `nuxt-icon@0.6` fetched
 * every collection from the public Iconify API at runtime, from a top-level
 * `await` inside each `<Icon>`, so an unanswerable request did not merely drop
 * an icon -- it held the layout's Suspense boundary open and rendered the whole
 * app as an empty comment node. The sweep could only run by answering those
 * requests with fake glyph bodies, which meant the sweep was quietly asserting
 * that the app works *when the CDN is reachable* -- the opposite of what
 * anyone wanted from it.
 *
 * Icons are bundled into the client chunk now (`nuxt.config.ts` -> `icon
 * .clientBundle`), so there is nothing left to fetch. The stub is gone and
 * `iconCdnRequestsFrom` replaces it: every route in the sweep now proves that
 * no request to any of these hosts is even attempted.
 */
export const ICON_CDN_HOSTS = /(^|\.)(iconify\.design|simplesvg\.com|unisvg\.com)$/

/**
 * Record every icon-CDN request a page attempts. Returns the live array.
 *
 * An observer, not a route handler: a `context.route` interception would have
 * to answer the request, and answering is what hid #374 for as long as it did.
 */
export const iconCdnRequestsFrom = (page: Page): string[] => {
  const attempts: string[] = []
  page.on('request', (request) => {
    try {
      if (ICON_CDN_HOSTS.test(new URL(request.url()).host)) {
        attempts.push(request.url())
      }
    } catch {
      // A non-absolute URL cannot be a CDN request; ignore it.
    }
  })
  return attempts
}

/**
 * Sign a context in, so the route guard lets the very first navigation
 * through instead of bouncing it to /login. Order-independent with
 * `stubNetwork`: the `/auth/me` stub checks this at request time.
 */
export const seedSession = async (context: BrowserContext): Promise<void> => {
  signedIn.add(context)
}

/**
 * Answer every outbound request with an empty payload. The app's own documents
 * and build assets are deliberately left unrouted so they are served by the
 * server under test at full speed.
 */
export const stubNetwork = async (
  context: BrowserContext,
  baseURL: string
): Promise<void> => {
  const appHost = new URL(baseURL).host

  // Playwright tries route handlers in reverse registration order, so the
  // broad catch-all goes FIRST and the specific overrides after it.

  // Anything aimed at another host: an absolute backend URL if the build was
  // configured that way, plus third parties such as the exchange-rate service.
  await context.route((url) => url.host !== appHost, fulfillEmpty)
  // Same-origin API calls (production shape: NUXT_PUBLIC_API_BASE_URL=/api).
  await context.route('**/api/**', fulfillEmpty)
  // Who is signed in (#614): the account for a seeded context, else a 401.
  await context.route('**/api/auth/me', (route) =>
    signedIn.has(context)
      ? fulfillJson(route, SEEDED_ME)
      : route.fulfill({
        status: 401,
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ detail: 'Not authenticated' }),
      })
  )
  // No icon-CDN handler on purpose (#374): such a request is a bug now, and
  // the catch-all above answers it with `[]` so it fails visibly rather than
  // hanging. `iconCdnRequestsFrom` is what asserts none is made.
}

/** Convenience wrapper for a single page's context. */
export const installSmokeStubs = async (
  page: Page,
  baseURL: string
): Promise<void> => {
  await seedSession(page.context())
  await stubNetwork(page.context(), baseURL)
}
