/**
 * Wraps `fetch` for the app's API: the CSRF header on writes, 401 -> /login.
 *
 * The codebase calls the backend through several fetch helpers with
 * inconsistent patterns, so rather than edit dozens of call sites we wrap the
 * native fetch once (client-only SPA). The session itself is an `HttpOnly`
 * cookie the browser sends on its own (#614); the wrapper adds the
 * `X-HoppyBrew-CSRF` header the backend asks of every cookie-authenticated
 * write, and a 401 ends the session on this page and redirects to /login.
 *
 * Because this is the single place that header is added, a page that reaches
 * the API by any other transport cannot save anything (GitHub #365: four
 * pages used browser axios, which is XHR-based). Anything talking to the
 * backend must go through `fetch` -- in practice through `useApi`.
 *
 * It is also where a *thrown* API request is diagnosed (GitHub #433): an
 * expired Cloudflare Access session makes every `fetch('/api/...')` throw a
 * `TypeError`, and the app used to show the browser's wording for that. The
 * classification itself lives in `composables/useApiNotice.ts`; this plugin
 * supplies the one thing only it can -- the **unwrapped** `fetch`, so the probe
 * cannot recurse back through this wrapper.
 *
 * The wrapper itself lives in `lib/authFetch.ts` so tests can install the real
 * one; this plugin only supplies the router and the session state.
 */
import { createAuthFetch } from '~/lib/authFetch'
import { LEGACY_TOKEN_KEY } from '~/composables/useAuth'
import { markSignedOut } from '~/composables/useCurrentUser'
import {
  ACCESS_EXPIRED_MESSAGE,
  UNREACHABLE_MESSAGE,
  classifyApiFailure,
  useApiNotice,
} from '~/composables/useApiNotice'

export default defineNuxtPlugin(() => {
  const config = useRuntimeConfig()
  const apiBase = (config.public.API_BASE_URL as string) || ''
  const original = window.fetch.bind(window)
  const { clear } = useApiNotice()

  // A token kept from before #614 is never read again; do not leave it lying
  // in localStorage until it expires. Such a browser has no session cookie
  // yet, so the route guard asks it to sign in once.
  localStorage.removeItem(LEGACY_TOKEN_KEY)

  window.fetch = createAuthFetch({
    baseFetch: original,
    apiBase,
    onUnauthorized: () => {
      // Without this the guard would still believe the cached "signed in"
      // and send /login straight back to the page that just failed.
      markSignedOut()
      const route = useRoute()
      if (route.path !== '/login') {
        navigateTo('/login')
      }
    },
    // `original`, not `window.fetch`: the probe must not be wrapped by the
    // wrapper it is being called from.
    classifyFailure: () =>
      classifyApiFailure({ baseFetch: original, apiBase }),
    failureMessages: {
      'access-expired': ACCESS_EXPIRED_MESSAGE,
      unreachable: UNREACHABLE_MESSAGE,
    },
    onApiReachable: clear,
  })
})
