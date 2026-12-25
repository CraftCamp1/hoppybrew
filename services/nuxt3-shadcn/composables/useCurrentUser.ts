/**
 * Who is signed in, and may they manage other people's accounts?
 *
 * The app had no idea until now: nothing in release 17 called `/auth/me`, so
 * every page behaved identically for an admin and for a brewer while the API
 * answered 403 to the admin-only half of it. That was invisible for as long as
 * live had one user, and stopped being invisible on 2026-10-25 when a second
 * account with the `brewer` role appeared.
 *
 * One shared `useState` cache, fetched once per signed-in session, because the
 * answer gates the sidebar on every page: refetching per component would put a
 * request behind each navigation to learn something that cannot change without
 * an admin editing the row. `refresh()` reloads it after My account saves a
 * name, and `clearCurrentUser()` drops it on sign-out so the next person to use
 * this browser does not inherit the last one's name and role.
 *
 * Since #614 it is also the app's only answer to "is anybody signed in?". The
 * token lives in an `HttpOnly` cookie that no script can read, so the route
 * guard asks `/auth/me` once per page load (`ensureSession`) and every later
 * navigation reuses the answer.
 *
 * `role` is deliberately read off `/auth/me` and never off the JWT, which the
 * page cannot see anyway. Everything here only decides what to *render* -- the
 * API enforces the same rules again on every request (see `ADMIN_ONLY_FIELDS`
 * and `require_admin` in the backend), so a tampered cache buys a
 * nicer-looking screen and nothing else.
 */
import { tx } from '@/lib/translate'

/** A role the backend knows. Anything else is treated as the least of them. */
export type UserRoleName = 'admin' | 'brewer' | 'viewer'

/** The account the API returns for the signed-in user (`UserResponse`). */
export interface CurrentUser {
  id: number
  username: string
  email: string
  first_name?: string | null
  last_name?: string | null
  /** Server-computed: both names, one of them, or the username. */
  full_name: string
  role: UserRoleName
  is_active: boolean
  is_verified: boolean
  created_at: string
}

/** Pure, and the only place the admin test is written. */
export const isAdminRole = (role?: string | null): boolean => role === 'admin'

/**
 * May this role change brewing data (recipes, batches, inventory)?
 *
 * Written as the two roles that may, not as "not a viewer": an identity that
 * has not loaded, or a role this build does not know, gets the read-only
 * screen. The API refuses a viewer's write anyway (`may_write`, #217/#309);
 * this only decides whether to offer the control at all.
 */
export const mayWriteRole = (role?: string | null): boolean =>
  role === 'admin' || role === 'brewer'

/**
 * Is this a signed-in user who may not write (a viewer, or a role this build
 * does not know)? Such a user gets the read-only Settings: their unit choices
 * stay in the browser, and the devices and notifications cards -- routers a
 * viewer may not even read -- are not shown or asked for (#568).
 *
 * Unlike `mayWriteRole`, nobody known (`null`) is not read-only: with auth
 * off `/auth/me` has nobody to return, and the API takes every request then.
 */
export const isReadOnlyUser = (
  user: Pick<CurrentUser, 'role'> | null | undefined
): boolean => !!user && !mayWriteRole(user.role)

/**
 * Human names for the three roles, for a table cell and a select.
 *
 * Plain English rather than the enum: "Brewer" says more than `brewer`, and
 * the description is what an admin needs when choosing one in the New user
 * form. "Viewer" is described by what it cannot do, because that is the whole
 * point of it. Since #309 a viewer reads the brewing data (recipes, batches,
 * inventory, styles, profiles, fermentation) and, since #568, the install's
 * unit preferences, but still not devices, notification settings or the
 * supplier side, so promising it "can look at everything" would be a lie the
 * app does not keep.
 */
export const ROLE_OPTIONS: {
  value: UserRoleName
  label: string
  description: string
}[] = [
  {
    value: 'admin',
    label: tx('Administrator'),
    description: tx('Everything a brewer can do, plus managing accounts.'),
  },
  {
    value: 'brewer',
    label: tx('Brewer'),
    description: tx('Recipes, batches, inventory - the whole brewing app.'),
  },
  {
    value: 'viewer',
    label: tx('Viewer'),
    description: tx('Read-only. Cannot change recipes, batches or inventory.'),
  },
]

export const roleLabel = (role?: string | null): string =>
  ROLE_OPTIONS.find((option) => option.value === role)?.label || tx('Unknown')

/**
 * What the last `/auth/me` said about the session (#614).
 *
 * - `signed-in`: it answered with an account.
 * - `signed-out`: it answered 401 -- no cookie, or one that no longer verifies.
 * - `unknown`: no usable answer. Behind an expired Cloudflare Access session
 *   the request throws (#433), and during a deploy it may be a 502. Neither
 *   says anything about the app's own session, so the route guard lets the
 *   page load and the app-wide notice explain, rather than sending somebody
 *   who is signed in to a login form that cannot work either.
 */
export type SessionState = 'signed-in' | 'signed-out' | 'unknown'

/** Clear the cached identity, so the next `load()` asks again. */
export const clearCurrentUser = (): void => {
  useState<CurrentUser | null>('current-user', () => null).value = null
  useState<boolean>('current-user-loaded', () => false).value = false
  useState<SessionState>('current-user-session', () => 'unknown').value = 'unknown'
}

/**
 * Nobody is signed in, and we know it: after signing out and after any of
 * our own API requests answered 401.
 *
 * The identity is cleared exactly as `clearCurrentUser` clears it (`user`
 * null, `loaded` false), because that is the sign-out signal anything kept per
 * account watches -- the next person to use this browser must not inherit the
 * last one's name and role (#436) or preferences (#660). On top of that it
 * records the answer, so the route guard goes to /login without asking
 * `/auth/me` first (`ensureSession`).
 */
export const markSignedOut = (): void => {
  clearCurrentUser()
  useState<SessionState>('current-user-session', () => 'unknown').value = 'signed-out'
}

export const useCurrentUser = () => {
  const { buildUrl } = useApiConfig()
  const user = useState<CurrentUser | null>('current-user', () => null)
  // Separate from `user === null`, which is also the "nobody is signed in"
  // answer: without it a signed-out app refetches `/auth/me` on every render.
  const loaded = useState<boolean>('current-user-loaded', () => false)
  const loading = useState<boolean>('current-user-loading', () => false)
  const session = useState<SessionState>('current-user-session', () => 'unknown')

  const isAdmin = computed(() => isAdminRole(user.value?.role))
  const canWrite = computed(() => mayWriteRole(user.value?.role))
  const readOnly = computed(() => isReadOnlyUser(user.value))

  /**
   * Fetch `/auth/me` unless it is already cached.
   *
   * Never throws and never toasts. A failure here means "we do not know who
   * you are"; what that means for routing is `session`, which the route guard
   * reads (see `SessionState`).
   */
  const load = async (force = false): Promise<CurrentUser | null> => {
    if (loaded.value && !force) return user.value
    loading.value = true
    try {
      const response = await fetch(buildUrl('/auth/me'), {
        headers: { Accept: 'application/json' },
      })
      user.value = response.ok ? ((await response.json()) as CurrentUser) : null
      session.value = response.ok
        ? 'signed-in'
        : response.status === 401
          ? 'signed-out'
          : 'unknown'
    } catch {
      user.value = null
      session.value = 'unknown'
    } finally {
      loaded.value = true
      loading.value = false
    }
    return user.value
  }

  const refresh = () => load(true)

  /**
   * Is anybody signed in? Asks `/auth/me` the first time, then answers from
   * the cache. An `unknown` answer is not cached, so the next navigation asks
   * again once the network or Access is back.
   */
  const ensureSession = async (): Promise<SessionState> => {
    // Signed out on this page (markSignedOut): known without asking.
    if (!loaded.value && session.value === 'signed-out') return 'signed-out'
    if (loaded.value && session.value === 'unknown') loaded.value = false
    await load()
    return session.value
  }

  return {
    user,
    isAdmin,
    canWrite,
    readOnly,
    loaded,
    loading,
    session,
    load,
    refresh,
    ensureSession,
  }
}
