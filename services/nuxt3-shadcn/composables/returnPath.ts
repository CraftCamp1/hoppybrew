/**
 * Where to send someone after they sign in (or after Cloudflare Access lets
 * them back in).
 *
 * The login page used to navigate to whatever `?redirect=` held. On a phone
 * whose Cloudflare Access session had expired, that was Cloudflare's own
 * callback, `/cdn-cgi/access/authorized?nonce=...`: the service worker had
 * answered that navigation with the app shell, the route guard saw no token
 * and sent it to `/login?redirect=/cdn-cgi/...`, and a successful sign-in then
 * landed on the app's 404 page. Only an in-app page is a place to return to.
 */

/** Paths that belong to Cloudflare or to the API, never to an app page. */
const NOT_APP_PAGES = [/^\/cdn-cgi(\/|$)/, /^\/api(\/|$)/]

export function safeReturnPath(value: unknown, fallback = '/'): string {
  if (typeof value !== 'string' || value === '') return fallback
  // Same rules as the backend's `safe_next_path` (api/endpoints/reauth.py):
  // a same-origin path only. No scheme, no protocol-relative `//host`, no
  // backslash anywhere (`/\host` is `//host` to a browser), none of the
  // characters a browser deletes before resolving (`/<tab>/host` is `//host`),
  // and the value is returned as given or not at all -- never edited.
  if (!value.startsWith('/') || value.startsWith('//') || value.includes('\\')) {
    return fallback
  }
  if (/[\t\n\r\0\v\f]/.test(value) || value.trim() !== value) return fallback
  const path = value.split(/[?#]/, 1)[0]
  if (NOT_APP_PAGES.some(re => re.test(path))) return fallback
  return value
}

/** True for Cloudflare's own paths, which the app must never render. */
export function isCloudflarePath(path: string): boolean {
  return /^\/cdn-cgi(\/|$)/.test(path)
}

const PUBLIC_ROUTES = ['/login']

/**
 * What the route guard (`middleware/auth.global.ts`) does with a navigation:
 * `null` to let it through, otherwise where to send it. Kept here, as plain
 * code, so it can be tested without a Nuxt runtime.
 *
 * `signedIn` is what `/auth/me` said (#614): `true`, `false`, or `null` when
 * it could not say (an expired Cloudflare Access session, a deploy in
 * progress). `null` sends nobody anywhere: the page loads and the app-wide
 * notice explains, as it did while the token sat in localStorage.
 */
export function authGuardTarget(
  to: { path: string, fullPath: string },
  signedIn: boolean | null
): { path: string, replace?: boolean } | null {
  // Cloudflare's own paths (the Access callback `/cdn-cgi/access/authorized`)
  // only reach the router when a service worker answered them with the app
  // shell. There is no page there: go home instead of showing a 404, and never
  // remember it as the place to return to after signing in.
  if (isCloudflarePath(to.path)) return { path: '/', replace: true }

  if (signedIn === null) return null

  const isPublic = PUBLIC_ROUTES.includes(to.path)
  if (!signedIn && !isPublic) {
    return { path: `/login?redirect=${encodeURIComponent(safeReturnPath(to.fullPath))}` }
  }
  if (signedIn && to.path === '/login') return { path: '/' }
  return null
}
