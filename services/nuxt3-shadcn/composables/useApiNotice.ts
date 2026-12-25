/**
 * Why an API call failed, told apart and said once (#433).
 *
 * Behind Cloudflare Access the app has a failure mode that looks like nothing
 * at all. The Access session lasts 168 hours; when it lapses, the service
 * worker still answers every navigation from the precached shell, so the page
 * loads normally and Cloudflare is never consulted. Then every
 * `fetch('/api/...')` gets Access's 302 to `<team>.cloudflareaccess.com`, and
 * because that is a cross-origin redirect with no CORS headers, `fetch` is not
 * allowed to follow it: it throws a `TypeError`. The app printed
 * `e.message` -- "NetworkError when attempting to fetch resource." in Firefox,
 * "Failed to fetch" in Chromium -- which tells the person using the app
 * nothing about the one thing they need to do.
 *
 * So `lib/authFetch.ts` hands a thrown request to `classifyApiFailure` here,
 * and this module answers one of three things:
 *
 *   'access-expired'  the Cloudflare sign-in has lapsed; offer a way back in
 *   'unreachable'     the server or the network is down; say that plainly
 *   'transient'       the probe worked, so it was one bad request; say nothing
 *
 * It is one probe and one answer no matter how many calls fail. A dashboard
 * load fires a dozen requests at once and they all fail together, so the
 * in-flight probe is shared (`probeInFlight`) and, once the verdict is in, a
 * later failure short-circuits on `state` without probing at all. The state
 * lives at module scope -- shared by every caller, like `useToast`'s queue --
 * and `components/ApiNotice.vue` is mounted once in `app.vue`, so there is
 * exactly one notice on screen.
 *
 * What this module deliberately does NOT do is touch the app's own 401 path.
 * An expired *app* session still clears the token and goes to /login, exactly
 * as before. That separation is the point: a Cloudflare 401 must never be read
 * as our logout, or the user would log into HoppyBrew successfully and watch
 * the next request fail the same way.
 */

// Imported rather than left to Nuxt's auto-import, because the state below is
// created at *module* scope: anything that imports this file gets `ref()` called
// during its own import, before a test harness has had a chance to install the
// auto-import globals. (`test/setupTests.ts` imports this file at the top and
// defines those globals further down, which turned every spec in the suite into
// an import error until these two lines existed.)
import { computed, ref } from 'vue'
import { safeReturnPath } from './returnPath'
import { tx } from '@/lib/translate'

export type ApiFailure = 'access-expired' | 'unreachable' | 'transient'

export type ApiNoticeState = 'ok' | 'access-expired' | 'unreachable'

/** What the user reads. Plain English, and never the browser's own wording. */
// Detection is by Cloudflare Access's own header (below), so the message can
// name it without naming any one install's domain.
export const ACCESS_EXPIRED_MESSAGE = tx('Your Cloudflare Access sign-in has expired')
export const UNREACHABLE_MESSAGE = tx("Can't reach HoppyBrew")

/**
 * The header that gives Access away.
 *
 * Measured at the edge on 2026-10-24 with no cookie: a request carrying
 * `X-Requested-With: XMLHttpRequest` comes back `401` with
 * `www-authenticate: Cloudflare-Access resource_metadata="..."`. Matched
 * case-insensitively on the scheme name only, so a future `resource_metadata`
 * change does not break the detection.
 */
const CLOUDFLARE_ACCESS_SCHEME = /cloudflare-access/i

/**
 * Shared state. Module scope on purpose: ten simultaneous failures are one
 * event, and the user should hear about it once.
 */
const state = ref<ApiNoticeState>('ok')
let probeInFlight: Promise<ApiFailure> | null = null
/** Counts probes actually issued, so a test can assert "one, not ten". */
let probeCount = 0

/**
 * Is this response Cloudflare Access asking for a sign-in?
 *
 * Both shapes it can arrive in are accepted, because which one you get depends
 * on how the request was made and we would rather not bet the diagnosis on one
 * of them:
 *
 * - `opaqueredirect` (`status: 0`): what `redirect: 'manual'` turns the 302
 *   into. Everything about the response is hidden, including the headers, so
 *   the *shape* is the whole signal.
 * - `401` carrying `www-authenticate: Cloudflare-Access`: what the edge answers
 *   to a request with `X-Requested-With: XMLHttpRequest`. Same-origin, so the
 *   header is readable, which makes this the sturdier of the two.
 *
 * A 401 *without* that header is not Access -- it is our own API, and the
 * caller must not treat it as a Cloudflare problem.
 */
export function isAccessChallenge(response: Response): boolean {
  if (response.type === 'opaqueredirect' || response.status === 0) return true
  if (response.status !== 401) return false
  const header = response.headers?.get?.('www-authenticate') || ''
  return CLOUDFLARE_ACCESS_SCHEME.test(header)
}

export interface ProbeOptions {
  /** The `fetch` to probe with: the *unwrapped* one, so no token is attached. */
  baseFetch: typeof fetch
  /** Where `/health` lives, e.g. `/api` same-origin. */
  apiBase?: string
}

/** Longer than a slow answer; see `probe`. */
const PROBE_TIMEOUT_MS = 10_000

/**
 * Ask the server one question: are you there, and is Cloudflare in the way?
 *
 * `X-Requested-With: XMLHttpRequest` is sent **here and nowhere else**. It is
 * what makes the edge answer a readable same-origin 401 instead of a 302 the
 * browser can only show us as an opaque shape. Putting it on every API request
 * instead would change every request on the LAN too -- where there is no Access
 * to recognise -- and would make each one non-simple, so a cross-origin
 * `API_BASE_URL` would start needing a CORS preflight it does not need today.
 *
 * `cache: 'no-store'` because a cached 200 from before the session lapsed would
 * answer the wrong question.
 */
async function probe({ baseFetch, apiBase }: ProbeOptions): Promise<ApiFailure> {
  probeCount += 1
  const base = apiBase || '/api'
  try {
    const response = await baseFetch(`${base}/health`, {
      method: 'GET',
      redirect: 'manual',
      cache: 'no-store',
      headers: { 'X-Requested-With': 'XMLHttpRequest' },
      // Every failed request waits for this answer, so one that never comes
      // would hold them all for as long as the page is open.
      signal: AbortSignal.timeout(PROBE_TIMEOUT_MS),
    })
    if (isAccessChallenge(response)) return 'access-expired'
    // The server answered us. Whatever killed the original request was not
    // Cloudflare and not the network being down, so say nothing app-wide and
    // let the caller report its own failure.
    return 'transient'
  } catch {
    // The probe could not reach the origin either. Nothing is behind an
    // interstitial; the server or the connection is simply not there.
    return 'unreachable'
  }
}

/**
 * Classify a thrown API request, raising the notice as a side effect.
 *
 * Concurrency, which is the whole reason this is a module and not a function:
 * the first failure starts a probe and every failure that arrives while it is
 * running awaits the same promise. Once the verdict is 'access-expired' or
 * 'unreachable', later failures return it immediately -- the answer cannot
 * change while the notice is still on screen, and a probe per failed request
 * would be a thundering herd aimed at a server that may already be down.
 */
export async function classifyApiFailure(
  options: ProbeOptions
): Promise<ApiFailure> {
  if (state.value !== 'ok') return state.value

  if (!probeInFlight) {
    probeInFlight = probe(options).finally(() => {
      probeInFlight = null
    })
  }

  const verdict = await probeInFlight
  if (verdict !== 'transient') state.value = verdict
  return verdict
}

export const useApiNotice = () => {
  /**
   * Clear the notice. Called when a request succeeds again, so the banner goes
   * away by itself after a successful sign-in rather than needing a reload.
   */
  const clear = () => {
    state.value = 'ok'
  }

  /**
   * Where "Sign in again" goes.
   *
   * `/api/reauth` and no other spelling: the service worker's
   * `navigateFallbackDenylist` is `/^\/api\//`, so this is a path where a
   * top-level navigation genuinely leaves the browser, which is the only way
   * Cloudflare Access ever gets to show its PIN page. `next` carries the page
   * the user was on so they come back to it. See
   * `services/backend/api/endpoints/reauth.py`.
   */
  const reauthUrl = (currentPath: string) =>
    `/api/reauth?next=${encodeURIComponent(safeReturnPath(currentPath))}`

  return {
    /** 'ok' | 'access-expired' | 'unreachable'. */
    state,
    message: computed(() =>
      state.value === 'access-expired'
        ? ACCESS_EXPIRED_MESSAGE
        : state.value === 'unreachable'
          ? UNREACHABLE_MESSAGE
          : ''
    ),
    /** True while any notice is showing; pages use it to stay quiet. */
    showing: computed(() => state.value !== 'ok'),
    clear,
    reauthUrl,
  }
}

/** Test-only reset: module state outlives a single spec otherwise. */
export const __resetApiNotice = () => {
  state.value = 'ok'
  probeInFlight = null
  probeCount = 0
}

/** Test-only: how many probes were actually issued. */
export const __probeCount = () => probeCount
