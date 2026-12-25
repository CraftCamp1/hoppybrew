/**
 * Authentication composable: signing in and signing out.
 *
 * The session is an `HttpOnly` cookie the backend sets on sign-in (#614).
 * Nothing in the page can read it -- that is the point: until #614 the JWT sat
 * in localStorage, where any injected script could take it and use it
 * elsewhere for a week (#218, and the log viewer XSS in #322 showed injected
 * script is a real risk here). The browser sends the cookie by itself;
 * `lib/authFetch.ts` adds the CSRF header writes need; "who is signed in" is
 * `/auth/me`, cached by `useCurrentUser`; route protection is
 * `middleware/auth.global.ts`.
 */
import { fromServer } from '@/lib/translateServer'
import { CSRF_HEADER } from '~/lib/authFetch'
import { markSignedOut, useCurrentUser } from '~/composables/useCurrentUser'
import { forgetJournalOwner, journalOwner } from '~/lib/journal/waiting'
import { tx } from '@/lib/translate'

/**
 * Where the token used to live. Read by nothing any more: it is only removed,
 * on every page load (`plugins/auth.client.ts`) and on sign-out, so a token a
 * browser kept from before #614 does not sit there until it expires. A browser
 * holding one has no cookie yet and is asked to sign in once.
 */
export const LEGACY_TOKEN_KEY = 'hoppybrew_token'

/**
 * What the login form says when the sign-in worked but the browser did not
 * keep the session cookie. The usual cause is a `Secure` cookie on a
 * plain-http address with `AUTH_COOKIE_SECURE=true`; without this the form
 * would just bounce back to itself.
 */
export const COOKIE_REFUSED_MESSAGE =
  tx('Signed in, but this browser did not keep the session. Check that cookies are allowed for this site, and if you use a plain http:// address, that AUTH_COOKIE_SECURE is not set to true.')

/**
 * What to put on the login form when `/auth/token` refuses.
 *
 * A 401 is the one case where the backend deliberately says nothing useful
 * ("Incorrect username or password" - it will not reveal which), so the form
 * says it in its own words. Every other refusal carries a sentence the person
 * at the keyboard needs: a deactivated account answers 403 with "This account
 * has been deactivated. Ask an administrator to turn it back on." (#436), and
 * the rate limiter answers 429. Those used to be thrown away and shown as
 * "Login failed (403)", which looks like a bug in the app rather than a closed
 * account.
 *
 * Exported and taking a minimal response-like object so both branches are
 * testable without a browser.
 */
export const loginErrorFrom = async (res: {
  status: number
  json?: () => Promise<unknown>
}): Promise<string> => {
  if (res.status === 401) return tx('Invalid username or password')
  let detail: unknown
  try {
    detail = ((await res.json?.()) as { detail?: unknown } | null)?.detail
  } catch {
    detail = undefined
  }
  if (typeof detail === 'string' && detail) return fromServer(detail)
  return tx('Login failed ({0})', [res.status])
}

export const useAuth = () => {
  const { buildUrl } = useApiConfig()
  const { session, refresh } = useCurrentUser()

  const isAuthenticated = computed(() => session.value === 'signed-in')

  async function login(username: string, password: string): Promise<void> {
    // The backend uses OAuth2 password flow → form-encoded body. The CSRF
    // header is what asks for the cookie: a script posting here gets only the
    // token in the body, which this app never keeps.
    const body = new URLSearchParams({ username, password })
    const res = await fetch(buildUrl('/auth/token'), {
      method: 'POST',
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
        [CSRF_HEADER]: '1',
      },
      body,
    })
    if (!res.ok) {
      throw new Error(await loginErrorFrom(res))
    }
    // Learn who signed in, and prove the cookie took: the route guard
    // decides from this same answer.
    await refresh()
    if (session.value !== 'signed-in') throw new Error(COOKIE_REFUSED_MESSAGE)
  }

  async function logout(): Promise<void> {
    // The cookie is HttpOnly, so only the server can remove it. A failure
    // (offline, Access expired) still signs this page out; the cookie then
    // ends when its token does.
    try {
      await fetch(buildUrl('/auth/logout'), {
        method: 'POST',
        headers: { [CSRF_HEADER]: '1' },
      })
    } catch {
      // Nothing to tell the user: the screen goes to /login either way.
    }
    localStorage.removeItem(LEGACY_TOKEN_KEY)
    // The Tasting Journal keeps a copy on this phone; it goes with the session.
    // What was not uploaded yet stays, for this account only.
    if (journalOwner() !== null) {
      try {
        const { useJournal } = await import('~/composables/useJournal')
        await useJournal().forget()
      } catch {
        forgetJournalOwner()
      }
    }
    // Drop the cached identity with the session: the next person to sign in
    // on this browser must not inherit the last one's name and role (#436).
    markSignedOut()
    await navigateTo('/login')
  }

  return { isAuthenticated, login, logout }
}
