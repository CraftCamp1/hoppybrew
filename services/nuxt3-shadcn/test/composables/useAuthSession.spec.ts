/**
 * Signing in and signing out (#436, #614).
 *
 * `useAuth` had no test at all, which is how `logout()` came to leave the
 * cached identity behind: the token went, the name and role in
 * `useCurrentUser` did not, so the next person to sign in on the same browser
 * would see the previous one's name in the sidebar -- and, if the previous one
 * was an admin, the Users link. The API would still refuse them, but the
 * screen would be lying.
 *
 * Since #614 the session is an HttpOnly cookie the page never sees. What can
 * be asserted from here is everything around it: the sign-in asks for the
 * cookie (the CSRF header), proves it took (`/auth/me`), keeps nothing in
 * localStorage, and the sign-out asks the server to remove it.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  COOKIE_REFUSED_MESSAGE,
  LEGACY_TOKEN_KEY,
  useAuth,
} from '@/composables/useAuth'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { specGlobals } from '../utils/specGlobals'

const ADMIN = {
  id: 1,
  username: 'admin',
  email: 'admin@example.com',
  full_name: 'admin',
  role: 'admin',
  is_active: true,
  is_verified: false,
  created_at: '2026-07-08T00:00:00Z',
}

interface Recorded {
  url: string
  method: string
  body: string | null
  contentType: string | null
  csrf: string | null
}

function installFetch(responses: { status: number; body?: unknown }[]) {
  const recorded: Recorded[] = []
  let call = 0
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const headers = new Headers(init.headers || {})
      recorded.push({
        url: String(input),
        method: (init.method || 'GET').toUpperCase(),
        body: init.body ? String(init.body) : null,
        contentType: headers.get('Content-Type'),
        csrf: headers.get('X-HoppyBrew-CSRF'),
      })
      const response = responses[Math.min(call++, responses.length - 1)]
      if (response.status === 0) throw new TypeError('Failed to fetch')
      return {
        ok: response.status >= 200 && response.status < 300,
        status: response.status,
        statusText: 'OK',
        json: async () => response.body ?? {},
      } as unknown as Response
    })
  )
  return recorded
}

beforeEach(() => {
  specGlobals.clearNuxtState?.()
  localStorage.clear()
  specGlobals.useApiConfig = vi.fn(() => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => p,
    buildUrl: (p: string) => `/api${p}`,
  }))
  specGlobals.navigateTo = vi.fn()
})

afterEach(() => {
  vi.unstubAllGlobals()
  localStorage.clear()
})

describe('login', () => {
  it('asks for the session cookie, then learns who signed in', async () => {
    const recorded = installFetch([
      { status: 200, body: { access_token: 'a-token', token_type: 'bearer' } },
      { status: 200, body: ADMIN },
    ])
    const { login, isAuthenticated } = useAuth()

    await login('alice', 'a-password')

    expect(recorded[0]).toMatchObject({
      url: '/api/auth/token',
      method: 'POST',
      contentType: 'application/x-www-form-urlencoded',
      // The header is what makes the backend set the cookie.
      csrf: '1',
    })
    expect(recorded[0].body).toBe('username=alice&password=a-password')
    expect(recorded[1]).toMatchObject({ url: '/api/auth/me', method: 'GET' })
    expect(isAuthenticated.value).toBe(true)
    expect(useCurrentUser().user.value?.username).toBe('admin')
  })

  it('keeps the token from the response nowhere (#614)', async () => {
    installFetch([
      { status: 200, body: { access_token: 'a-token', token_type: 'bearer' } },
      { status: 200, body: ADMIN },
    ])
    const setItem = vi.spyOn(Storage.prototype, 'setItem')
    const auth = useAuth()

    await auth.login('alice', 'a-password')

    expect(setItem).not.toHaveBeenCalled()
    expect(JSON.stringify(Object.keys(auth))).not.toMatch(/token/i)
    expect(localStorage.length).toBe(0)
    setItem.mockRestore()
  })

  it('says so when the browser did not keep the cookie', async () => {
    // The sign-in answered 200, but /auth/me finds no session: a Secure
    // cookie refused on a plain-http page looks exactly like this.
    installFetch([
      { status: 200, body: { access_token: 'a-token', token_type: 'bearer' } },
      { status: 401, body: { detail: 'Not authenticated' } },
    ])
    const { login, isAuthenticated } = useAuth()

    await expect(login('alice', 'a-password')).rejects.toThrow(COOKIE_REFUSED_MESSAGE)
    expect(isAuthenticated.value).toBe(false)
  })

  it('throws the deactivation sentence and is not signed in', async () => {
    installFetch([
      {
        status: 403,
        body: {
          detail:
            'This account has been deactivated. Ask an administrator to turn it back on.',
        },
      },
    ])
    const { login, isAuthenticated } = useAuth()

    await expect(login('disabled', 'a-password')).rejects.toThrow('deactivated')

    expect(isAuthenticated.value).toBe(false)
  })

  it('throws the generic message on a 401', async () => {
    installFetch([{ status: 401, body: { detail: 'Incorrect username or password' } }])
    const { login } = useAuth()

    await expect(login('alice', 'wrong')).rejects.toThrow(
      'Invalid username or password'
    )
  })
})

describe('logout', () => {
  it('asks the server to drop the cookie, forgets the identity, goes to /login', async () => {
    const recorded = installFetch([{ status: 200, body: ADMIN }, { status: 204 }])
    const { user, isAdmin, load, session, loaded } = useCurrentUser()
    await load()
    expect(isAdmin.value).toBe(true)
    localStorage.setItem(LEGACY_TOKEN_KEY, 'left-over')

    await useAuth().logout()

    expect(recorded[1]).toMatchObject({
      url: '/api/auth/logout',
      method: 'POST',
      csrf: '1',
    })
    // The part that was missing (#436): the name and role go too.
    expect(user.value).toBeNull()
    expect(loaded.value).toBe(false)
    expect(isAdmin.value).toBe(false)
    // Known signed out, so the guard does not have to ask /auth/me again.
    expect(session.value).toBe('signed-out')
    expect(localStorage.getItem(LEGACY_TOKEN_KEY)).toBeNull()
    expect(specGlobals.navigateTo).toHaveBeenCalledWith('/login')
  })

  it('still signs the page out when the request fails', async () => {
    installFetch([{ status: 0 }])

    await useAuth().logout()

    expect(useCurrentUser().session.value).toBe('signed-out')
    expect(specGlobals.navigateTo).toHaveBeenCalledWith('/login')
  })

  it('takes the Tasting Journal off this phone, but not what still waits', async () => {
    installFetch([{ status: 204 }])
    localStorage.setItem('hoppybrew-journal-owner', '1')
    localStorage.setItem('hoppybrew-journal-waiting-1', '2')
    await useAuth().logout()
    expect(localStorage.getItem('hoppybrew-journal-owner')).toBeNull()
    expect(localStorage.getItem('hoppybrew-journal-waiting-1')).toBe('2')
    expect(specGlobals.navigateTo).toHaveBeenCalledWith('/login')
  })
})
